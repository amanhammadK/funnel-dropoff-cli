"""Event-log parsing for JSONL, CSV, TSV, and stdin streams."""

from __future__ import annotations

import csv
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import TextIO

from .models import Event, EventSummary, InspectReport, ParseStats
from .timeutil import parse_timestamp


class EventParseError(ValueError):
    """Raised when strict parsing encounters malformed records."""


def detect_format(path: str, explicit_format: str | None = None, first_line: str = "") -> str:
    """Resolve input format ('jsonl', 'csv', or 'tsv')."""
    if explicit_format and explicit_format != "auto":
        fmt = explicit_format.lower()
        if fmt not in {"jsonl", "csv", "tsv"}:
            raise ValueError(f"unsupported input format: {explicit_format!r}")
        return fmt

    if path and path != "-":
        suffix = Path(path).suffix.lower()
        if suffix in {".jsonl", ".ndjson", ".json"}:
            return "jsonl"
        if suffix == ".csv":
            return "csv"
        if suffix == ".tsv":
            return "tsv"

    stripped = first_line.lstrip()
    if stripped.startswith("{"):
        return "jsonl"
    if "\t" in stripped and "," not in stripped:
        return "tsv"
    return "csv"


def _normalize_attributes(
    record: dict[str, object],
    reserved: set[str],
) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for key, val in record.items():
        if key is None or key in reserved or val is None:
            continue
        if isinstance(val, dict):
            # Flatten one level of nested dict (e.g. {"properties": {"cohort": "beta"}}).
            for sub_key, sub_val in val.items():
                if sub_val is None or isinstance(sub_val, (dict, list)):
                    continue
                text = str(sub_val).strip()
                if text and sub_key not in attrs:
                    attrs[str(sub_key)] = text
            continue
        if isinstance(val, list):
            continue
        text = str(val).strip()
        if text:
            attrs[str(key)] = text
    return attrs


def parse_stream(
    stream: TextIO,
    *,
    source_name: str = "<stream>",
    input_format: str = "auto",
    user_col: str = "user_id",
    event_col: str = "event",
    ts_col: str = "timestamp",
    strict: bool = False,
    start_order: int = 0,
) -> tuple[list[Event], ParseStats]:
    """Parse events from a text stream into normalized Event objects."""
    raw_text = stream.read()
    lines = raw_text.splitlines()
    first_non_empty = next((line for line in lines if line.strip()), "")
    if not first_non_empty:
        return [], ParseStats()

    resolved_format = detect_format(source_name, input_format, first_non_empty)
    if resolved_format == "jsonl":
        return _parse_jsonl_lines(
            lines,
            source_name=source_name,
            user_col=user_col,
            event_col=event_col,
            ts_col=ts_col,
            strict=strict,
            start_order=start_order,
        )

    delimiter = "\t" if resolved_format == "tsv" else ","
    return _parse_delimited_text(
        raw_text,
        source_name=source_name,
        delimiter=delimiter,
        user_col=user_col,
        event_col=event_col,
        ts_col=ts_col,
        strict=strict,
        start_order=start_order,
    )


def _parse_jsonl_lines(
    lines: list[str],
    *,
    source_name: str,
    user_col: str,
    event_col: str,
    ts_col: str,
    strict: bool,
    start_order: int,
) -> tuple[list[Event], ParseStats]:
    events: list[Event] = []
    stats = ParseStats()
    reserved = {user_col, event_col, ts_col}
    order = start_order

    for line_no, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        stats.total_rows += 1
        try:
            payload = json.loads(stripped)
            if not isinstance(payload, dict):
                raise ValueError("JSON record must be an object")
            event = _build_event(
                payload,
                user_col=user_col,
                event_col=event_col,
                ts_col=ts_col,
                reserved=reserved,
                order=order,
            )
        except (json.JSONDecodeError, ValueError) as exc:
            msg = f"{source_name}:{line_no}: {exc}"
            if strict:
                raise EventParseError(msg) from exc
            stats.skipped_rows += 1
            if len(stats.errors) < 25:
                stats.errors.append(msg)
            continue

        events.append(event)
        stats.valid_events += 1
        order += 1

    return events, stats


