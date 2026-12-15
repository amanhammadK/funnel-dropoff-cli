"""Report renderers for ASCII terminal output, Markdown, and JSON."""

from __future__ import annotations

import json

from .models import FunnelReport, InspectReport
from .timeutil import format_duration, format_iso_utc


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _signed_pp(delta: float) -> str:
    pp = delta * 100.0
    sign = "+" if pp > 0 else ""
    return f"{sign}{pp:.1f}pp"


def _ascii_bar(ratio: float, width: int) -> str:
    clamped = max(0.0, min(1.0, ratio))
    filled = round(clamped * width)
    return "[" + ("#" * filled) + ("-" * (width - filled)) + "]"


def _render_ascii_table(
    headers: list[str],
    rows: list[list[str]],
    alignments: list[str] | None = None,
) -> list[str]:
    widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    aligns = alignments or ["l"] * len(headers)

    def _fmt(row_cells: list[str]) -> str:
        parts = []
        for idx, cell in enumerate(row_cells):
            if aligns[idx] == "r":
                parts.append(cell.rjust(widths[idx]))
            else:
                parts.append(cell.ljust(widths[idx]))
        return "  ".join(parts).rstrip()

    sep = "  ".join("-" * w for w in widths)
    out = [_fmt(headers), sep]
    out.extend(_fmt(row) for row in rows)
    return out


def render_funnel_text(report: FunnelReport, *, bar_width: int = 24) -> str:
    """Render a FunnelReport as a clean, terminal-safe ASCII report."""
    lines: list[str] = []
    window_label = format_duration(report.window_seconds) if report.window_seconds else "unbounded"
    lines.append(f"Funnel Analysis: {' -> '.join(report.steps_requested)}")
    header_meta = (
        f"Window: {window_label} | Attempt: {report.attempt_mode} | "
        f"Events: {report.total_events:,} | Unique users: {report.unique_users:,}"
    )
    if report.step_window_seconds is not None:
        header_meta += f" | Step cap: {format_duration(report.step_window_seconds)}"
    lines.append(header_meta)
    lines.append(
        f"Entered: {report.entered_users:,} | Converted: {report.converted_users:,} | "
        f"Overall conversion: {_pct(report.overall_conversion)}"
    )
    if report.bottleneck_step:
        lines.append(f"Biggest bottleneck: {report.bottleneck_step}")
    if report.parse_stats and report.parse_stats.skipped_rows > 0:
        lines.append(f"Warning: skipped {report.parse_stats.skipped_rows} malformed row(s)")

    lines.append("")
    step_headers = ["#", "Step", "Funnel", "Users", "Step%", "Cum%", "Drop%", "p50", "p90"]
    step_rows: list[list[str]] = []
    for step in report.steps:
        p50_str = format_duration(step.time_from_prev.p50_seconds) if step.time_from_prev else "-"
        p90_str = format_duration(step.time_from_prev.p90_seconds) if step.time_from_prev else "-"
        step_rows.append(
            [
                str(step.index),
                step.name,
                _ascii_bar(step.cumulative_conversion, bar_width),
                f"{step.users:,}",
                _pct(step.step_conversion),
                _pct(step.cumulative_conversion),
                _pct(step.dropoff_rate),
                p50_str,
                p90_str,
            ]
        )
    lines.extend(
        _render_ascii_table(
            step_headers,
            step_rows,
            alignments=["r", "l", "l", "r", "r", "r", "r", "r", "r"],
        )
    )

    if report.group_by is not None:
        lines.append("")
        lines.append(f"Cohort Comparison (group_by={report.group_by})")
        if not report.cohorts:
            lines.append("  No cohorts met the minimum cohort size threshold.")
        else:
            cohort_headers = [
                "Cohort",
                "Entered",
                "Converted",
                "Conv%",
                "vs Overall",
                "p50 Total",
                "p90 Total",
            ]
            cohort_rows = [
                [
                    cohort.cohort,
                    f"{cohort.entered_users:,}",
                    f"{cohort.converted_users:,}",
                    _pct(cohort.overall_conversion),
                    _signed_pp(cohort.delta_vs_overall),
                    format_duration(cohort.median_total_seconds),
                    format_duration(cohort.p90_total_seconds),
                ]
                for cohort in report.cohorts
            ]
            lines.extend(
                _render_ascii_table(
                    cohort_headers,
                    cohort_rows,
                    alignments=["l", "r", "r", "r", "r", "r", "r"],
                )
            )

    if report.dropoff_diagnostics:
        lines.append("")
        lines.append("Dropoff Diagnostics")
        for diag in report.dropoff_diagnostics:
            summary_line = (
                f"  {diag.from_step} -> {diag.to_step}: "
                f"{diag.dropped_users:,}/{diag.entered_users:,} dropped ({_pct(diag.dropoff_rate)})"
            )
            if diag.expired_after_window > 0:
                summary_line += f", {diag.expired_after_window:,} converted after window expired"
            lines.append(summary_line)
            if diag.top_last_events:
                last_str = ", ".join(
                    f"{item.event} ({item.users}, {_pct(item.share)})"
                    for item in diag.top_last_events
                )
                lines.append(f"    Top last events: {last_str}")
            if diag.top_next_events:
                next_str = ", ".join(
                    f"{item.event} ({item.users}, {_pct(item.share)})"
                    for item in diag.top_next_events
                )
                lines.append(f"    Top next events: {next_str}")

        if report.overall_dropoff_last_events:
            overall_last = ", ".join(
                f"{item.event} ({item.users}, {_pct(item.share)})"
                for item in report.overall_dropoff_last_events
            )
            lines.append(f"  Overall top dropoff last-events: {overall_last}")

    return "\n".join(lines) + "\n"


