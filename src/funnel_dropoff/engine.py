"""Core conversion funnel evaluation, cohort breakdown, and dropoff diagnostics."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from .models import (
    CohortReport,
    DropoffStepDiagnostic,
    Event,
    EventCount,
    FunnelReport,
    LatencyStats,
    ParseStats,
    StepMetrics,
)

NO_FURTHER_EVENTS = "(no further events)"
UNKNOWN_COHORT = "(unknown)"


@dataclass(slots=True)
class _UserTrace:
    user_id: str
    matched_indices: list[int]
    cohort: str | None
    events: list[Event]


def compute_percentile(sorted_values: list[float], percentile: float) -> float:
    """Compute a linear-interpolated percentile (0..100) on a non-empty sorted list."""
    if not sorted_values:
        raise ValueError("cannot compute percentile of empty sequence")
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (percentile / 100.0) * (len(sorted_values) - 1)
    lower = int(rank)
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = rank - lower
    return sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight


def summarize_latencies(values: list[float]) -> LatencyStats | None:
    """Compute min, p50, p90, mean, and max for a list of elapsed seconds."""
    if not values:
        return None
    ordered = sorted(values)
    return LatencyStats(
        count=len(ordered),
        min_seconds=ordered[0],
        p50_seconds=compute_percentile(ordered, 50.0),
        p90_seconds=compute_percentile(ordered, 90.0),
        mean_seconds=sum(ordered) / len(ordered),
        max_seconds=ordered[-1],
    )


def _match_from_entry(
    user_events: list[Event],
    entry_idx: int,
    steps: list[str],
    window_seconds: float | None,
    step_window_seconds: float | None,
) -> list[int]:
    """Greedily match ordered funnel steps starting from entry_idx."""
    matched = [entry_idx]
    t0 = user_events[entry_idx].timestamp
    prev_idx = entry_idx
    prev_ts = t0

    for target_step in steps[1:]:
        found_idx: int | None = None
        for idx in range(prev_idx + 1, len(user_events)):
            candidate = user_events[idx]
            if window_seconds is not None and (candidate.timestamp - t0) > window_seconds:
                break
            if (
                step_window_seconds is not None
                and (candidate.timestamp - prev_ts) > step_window_seconds
            ):
                break
            if candidate.event == target_step:
                found_idx = idx
                break
        if found_idx is None:
            break
        matched.append(found_idx)
        prev_idx = found_idx
        prev_ts = user_events[found_idx].timestamp

    return matched


def _evaluate_user(
    user_events: list[Event],
    steps: list[str],
    window_seconds: float | None,
    step_window_seconds: float | None,
    attempt_mode: str,
) -> list[int] | None:
    """Evaluate a user's chronologically sorted events against the ordered funnel."""
    entry_step = steps[0]
    entry_indices = [idx for idx, ev in enumerate(user_events) if ev.event == entry_step]
    if not entry_indices:
        return None

    if attempt_mode == "first":
        return _match_from_entry(
            user_events,
            entry_indices[0],
            steps,
            window_seconds,
            step_window_seconds,
        )

    best_match: list[int] | None = None
    best_duration: float = float("inf")
    for entry_idx in entry_indices:
        candidate = _match_from_entry(
            user_events,
            entry_idx,
            steps,
            window_seconds,
            step_window_seconds,
        )
        duration = user_events[candidate[-1]].timestamp - user_events[candidate[0]].timestamp
        if (
            best_match is None
            or len(candidate) > len(best_match)
            or (len(candidate) == len(best_match) and duration < best_duration)
        ):
            best_match = candidate
            best_duration = duration
        # Early exit if user reached the final step with zero duration.
        if len(best_match) == len(steps) and best_duration == 0.0:
            break

    return best_match


def _resolve_cohort(
    user_events: list[Event],
    entry_idx: int,
    group_by: str | None,
) -> str | None:
    if group_by is None:
        return None
    entry_val = user_events[entry_idx].attributes.get(group_by)
    if entry_val:
        return entry_val
    for ev in user_events:
        val = ev.attributes.get(group_by)
        if val:
            return val
    return UNKNOWN_COHORT


