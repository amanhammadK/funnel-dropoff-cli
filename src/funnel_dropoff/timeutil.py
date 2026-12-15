"""Timestamp parsing, conversion window parsing, and duration formatting."""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone

_DURATION_TOKEN_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(w|d|h|m|s)", re.IGNORECASE)
_UNIT_SECONDS = {
    "s": 1.0,
    "m": 60.0,
    "h": 3600.0,
    "d": 86400.0,
    "w": 604800.0,
}

# Threshold above which an integer/float epoch timestamp is treated as milliseconds.
_EPOCH_MS_THRESHOLD = 1e11


def parse_timestamp(value: object) -> float:
    """Parse an ISO-8601 string or Unix epoch (seconds/ms) into UTC epoch seconds."""
    if value is None or isinstance(value, bool):
        raise ValueError("timestamp is missing")

    if isinstance(value, (int, float)):
        ts = float(value)
        if not math.isfinite(ts):
            raise ValueError(f"non-finite timestamp: {value!r}")
        if abs(ts) >= _EPOCH_MS_THRESHOLD:
            return ts / 1000.0
        return ts

    raw = str(value).strip()
    if not raw:
        raise ValueError("timestamp is empty")

    # Check numeric epoch string first.
    try:
        numeric = float(raw)
    except ValueError:
        numeric = None

    if numeric is not None:
        if not math.isfinite(numeric):
            raise ValueError(f"non-finite timestamp: {raw!r}")
        if abs(numeric) >= _EPOCH_MS_THRESHOLD:
            return numeric / 1000.0
        return numeric

    iso_candidate = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        dt = datetime.fromisoformat(iso_candidate)
    except ValueError as exc:
        raise ValueError(f"unsupported timestamp format: {raw!r}") from exc

    dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    return dt.timestamp()


def parse_duration(spec: str | None) -> float | None:
    """Parse a duration spec like '7d', '24h', '30m', '1d12h', or 'none' into seconds.

    Returns None when the duration is unbounded ('none', 'unbounded', 'inf', '0').
    """
    if spec is None:
        return None
    cleaned = spec.strip().lower()
    if not cleaned or cleaned in {"none", "unbounded", "inf", "unlimited", "0"}:
        return None

    # Allow bare numeric seconds as well.
    try:
        bare = float(cleaned)
    except ValueError:
        bare = None

    if bare is not None:
        if not math.isfinite(bare) or bare < 0:
            raise ValueError(f"duration must be non-negative: {spec!r}")
        return None if bare == 0 else bare

    pos = 0
    total = 0.0
    for match in _DURATION_TOKEN_RE.finditer(cleaned):
        between = cleaned[pos : match.start()].strip()
        if between:
            raise ValueError(f"invalid duration syntax: {spec!r}")
        amount = float(match.group(1))
        unit = match.group(2).lower()
        total += amount * _UNIT_SECONDS[unit]
        pos = match.end()

    if pos == 0 or cleaned[pos:].strip():
        raise ValueError(
            f"invalid duration syntax: {spec!r} (expected e.g. '30m', '2h', '7d', '1w', 'none')"
        )
    if total <= 0:
        return None
    return total


def format_duration(seconds: float | None) -> str:
    """Format a duration in seconds into a concise human-readable string."""
    if seconds is None:
        return "-"
    if seconds < 0:
        return f"-{format_duration(-seconds)}"
    if seconds < 1.0:
        if seconds == 0:
            return "0s"
        return f"{seconds * 1000:.0f}ms"
    if seconds < 60.0:
        if seconds < 10.0 and not seconds.is_integer():
            return f"{seconds:.1f}s"
        return f"{round(seconds)}s"

    total_seconds = round(seconds)
    if total_seconds < 3600:
        minutes, rem_s = divmod(total_seconds, 60)
        return f"{minutes}m {rem_s}s" if rem_s else f"{minutes}m"
    if total_seconds < 86400:
        hours, rem = divmod(total_seconds, 3600)
        minutes = rem // 60
        return f"{hours}h {minutes}m" if minutes else f"{hours}h"

    days, rem = divmod(total_seconds, 86400)
    hours = rem // 3600
    return f"{days}d {hours}h" if hours else f"{days}d"


def format_iso_utc(timestamp: float | None) -> str:
    """Format a UTC epoch timestamp as an ISO-8601 string."""
    if timestamp is None:
        return "-"
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