def render_funnel_markdown(report: FunnelReport) -> str:
    """Render a FunnelReport as GitHub-flavored Markdown."""
    lines: list[str] = []
    window_label = format_duration(report.window_seconds) if report.window_seconds else "unbounded"
    lines.append(f"## Funnel Analysis: {' -> '.join(report.steps_requested)}")
    lines.append("")
    lines.append(
        f"- **Window:** `{window_label}` (attempt mode: `{report.attempt_mode}`)"
        + (
            f", step cap: `{format_duration(report.step_window_seconds)}`"
            if report.step_window_seconds is not None
            else ""
        )
    )
    lines.append(
        f"- **Volume:** {report.total_events:,} events across {report.unique_users:,} unique users"
    )
    lines.append(
        f"- **Conversion:** {report.converted_users:,} / {report.entered_users:,} "
        f"({_pct(report.overall_conversion)})"
    )
    if report.bottleneck_step:
        lines.append(f"- **Biggest bottleneck:** `{report.bottleneck_step}`")
    lines.append("")

    lines.append("### Step Conversion")
    lines.append("")
    lines.append("| # | Step | Users | Step Conv | Cum Conv | Dropoff | p50 Step | p90 Step |")
    lines.append("|---:|---|---:|---:|---:|---:|---:|---:|")
    for step in report.steps:
        p50_str = format_duration(step.time_from_prev.p50_seconds) if step.time_from_prev else "-"
        p90_str = format_duration(step.time_from_prev.p90_seconds) if step.time_from_prev else "-"
        lines.append(
            f"| {step.index} | `{step.name}` | {step.users:,} | "
            f"{_pct(step.step_conversion)} | {_pct(step.cumulative_conversion)} | "
            f"{_pct(step.dropoff_rate)} | {p50_str} | {p90_str} |"
        )

    if report.group_by is not None:
        lines.append("")
        lines.append(f"### Cohort Comparison (`{report.group_by}`)")
        lines.append("")
        if not report.cohorts:
            lines.append("No cohorts met the minimum cohort size threshold.")
        else:
            lines.append(
                "| Cohort | Entered | Converted | Conv Rate | vs Overall | p50 Total | p90 Total |"
            )
            lines.append("|---|---:|---:|---:|---:|---:|---:|")
            for cohort in report.cohorts:
                lines.append(
                    f"| `{cohort.cohort}` | {cohort.entered_users:,} | "
                    f"{cohort.converted_users:,} | {_pct(cohort.overall_conversion)} | "
                    f"{_signed_pp(cohort.delta_vs_overall)} | "
                    f"{format_duration(cohort.median_total_seconds)} | "
                    f"{format_duration(cohort.p90_total_seconds)} |"
                )

    if report.dropoff_diagnostics:
        lines.append("")
        lines.append("### Dropoff Diagnostics")
        lines.append("")
        lines.append(
            "| Transition | Dropped | Dropoff Rate | Expired After Window | Top Last Events |"
        )
        lines.append("|---|---:|---:|---:|---|")
        for diag in report.dropoff_diagnostics:
            top_last = (
                ", ".join(
                    f"`{item.event}` ({item.users}, {_pct(item.share)})"
                    for item in diag.top_last_events
                )
                or "-"
            )
            lines.append(
                f"| `{diag.from_step}` -> `{diag.to_step}` | "
                f"{diag.dropped_users:,}/{diag.entered_users:,} | {_pct(diag.dropoff_rate)} | "
                f"{diag.expired_after_window:,} | {top_last} |"
            )

    return "\n".join(lines) + "\n"


def render_funnel_json(report: FunnelReport, *, indent: int = 2) -> str:
    """Render a FunnelReport as formatted JSON."""
    return json.dumps(report.to_dict(), indent=indent) + "\n"


def render_inspect_text(report: InspectReport) -> str:
    """Render an InspectReport as a plain ASCII table."""
    lines = [
        f"Events: {report.total_events:,} | Unique users: {report.unique_users:,} | "
        f"Skipped rows: {report.parse_stats.skipped_rows:,}",
        f"Time range: {format_iso_utc(report.min_timestamp)} to "
        f"{format_iso_utc(report.max_timestamp)}",
        "Detected attributes: "
        + (", ".join(report.detected_attributes) if report.detected_attributes else "(none)"),
        "",
    ]
    if not report.events:
        lines.append("No valid events found.")
        return "\n".join(lines) + "\n"

    headers = ["Event", "Count", "Unique Users"]
    rows = [[ev.event, f"{ev.count:,}", f"{ev.unique_users:,}"] for ev in report.events]
    lines.extend(_render_ascii_table(headers, rows, alignments=["l", "r", "r"]))
    return "\n".join(lines) + "\n"


def render_inspect_json(report: InspectReport, *, indent: int = 2) -> str:
    """Render an InspectReport as formatted JSON."""
    return json.dumps(report.to_dict(), indent=indent) + "\n"
