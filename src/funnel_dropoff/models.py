"""Data models for event-log funnel analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Event:
    """Normalized product analytics event."""

    user_id: str
    event: str
    timestamp: float
    attributes: dict[str, str] = field(default_factory=dict)
    source_order: int = 0


@dataclass(slots=True)
class ParseStats:
    """Summary of records processed while parsing input streams."""

    total_rows: int = 0
    valid_events: int = 0
    skipped_rows: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class LatencyStats:
    """Distribution statistics for time-to-convert in seconds."""

    count: int
    min_seconds: float
    p50_seconds: float
    p90_seconds: float
    mean_seconds: float
    max_seconds: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "count": self.count,
            "min_seconds": round(self.min_seconds, 3),
            "p50_seconds": round(self.p50_seconds, 3),
            "p90_seconds": round(self.p90_seconds, 3),
            "mean_seconds": round(self.mean_seconds, 3),
            "max_seconds": round(self.max_seconds, 3),
        }


@dataclass(frozen=True, slots=True)
class StepMetrics:
    """Conversion and timing metrics for a single funnel step."""

    index: int
    name: str
    users: int
    step_conversion: float
    cumulative_conversion: float
    dropoff_count: int
    dropoff_rate: float
    time_from_prev: LatencyStats | None = None
    time_from_start: LatencyStats | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "name": self.name,
            "users": self.users,
            "step_conversion": round(self.step_conversion, 6),
            "cumulative_conversion": round(self.cumulative_conversion, 6),
            "dropoff_count": self.dropoff_count,
            "dropoff_rate": round(self.dropoff_rate, 6),
            "time_from_prev": self.time_from_prev.to_dict() if self.time_from_prev else None,
            "time_from_start": self.time_from_start.to_dict() if self.time_from_start else None,
        }


@dataclass(frozen=True, slots=True)
class EventCount:
    """Frequency count for a diagnostic event."""

    event: str
    users: int
    share: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "event": self.event,
            "users": self.users,
            "share": round(self.share, 6),
        }


@dataclass(frozen=True, slots=True)
class DropoffStepDiagnostic:
    """Dropoff diagnostic breakdown for a single funnel transition."""

    from_step: str
    to_step: str
    entered_users: int
    dropped_users: int
    dropoff_rate: float
    expired_after_window: int
    top_last_events: list[EventCount]
    top_next_events: list[EventCount]

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_step": self.from_step,
            "to_step": self.to_step,
            "entered_users": self.entered_users,
            "dropped_users": self.dropped_users,
            "dropoff_rate": round(self.dropoff_rate, 6),
            "expired_after_window": self.expired_after_window,
            "top_last_events": [item.to_dict() for item in self.top_last_events],
            "top_next_events": [item.to_dict() for item in self.top_next_events],
        }


@dataclass(frozen=True, slots=True)
class CohortReport:
    """Funnel summary for a single cohort/segment value."""

    cohort: str
    entered_users: int
    converted_users: int
    overall_conversion: float
    delta_vs_overall: float
    median_total_seconds: float | None
    p90_total_seconds: float | None
    steps: list[StepMetrics]

    def to_dict(self) -> dict[str, Any]:
        return {
            "cohort": self.cohort,
            "entered_users": self.entered_users,
            "converted_users": self.converted_users,
            "overall_conversion": round(self.overall_conversion, 6),
            "delta_vs_overall": round(self.delta_vs_overall, 6),
            "median_total_seconds": (
                round(self.median_total_seconds, 3)
                if self.median_total_seconds is not None
                else None
            ),
            "p90_total_seconds": (
                round(self.p90_total_seconds, 3) if self.p90_total_seconds is not None else None
            ),
            "steps": [step.to_dict() for step in self.steps],
        }


@dataclass(frozen=True, slots=True)
class FunnelReport:
    """Complete funnel analysis result."""

    steps_requested: list[str]
    window_seconds: float | None
    step_window_seconds: float | None
    attempt_mode: str
    total_events: int
    unique_users: int
    entered_users: int
    converted_users: int
    overall_conversion: float
    steps: list[StepMetrics]
    bottleneck_step: str | None
    dropoff_diagnostics: list[DropoffStepDiagnostic]
    overall_dropoff_last_events: list[EventCount]
    group_by: str | None = None
    cohorts: list[CohortReport] = field(default_factory=list)
    parse_stats: ParseStats | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "config": {
                "steps": self.steps_requested,
                "window_seconds": self.window_seconds,
                "step_window_seconds": self.step_window_seconds,
                "attempt_mode": self.attempt_mode,
                "group_by": self.group_by,
            },
            "summary": {
                "total_events": self.total_events,
                "unique_users": self.unique_users,
                "entered_users": self.entered_users,
                "converted_users": self.converted_users,
                "overall_conversion": round(self.overall_conversion, 6),
                "bottleneck_step": self.bottleneck_step,
            },
            "steps": [step.to_dict() for step in self.steps],
            "dropoff_diagnostics": {
                "overall_top_last_events": [
                    item.to_dict() for item in self.overall_dropoff_last_events
                ],
                "transitions": [diag.to_dict() for diag in self.dropoff_diagnostics],
            },
        }
        if self.group_by is not None:
            payload["cohorts"] = [cohort.to_dict() for cohort in self.cohorts]
        if self.parse_stats is not None:
            payload["parse_stats"] = {
                "total_rows": self.parse_stats.total_rows,
                "valid_events": self.parse_stats.valid_events,
                "skipped_rows": self.parse_stats.skipped_rows,
            }
        return payload


@dataclass(frozen=True, slots=True)
class EventSummary:
    """Summary metrics for one distinct event name during inspection."""

    event: str
    count: int
    unique_users: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "event": self.event,
            "count": self.count,
            "unique_users": self.unique_users,
        }


@dataclass(frozen=True, slots=True)
class InspectReport:
    """Overview of an event-log dataset."""

    total_events: int
    unique_users: int
    min_timestamp: float | None
    max_timestamp: float | None
    detected_attributes: list[str]
    events: list[EventSummary]
    parse_stats: ParseStats

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_events": self.total_events,
            "unique_users": self.unique_users,
            "min_timestamp": self.min_timestamp,
            "max_timestamp": self.max_timestamp,
            "detected_attributes": self.detected_attributes,
            "events": [ev.to_dict() for ev in self.events],
            "parse_stats": {
                "total_rows": self.parse_stats.total_rows,
                "valid_events": self.parse_stats.valid_events,
                "skipped_rows": self.parse_stats.skipped_rows,
            },
        }
