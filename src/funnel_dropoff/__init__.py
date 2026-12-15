"""Event-log conversion funnel analyzer and dropoff diagnostics CLI."""

from .engine import analyze_funnel, compute_percentile, summarize_latencies
from .models import (
    CohortReport,
    DropoffStepDiagnostic,
    Event,
    EventCount,
    EventSummary,
    FunnelReport,
    InspectReport,
    LatencyStats,
    ParseStats,
    StepMetrics,
)
from .parser import EventParseError, inspect_events, load_events, parse_stream
from .reporter import (
    render_funnel_json,
    render_funnel_markdown,
    render_funnel_text,
    render_inspect_json,
    render_inspect_text,
)
from .timeutil import format_duration, parse_duration, parse_timestamp

__version__ = "0.1.0"

__all__ = [
    "CohortReport",
    "DropoffStepDiagnostic",
    "Event",
    "EventCount",
    "EventParseError",
    "EventSummary",
    "FunnelReport",
    "InspectReport",
    "LatencyStats",
    "ParseStats",
    "StepMetrics",
    "__version__",
    "analyze_funnel",
    "compute_percentile",
    "format_duration",
    "inspect_events",
    "load_events",
    "parse_duration",
    "parse_stream",
    "parse_timestamp",
    "render_funnel_json",
    "render_funnel_markdown",
    "render_funnel_text",
    "render_inspect_json",
    "render_inspect_text",
    "summarize_latencies",
]
