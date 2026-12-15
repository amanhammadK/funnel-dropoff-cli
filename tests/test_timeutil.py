"""Tests for timestamp parsing, duration parsing, and formatting utilities."""

from __future__ import annotations

import pytest

from funnel_dropoff.timeutil import format_duration, parse_duration, parse_timestamp


def test_parse_timestamp_iso_utc_and_offset() -> None:
    ts_z = parse_timestamp("2026-01-15T10:00:00Z")
    ts_offset = parse_timestamp("2026-01-15T12:00:00+02:00")
    ts_naive = parse_timestamp("2026-01-15 10:00:00")
    assert ts_z == pytest.approx(ts_offset)
    assert ts_z == pytest.approx(ts_naive)


def test_parse_timestamp_epoch_seconds_and_milliseconds() -> None:
    sec = 1736935200
    ms = sec * 1000
    assert parse_timestamp(sec) == pytest.approx(float(sec))
    assert parse_timestamp(str(sec)) == pytest.approx(float(sec))
    assert parse_timestamp(ms) == pytest.approx(float(sec))
    assert parse_timestamp(str(ms)) == pytest.approx(float(sec))


@pytest.mark.parametrize("bad", ["", None, True, "not-a-timestamp", float("nan")])
def test_parse_timestamp_rejects_invalid(bad: object) -> None:
    with pytest.raises(ValueError):
        parse_timestamp(bad)


def test_parse_duration_units_and_compound() -> None:
    assert parse_duration("45s") == pytest.approx(45.0)
    assert parse_duration("30m") == pytest.approx(1800.0)
    assert parse_duration("2h") == pytest.approx(7200.0)
    assert parse_duration("7d") == pytest.approx(7 * 86400.0)
    assert parse_duration("1w") == pytest.approx(7 * 86400.0)
    assert parse_duration("1d12h") == pytest.approx(36 * 3600.0)
    assert parse_duration("none") is None
    assert parse_duration("0") is None
    assert parse_duration("unbounded") is None


@pytest.mark.parametrize("bad", ["7x", "-5d", "abc", "10d foo"])
def test_parse_duration_rejects_invalid(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_duration(bad)


def test_format_duration_scales() -> None:
    assert format_duration(None) == "-"
    assert format_duration(0.0) == "0s"
    assert format_duration(0.25) == "250ms"
    assert format_duration(42.0) == "42s"
    assert format_duration(125.0) == "2m 5s"
    assert format_duration(7500.0) == "2h 5m"
    assert format_duration(90000.0) == "1d 1h"
