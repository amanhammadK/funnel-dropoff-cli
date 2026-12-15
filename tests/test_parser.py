"""Tests for JSONL, CSV, TSV, and stdin event-log parsing."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from funnel_dropoff.parser import EventParseError, inspect_events, load_events, parse_stream


def test_parse_jsonl_with_nested_properties_and_malformed_rows() -> None:
    raw = "\n".join(
        [
            '{"user_id":"u1","event":"signup","timestamp":"2026-01-01T00:00:00Z","cohort":"beta"}',
            "not valid json",
            '{"user_id":"","event":"signup","timestamp":"2026-01-01T00:01:00Z"}',
            (
                '{"user_id":"u1","event":"activate","timestamp":1767225720000,'
                '"properties":{"channel":"cli"}}'
            ),
        ]
    )
    events, stats = parse_stream(io.StringIO(raw), source_name="events.jsonl")
    assert stats.total_rows == 4
    assert stats.valid_events == 2
    assert stats.skipped_rows == 2
    assert len(events) == 2
    assert events[0].attributes["cohort"] == "beta"
    assert events[1].attributes["channel"] == "cli"


def test_parse_jsonl_strict_mode_fails_on_bad_row() -> None:
    raw = '{"user_id":"u1","event":"signup","timestamp":"bad-ts"}\n'
    with pytest.raises(EventParseError):
        parse_stream(io.StringIO(raw), source_name="events.jsonl", strict=True)


def test_parse_csv_and_custom_columns(tmp_path: Path) -> None:
    csv_file = tmp_path / "onboarding.csv"
    csv_file.write_text(
        "uid,action,ts,channel\n"
        "a1,signup,2026-02-01T10:00:00Z,organic\n"
        "a1,verify,2026-02-01T10:05:00Z,organic\n"
        "a2,signup,invalid-ts,paid\n",
        encoding="utf-8",
    )
    events, stats = load_events(
        [str(csv_file)],
        user_col="uid",
        event_col="action",
        ts_col="ts",
    )
    assert stats.total_rows == 3
    assert stats.valid_events == 2
    assert stats.skipped_rows == 1
    assert [e.event for e in events] == ["signup", "verify"]
    assert events[0].attributes["channel"] == "organic"


def test_parse_csv_missing_required_column_raises(tmp_path: Path) -> None:
    csv_file = tmp_path / "broken.csv"
    csv_file.write_text("user_id,timestamp\nu1,2026-02-01T10:00:00Z\n", encoding="utf-8")
    with pytest.raises(EventParseError, match="missing required column"):
        load_events([str(csv_file)])


def test_parse_stdin_auto_detects_tsv() -> None:
    tsv_stream = io.StringIO(
        "user_id\tevent\ttimestamp\tcohort\n"
        "u1\tsignup\t2026-03-01T00:00:00Z\tw1\n"
        "u1\tdeploy\t2026-03-01T00:10:00Z\tw1\n"
    )
    events, stats = load_events(["-"], stdin=tsv_stream)
    assert stats.valid_events == 2
    assert events[0].attributes["cohort"] == "w1"


def test_inspect_events_summarizes_counts_and_attributes() -> None:
    raw = "\n".join(
        [
            '{"user_id":"u1","event":"signup","timestamp":"2026-01-01T00:00:00Z","cohort":"a"}',
            '{"user_id":"u2","event":"signup","timestamp":"2026-01-01T01:00:00Z","cohort":"b"}',
            '{"user_id":"u1","event":"deploy","timestamp":"2026-01-01T02:00:00Z","channel":"web"}',
        ]
    )
    events, stats = parse_stream(io.StringIO(raw), source_name="in.jsonl")
    report = inspect_events(events, stats, top_k=10)
    assert report.total_events == 3
    assert report.unique_users == 2
    assert report.events[0].event == "signup"
    assert report.events[0].count == 2
    assert report.events[0].unique_users == 2
    assert "cohort" in report.detected_attributes
    assert "channel" in report.detected_attributes
