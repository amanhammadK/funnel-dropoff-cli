"""Tests for the conversion funnel evaluation engine."""

from __future__ import annotations

import pytest

from funnel_dropoff.engine import NO_FURTHER_EVENTS, analyze_funnel, compute_percentile
from funnel_dropoff.models import Event


def _ev(
    user_id: str,
    event: str,
    ts: float,
    *,
    cohort: str | None = None,
    order: int = 0,
) -> Event:
    attrs = {"cohort": cohort} if cohort is not None else {}
    return Event(
        user_id=user_id,
        event=event,
        timestamp=ts,
        attributes=attrs,
        source_order=order,
    )


def test_strict_ordering_and_out_of_order_log_sorting() -> None:
    events = [
        # u1 events arrive out of timestamp order in the log but represent valid progression.
        _ev("u1", "deploy", 300.0, order=0),
        _ev("u1", "signup", 100.0, order=1),
        _ev("u1", "verify", 200.0, order=2),
        # u2 triggers deploy BEFORE verify; should stop at signup->verify.
        _ev("u2", "signup", 100.0, order=3),
        _ev("u2", "deploy", 150.0, order=4),
        _ev("u2", "verify", 250.0, order=5),
        # u3 never triggers signup, so should not enter the funnel.
        _ev("u3", "verify", 100.0, order=6),
        _ev("u3", "deploy", 200.0, order=7),
    ]
    report = analyze_funnel(events, ["signup", "verify", "deploy"])
    assert report.unique_users == 3
    assert report.entered_users == 2
    assert report.converted_users == 1
    assert report.overall_conversion == pytest.approx(0.5)
    assert [s.users for s in report.steps] == [2, 2, 1]
    assert report.steps[1].step_conversion == pytest.approx(1.0)
    assert report.steps[2].step_conversion == pytest.approx(0.5)
    assert report.steps[2].cumulative_conversion == pytest.approx(0.5)
    assert report.bottleneck_step == "deploy"


def test_conversion_window_and_expired_after_window_diagnostic() -> None:
    events = [
        # u1 converts within 100s window.
        _ev("u1", "signup", 0.0),
        _ev("u1", "verify", 40.0),
        _ev("u1", "deploy", 90.0),
        # u2 verifies within window, hits an error, then deploys AFTER window expires.
        _ev("u2", "signup", 0.0),
        _ev("u2", "verify", 50.0),
        _ev("u2", "billing_error", 80.0),
        _ev("u2", "deploy", 150.0),
        # u3 verifies and goes completely silent.
        _ev("u3", "signup", 0.0),
        _ev("u3", "verify", 60.0),
    ]
    report = analyze_funnel(events, ["signup", "verify", "deploy"], window_seconds=100.0)
    assert [s.users for s in report.steps] == [3, 3, 1]
    assert report.overall_conversion == pytest.approx(1 / 3)

    verify_to_deploy = report.dropoff_diagnostics[1]
    assert verify_to_deploy.from_step == "verify"
    assert verify_to_deploy.to_step == "deploy"
    assert verify_to_deploy.dropped_users == 2
    assert verify_to_deploy.expired_after_window == 1
    top_last = {item.event: item.users for item in verify_to_deploy.top_last_events}
    assert top_last == {"billing_error": 1, NO_FURTHER_EVENTS: 1}


def test_step_window_caps_consecutive_transition() -> None:
    events = [
        _ev("u1", "signup", 0.0),
        _ev("u1", "verify", 20.0),
        _ev("u1", "deploy", 90.0),  # 70s after verify (> step_window=60s)
    ]
    report = analyze_funnel(
        events,
        ["signup", "verify", "deploy"],
        window_seconds=200.0,
        step_window_seconds=60.0,
    )
    assert [s.users for s in report.steps] == [1, 1, 0]
    assert report.dropoff_diagnostics[1].expired_after_window == 1