def _build_step_metrics(steps: list[str], traces: list[_UserTrace]) -> list[StepMetrics]:
    """Aggregate per-step conversion rates and transition latencies."""
    num_steps = len(steps)
    step_counts = [0] * num_steps
    from_prev_deltas: list[list[float]] = [[] for _ in range(num_steps)]
    from_start_deltas: list[list[float]] = [[] for _ in range(num_steps)]

    for trace in traces:
        matched = trace.matched_indices
        t0 = trace.events[matched[0]].timestamp
        for step_idx, ev_idx in enumerate(matched):
            step_counts[step_idx] += 1
            if step_idx > 0:
                curr_ts = trace.events[ev_idx].timestamp
                prev_ts = trace.events[matched[step_idx - 1]].timestamp
                from_prev_deltas[step_idx].append(curr_ts - prev_ts)
                from_start_deltas[step_idx].append(curr_ts - t0)

    entered = step_counts[0] if num_steps > 0 else 0
    metrics: list[StepMetrics] = []
    for idx, step_name in enumerate(steps):
        users = step_counts[idx]
        if idx == 0:
            step_conv = 1.0 if users > 0 else 0.0
            cum_conv = 1.0 if users > 0 else 0.0
            drop_count = 0
            drop_rate = 0.0
        else:
            prev_users = step_counts[idx - 1]
            step_conv = (users / prev_users) if prev_users > 0 else 0.0
            cum_conv = (users / entered) if entered > 0 else 0.0
            drop_count = prev_users - users
            drop_rate = (drop_count / prev_users) if prev_users > 0 else 0.0

        metrics.append(
            StepMetrics(
                index=idx + 1,
                name=step_name,
                users=users,
                step_conversion=step_conv,
                cumulative_conversion=cum_conv,
                dropoff_count=drop_count,
                dropoff_rate=drop_rate,
                time_from_prev=summarize_latencies(from_prev_deltas[idx]) if idx > 0 else None,
                time_from_start=summarize_latencies(from_start_deltas[idx]) if idx > 0 else None,
            )
        )
    return metrics


def _top_counts(counter: Counter[str], denominator: int, top_k: int) -> list[EventCount]:
    if not counter or denominator <= 0:
        return []
    ordered = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    if top_k > 0:
        ordered = ordered[:top_k]
    return [
        EventCount(event=name, users=count, share=count / denominator) for name, count in ordered
    ]


def _build_dropoff_diagnostics(
    steps: list[str],
    traces: list[_UserTrace],
    window_seconds: float | None,
    step_window_seconds: float | None,
    top_k: int,
) -> tuple[list[DropoffStepDiagnostic], list[EventCount]]:
    """Diagnose where and why users fail to advance at each funnel transition."""
    diagnostics: list[DropoffStepDiagnostic] = []
    overall_last_counter: Counter[str] = Counter()
    total_dropped = 0

    for transition_idx in range(len(steps) - 1):
        from_step = steps[transition_idx]
        to_step = steps[transition_idx + 1]
        entered_at_step = 0
        dropped_at_step = 0
        expired_after_window = 0
        last_events: Counter[str] = Counter()
        next_events: Counter[str] = Counter()

        for trace in traces:
            if len(trace.matched_indices) <= transition_idx:
                continue
            entered_at_step += 1
            if len(trace.matched_indices) > transition_idx + 1:
                continue

            dropped_at_step += 1
            total_dropped += 1
            last_matched_idx = trace.matched_indices[transition_idx]
            t0 = trace.events[trace.matched_indices[0]].timestamp
            t_last = trace.events[last_matched_idx].timestamp

            # Determine active window cutoff for post-step activity.
            cutoff: float | None = None
            if window_seconds is not None:
                cutoff = t0 + window_seconds
            if step_window_seconds is not None:
                step_cutoff = t_last + step_window_seconds
                cutoff = step_cutoff if cutoff is None else min(cutoff, step_cutoff)

            in_window_after: list[Event] = []
            did_expire = False
            for candidate in trace.events[last_matched_idx + 1 :]:
                if cutoff is not None and candidate.timestamp > cutoff:
                    if candidate.event == to_step:
                        did_expire = True
                    continue
                in_window_after.append(candidate)

            if did_expire:
                expired_after_window += 1

            if in_window_after:
                first_after = in_window_after[0].event
                last_after = in_window_after[-1].event
            else:
                first_after = NO_FURTHER_EVENTS
                last_after = NO_FURTHER_EVENTS

            next_events[first_after] += 1
            last_events[last_after] += 1
            overall_last_counter[last_after] += 1

        dropoff_rate = (dropped_at_step / entered_at_step) if entered_at_step > 0 else 0.0
        diagnostics.append(
            DropoffStepDiagnostic(
                from_step=from_step,
                to_step=to_step,
                entered_users=entered_at_step,
                dropped_users=dropped_at_step,
                dropoff_rate=dropoff_rate,
                expired_after_window=expired_after_window,
                top_last_events=_top_counts(last_events, dropped_at_step, top_k),
                top_next_events=_top_counts(next_events, dropped_at_step, top_k),
            )
        )

    overall_top = _top_counts(overall_last_counter, total_dropped, top_k)
    return diagnostics, overall_top


