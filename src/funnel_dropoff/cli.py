"""Command-line interface for funnel-dropoff."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .engine import analyze_funnel
from .parser import EventParseError, inspect_events, load_events
from .reporter import (
    render_funnel_json,
    render_funnel_markdown,
    render_funnel_text,
    render_inspect_json,
    render_inspect_text,
)
from .sample import format_sample_records, generate_sample_records
from .timeutil import parse_duration


def _parse_steps_args(raw_steps: list[str] | None) -> list[str]:
    if not raw_steps:
        return []
    steps: list[str] = []
    for entry in raw_steps:
        for part in entry.split(","):
            cleaned = part.strip()
            if cleaned:
                steps.append(cleaned)
    return steps


def _add_input_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "inputs",
        nargs="+",
        help="Input JSONL/CSV/TSV file path(s), or '-' to read from stdin.",
    )
    parser.add_argument(
        "--input-format",
        choices=["auto", "jsonl", "csv", "tsv"],
        default="auto",
        help="Input file format (default: auto-detect from extension or content).",
    )
    parser.add_argument(
        "--user-col",
        default="user_id",
        help="Field/column name for user identifier (default: user_id).",
    )
    parser.add_argument(
        "--event-col",
        default="event",
        help="Field/column name for event name (default: event).",
    )
    parser.add_argument(
        "--ts-col",
        default="timestamp",
        help="Field/column name for event timestamp (default: timestamp).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail immediately with exit code 2 on any malformed event row.",
    )


def build_parser() -> argparse.ArgumentParser:
    """Construct the top-level argparse CLI parser."""
    parser = argparse.ArgumentParser(
        prog="funnel-dropoff",
        description=(
            "Analyze strict ordered conversion funnels, step latency percentiles, "
            "cohort splits, and dropoff diagnostics from JSONL/CSV event logs."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # --- analyze ---
    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Evaluate an ordered conversion funnel from event logs.",
    )
    _add_input_options(analyze_parser)
    analyze_parser.add_argument(
        "-s",
        "--steps",
        action="append",
        required=True,
        help="Ordered funnel steps as comma-separated names (e.g. signup,verify_email,deploy).",
    )
    analyze_parser.add_argument(
        "-w",
        "--window",
        default="7d",
        help="Maximum time from step 1 to convert (e.g. 30m, 24h, 7d, 1w, none; default: 7d).",
    )
    analyze_parser.add_argument(
        "--step-window",
        default=None,
        help="Optional maximum time allowed between consecutive steps (e.g. 24h).",
    )
    analyze_parser.add_argument(
        "--attempt-mode",
        choices=["first", "best"],
        default="first",
        help=(
            "How to handle users with multiple step-1 entries: "
            "'first' uses earliest entry, 'best' picks deepest conversion attempt (default: first)."
        ),
    )
    analyze_parser.add_argument(
        "-g",
        "--group-by",
        default=None,
        help="Optional attribute/column name to split cohorts by (e.g. cohort or channel).",
    )
    analyze_parser.add_argument(
        "--min-cohort-size",
        type=int,
        default=1,
        help="Minimum entering users required to include a cohort in output (default: 1).",
    )
    analyze_parser.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Number of top dropoff last/next events to report per transition (default: 5).",
    )
    analyze_parser.add_argument(
        "--output",
        choices=["text", "markdown", "json"],
        default="text",
        help="Report output format (default: text).",
    )
    analyze_parser.add_argument(
        "--bar-width",
        type=int,
        default=24,
        help="Width of ASCII funnel bars in text output (default: 24).",
    )
    analyze_parser.add_argument(
        "-o",
        "--out",
        default=None,
        help="Write report output to a file path instead of stdout.",
    )

    # --- inspect ---
    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Inspect event names, user counts, time range, and attributes in a log file.",
    )
    _add_input_options(inspect_parser)
    inspect_parser.add_argument(
        "--top-k",
        type=int,
        default=20,
        help="Maximum number of top events to display (default: 20).",
    )
    inspect_parser.add_argument(
        "--output",
        choices=["text", "json"],
        default="text",
        help="Inspect output format (default: text).",
    )

    # --- sample ---
    sample_parser = subparsers.add_parser(
        "sample",
        help="Generate a deterministic synthetic onboarding event log for testing.",
    )
    sample_parser.add_argument(
        "--users",
        type=int,
        default=400,
        help="Number of synthetic users to generate (default: 400).",
    )
    sample_parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="PRNG seed for reproducible output (default: 42).",
    )
    sample_parser.add_argument(
        "--format",
        choices=["jsonl", "csv"],
        default="jsonl",
        help="Output event-log format (default: jsonl).",
    )
    sample_parser.add_argument(
        "-o",
        "--out",
        default=None,
        help="Optional file path to write sample events to instead of stdout.",
    )

    return parser


def _write_output(content: str, out_path: str | None) -> None:
    if out_path is None:
        sys.stdout.write(content)
        return
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def _run_analyze(args: argparse.Namespace) -> int:
    steps = _parse_steps_args(args.steps)
    if not steps:
        sys.stderr.write("error: --steps must specify at least one non-empty event name\n")
        return 2
    if args.bar_width < 4:
        sys.stderr.write("error: --bar-width must be at least 4\n")
        return 2
    if args.min_cohort_size < 1:
        sys.stderr.write("error: --min-cohort-size must be at least 1\n")
        return 2
    if args.top_k < 1:
        sys.stderr.write("error: --top-k must be at least 1\n")
        return 2

    try:
        window_seconds = parse_duration(args.window)
        step_window_seconds = parse_duration(args.step_window)
    except ValueError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2

    try:
        events, parse_stats = load_events(
            args.inputs,
            input_format=args.input_format,
            user_col=args.user_col,
            event_col=args.event_col,
            ts_col=args.ts_col,
            strict=args.strict,
        )
    except EventParseError as exc:
        sys.stderr.write(f"parse error: {exc}\n")
        return 2
    except OSError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 1

    report = analyze_funnel(
        events,
        steps,
        window_seconds=window_seconds,
        step_window_seconds=step_window_seconds,
        attempt_mode=args.attempt_mode,
        group_by=args.group_by,
        min_cohort_size=args.min_cohort_size,
        top_k=args.top_k,
        parse_stats=parse_stats,
    )

    if args.output == "json":
        rendered = render_funnel_json(report)
    elif args.output == "markdown":
        rendered = render_funnel_markdown(report)
    else:
        rendered = render_funnel_text(report, bar_width=args.bar_width)

    _write_output(rendered, args.out)
    return 0


def _run_inspect(args: argparse.Namespace) -> int:
    if args.top_k < 1:
        sys.stderr.write("error: --top-k must be at least 1\n")
        return 2
    try:
        events, parse_stats = load_events(
            args.inputs,
            input_format=args.input_format,
            user_col=args.user_col,
            event_col=args.event_col,
            ts_col=args.ts_col,
            strict=args.strict,
        )
    except EventParseError as exc:
        sys.stderr.write(f"parse error: {exc}\n")
        return 2
    except OSError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 1

    report = inspect_events(events, parse_stats, top_k=args.top_k)
    rendered = render_inspect_json(report) if args.output == "json" else render_inspect_text(report)
    sys.stdout.write(rendered)
    return 0


def _run_sample(args: argparse.Namespace) -> int:
    if args.users < 1:
        sys.stderr.write("error: --users must be at least 1\n")
        return 2
    records = generate_sample_records(num_users=args.users, seed=args.seed)
    rendered = format_sample_records(records, fmt=args.format)
    _write_output(rendered, args.out)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning a POSIX exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "analyze":
        return _run_analyze(args)
    if args.command == "inspect":
        return _run_inspect(args)
    if args.command == "sample":
        return _run_sample(args)

    parser.print_help(sys.stderr)
    return 2