def test_attempt_mode_first_vs_best() -> None:
    events = [
        # First signup attempt fails to convert within 100s; second signup converts in 20s.
        _ev("u1", "signup", 0.0),
        _ev("u1", "signup", 500.0),
        _ev("u1", "verify", 520.0),
    ]
    first_report = analyze_funnel(
        events,
        ["signup", "verify"],
        window_seconds=100.0,
        attempt_mode="first",
    )
    best_report = analyze_funnel(
        events,
        ["signup", "verify"],
        window_seconds=100.0,
        attempt_mode="best",
    )
    assert first_report.converted_users == 0
    assert best_report.converted_users == 1
    assert best_report.steps[1].time_from_prev is not None
    assert best_report.steps[1].time_from_prev.p50_seconds == pytest.approx(20.0)


def test_latency_percentiles_p50_and_p90() -> None:
    # Ten users with step durations 10, 20, ..., 100 seconds.
    events: list[Event] = []
    for i in range(1, 11):
        events.append(_ev(f"u{i}", "start", 1000.0))
        events.append(_ev(f"u{i}", "finish", 1000.0 + i * 10.0))

    report = analyze_funnel(events, ["start", "finish"])
    lat = report.steps[1].time_from_prev
    assert lat is not None
    assert lat.count == 10
    assert lat.min_seconds == pytest.approx(10.0)
    assert lat.max_seconds == pytest.approx(100.0)
    assert lat.p50_seconds == pytest.approx(55.0)
    assert lat.p90_seconds == pytest.approx(91.0)
    assert compute_percentile([10.0], 90.0) == pytest.approx(10.0)


def test_cohort_split_and_min_cohort_size_filter() -> None:
    events = [
        # organic: 2/2 convert (100%)
        _ev("u1", "signup", 0.0, cohort="organic"),
        _ev("u1", "buy", 100.0, cohort="organic"),
        _ev("u2", "signup", 0.0, cohort="organic"),
        _ev("u2", "buy", 200.0, cohort="organic"),
        # paid: 0/2 convert (0%)
        _ev("u3", "signup", 0.0, cohort="paid"),
        _ev("u4", "signup", 0.0, cohort="paid"),
        # tiny: 1/1 convert (filtered out by min_cohort_size=2)
        _ev("u5", "signup", 0.0, cohort="tiny"),
        _ev("u5", "buy", 50.0, cohort="tiny"),
    ]
    report = analyze_funnel(
        events,
        ["signup", "buy"],
        group_by="cohort",
        min_cohort_size=2,
    )
    assert report.overall_conversion == pytest.approx(3 / 5)
    assert [c.cohort for c in report.cohorts] == ["organic", "paid"]
    organic, paid = report.cohorts
    assert organic.overall_conversion == pytest.approx(1.0)
    assert organic.delta_vs_overall == pytest.approx(0.4)
    assert organic.median_total_seconds == pytest.approx(150.0)
    assert paid.overall_conversion == pytest.approx(0.0)
    assert paid.delta_vs_overall == pytest.approx(-0.6)
    assert paid.median_total_seconds is None


def test_repeated_step_name_in_funnel() -> None:
    events = [
        _ev("u1", "page_view", 10.0, order=0),
        _ev("u1", "add_to_cart", 20.0, order=1),
        _ev("u1", "page_view", 30.0, order=2),
        # u2 never triggers a second page_view after add_to_cart.
        _ev("u2", "page_view", 10.0, order=3),
        _ev("u2", "add_to_cart", 20.0, order=4),
    ]
    report = analyze_funnel(events, ["page_view", "add_to_cart", "page_view"])
    assert [s.users for s in report.steps] == [2, 2, 1]


def test_empty_events_returns_zero_report() -> None:
    report = analyze_funnel([], ["signup", "verify"])
    assert report.entered_users == 0
    assert report.converted_users == 0
    assert report.overall_conversion == 0.0
    assert report.bottleneck_step is None
    assert [s.users for s in report.steps] == [0, 0]