def _find_bottleneck_step(steps: list[StepMetrics]) -> str | None:
    """Identify the step with the highest dropoff rate (breaking ties by dropoff count)."""
    candidates = [step for step in steps[1:] if step.dropoff_count > 0]
    if not candidates:
        return None
    worst = max(candidates, key=lambda step: (step.dropoff_rate, step.dropoff_count, -step.index))
    return worst.name


def analyze_funnel(
    events: list[Event],
    steps: list[str],
    *,
    window_seconds: float | None = None,
    step_window_seconds: float | None = None,
    attempt_mode: str = "first",
    group_by: str | None = None,
    min_cohort_size: int = 1,
    top_k: int = 5,
    parse_stats: ParseStats | None = None,
) -> FunnelReport:
    """Evaluate a strict ordered conversion funnel over a list of events."""
    cleaned_steps = [s.strip() for s in steps if s and s.strip()]
    if not cleaned_steps:
        raise ValueError("at least one funnel step is required")
    if attempt_mode not in {"first", "best"}:
        raise ValueError(f"unsupported attempt_mode: {attempt_mode!r} (expected 'first' or 'best')")
    if window_seconds is not None and window_seconds <= 0:
        raise ValueError("window_seconds must be positive or None")
    if step_window_seconds is not None and step_window_seconds <= 0:
        raise ValueError("step_window_seconds must be positive or None")
    if min_cohort_size < 1:
        raise ValueError("min_cohort_size must be at least 1")

    events_by_user: dict[str, list[Event]] = defaultdict(list)
    for ev in events:
        events_by_user[ev.user_id].append(ev)

    traces: list[_UserTrace] = []
    for user_id, user_events in events_by_user.items():
        user_events.sort(key=lambda ev: (ev.timestamp, ev.source_order))
        matched = _evaluate_user(
            user_events,
            cleaned_steps,
            window_seconds,
            step_window_seconds,
            attempt_mode,
        )
        if matched is None:
            continue
        cohort = _resolve_cohort(user_events, matched[0], group_by)
        traces.append(
            _UserTrace(
                user_id=user_id,
                matched_indices=matched,
                cohort=cohort,
                events=user_events,
            )
        )

    step_metrics = _build_step_metrics(cleaned_steps, traces)
    entered_users = step_metrics[0].users
    converted_users = step_metrics[-1].users
    overall_conversion = (converted_users / entered_users) if entered_users > 0 else 0.0
    bottleneck = _find_bottleneck_step(step_metrics)
    diagnostics, overall_last = _build_dropoff_diagnostics(
        cleaned_steps,
        traces,
        window_seconds,
        step_window_seconds,
        top_k,
    )

    cohorts: list[CohortReport] = []
    if group_by is not None:
        by_cohort: dict[str, list[_UserTrace]] = defaultdict(list)
        for trace in traces:
            by_cohort[trace.cohort or UNKNOWN_COHORT].append(trace)

        for cohort_name, cohort_traces in by_cohort.items():
            if len(cohort_traces) < min_cohort_size:
                continue
            cohort_steps = _build_step_metrics(cleaned_steps, cohort_traces)
            c_entered = cohort_steps[0].users
            c_converted = cohort_steps[-1].users
            c_conv = (c_converted / c_entered) if c_entered > 0 else 0.0
            final_latency = cohort_steps[-1].time_from_start
            cohorts.append(
                CohortReport(
                    cohort=cohort_name,
                    entered_users=c_entered,
                    converted_users=c_converted,
                    overall_conversion=c_conv,
                    delta_vs_overall=c_conv - overall_conversion,
                    median_total_seconds=final_latency.p50_seconds if final_latency else None,
                    p90_total_seconds=final_latency.p90_seconds if final_latency else None,
                    steps=cohort_steps,
                )
            )
        cohorts.sort(key=lambda item: (-item.entered_users, item.cohort))

    return FunnelReport(
        steps_requested=cleaned_steps,
        window_seconds=window_seconds,
        step_window_seconds=step_window_seconds,
        attempt_mode=attempt_mode,
        total_events=len(events),
        unique_users=len(events_by_user),
        entered_users=entered_users,
        converted_users=converted_users,
        overall_conversion=overall_conversion,
        steps=step_metrics,
        bottleneck_step=bottleneck,
        dropoff_diagnostics=diagnostics,
        overall_dropoff_last_events=overall_last,
        group_by=group_by,
        cohorts=cohorts,
        parse_stats=parse_stats,
    )