def _parse_delimited_text(
    raw_text: str,
    *,
    source_name: str,
    delimiter: str,
    user_col: str,
    event_col: str,
    ts_col: str,
    strict: bool,
    start_order: int,
) -> tuple[list[Event], ParseStats]:
    reader = csv.DictReader(io.StringIO(raw_text), delimiter=delimiter)
    if not reader.fieldnames:
        return [], ParseStats()

    headers = [h.strip() for h in reader.fieldnames if h is not None]
    missing = [col for col in (user_col, event_col, ts_col) if col not in headers]
    if missing:
        raise EventParseError(
            f"{source_name}: missing required column(s): {', '.join(missing)} "
            f"(available: {', '.join(headers)})"
        )

    events: list[Event] = []
    stats = ParseStats()
    reserved = {user_col, event_col, ts_col}
    order = start_order

    for row_no, row in enumerate(reader, start=2):
        # Skip completely blank lines in CSV input.
        if not row or all((v is None or str(v).strip() == "") for v in row.values()):
            continue
        stats.total_rows += 1
        normalized_row = {
            (k.strip() if isinstance(k, str) else k): v for k, v in row.items() if k is not None
        }
        try:
            event = _build_event(
                normalized_row,
                user_col=user_col,
                event_col=event_col,
                ts_col=ts_col,
                reserved=reserved,
                order=order,
            )
        except ValueError as exc:
            msg = f"{source_name}:{row_no}: {exc}"
            if strict:
                raise EventParseError(msg) from exc
            stats.skipped_rows += 1
            if len(stats.errors) < 25:
                stats.errors.append(msg)
            continue

        events.append(event)
        stats.valid_events += 1
        order += 1

    return events, stats


def _build_event(
    record: dict[str, object],
    *,
    user_col: str,
    event_col: str,
    ts_col: str,
    reserved: set[str],
    order: int,
) -> Event:
    raw_user = record.get(user_col)
    raw_event = record.get(event_col)
    raw_ts = record.get(ts_col)

    user_id = "" if raw_user is None else str(raw_user).strip()
    event_name = "" if raw_event is None else str(raw_event).strip()
    if not user_id:
        raise ValueError(f"missing or empty {user_col!r}")
    if not event_name:
        raise ValueError(f"missing or empty {event_col!r}")

    timestamp = parse_timestamp(raw_ts)
    attributes = _normalize_attributes(record, reserved)
    return Event(
        user_id=user_id,
        event=event_name,
        timestamp=timestamp,
        attributes=attributes,
        source_order=order,
    )


def load_events(
    paths: list[str],
    *,
    input_format: str = "auto",
    user_col: str = "user_id",
    event_col: str = "event",
    ts_col: str = "timestamp",
    strict: bool = False,
    stdin: TextIO | None = None,
) -> tuple[list[Event], ParseStats]:
    """Load and merge events from one or more file paths (or '-' for stdin)."""
    all_events: list[Event] = []
    combined = ParseStats()

    for path_str in paths:
        if path_str == "-":
            stream = stdin if stdin is not None else sys.stdin
            parsed, stats = parse_stream(
                stream,
                source_name="<stdin>",
                input_format=input_format,
                user_col=user_col,
                event_col=event_col,
                ts_col=ts_col,
                strict=strict,
                start_order=len(all_events),
            )
        else:
            file_path = Path(path_str)
            if not file_path.exists():
                raise FileNotFoundError(f"input file not found: {path_str}")
            with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
                parsed, stats = parse_stream(
                    handle,
                    source_name=str(file_path),
                    input_format=input_format,
                    user_col=user_col,
                    event_col=event_col,
                    ts_col=ts_col,
                    strict=strict,
                    start_order=len(all_events),
                )

        all_events.extend(parsed)
        combined.total_rows += stats.total_rows
        combined.valid_events += stats.valid_events
        combined.skipped_rows += stats.skipped_rows
        for err in stats.errors:
            if len(combined.errors) < 25:
                combined.errors.append(err)

    return all_events, combined


def inspect_events(
    events: list[Event],
    parse_stats: ParseStats,
    *,
    top_k: int = 20,
) -> InspectReport:
    """Produce a quick schema and event-frequency overview of parsed events."""
    users: set[str] = set()
    event_counts: Counter[str] = Counter()
    event_users: dict[str, set[str]] = defaultdict(set)
    attr_counts: Counter[str] = Counter()

    min_ts: float | None = None
    max_ts: float | None = None

    for ev in events:
        users.add(ev.user_id)
        event_counts[ev.event] += 1
        event_users[ev.event].add(ev.user_id)
        for key in ev.attributes:
            attr_counts[key] += 1
        if min_ts is None or ev.timestamp < min_ts:
            min_ts = ev.timestamp
        if max_ts is None or ev.timestamp > max_ts:
            max_ts = ev.timestamp

    ordered_events = sorted(
        event_counts.items(),
        key=lambda item: (-item[1], item[0]),
    )
    if top_k > 0:
        ordered_events = ordered_events[:top_k]

    summaries = [
        EventSummary(event=name, count=count, unique_users=len(event_users[name]))
        for name, count in ordered_events
    ]
    detected_attributes = [
        name for name, _ in sorted(attr_counts.items(), key=lambda item: (-item[1], item[0]))
    ]

    return InspectReport(
        total_events=len(events),
        unique_users=len(users),
        min_timestamp=min_ts,
        max_timestamp=max_ts,
        detected_attributes=detected_attributes,
        events=summaries,
        parse_stats=parse_stats,
    )
