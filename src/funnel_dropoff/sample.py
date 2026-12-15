"""Deterministic synthetic event-log generator for demos and testing."""

from __future__ import annotations

import csv
import io
import json
import random
from datetime import datetime, timedelta, timezone
from typing import Any

DEFAULT_SAMPLE_STEPS = [
    "signup",
    "verify_email",
    "create_project",
    "invite_team",
    "first_deploy",
]

_COHORTS = [
    ("organic", 0.40, 1.08),
    ("paid_search", 0.35, 0.88),
    ("referral", 0.25, 1.22),
]

_CHANNELS = ["web", "cli", "github_oauth"]

_DROPOFF_EVENTS = {
    "signup": ["resend_verification", "pricing_viewed", "logout"],
    "verify_email": ["docs_viewed", "template_browsed", "billing_modal_opened"],
    "create_project": ["import_failed", "docs_viewed", "settings_opened"],
    "invite_team": ["sso_wall_hit", "billing_upgrade_viewed", "logout"],
}


def generate_sample_records(
    *,
    num_users: int = 400,
    seed: int = 42,
    start_iso: str = "2026-01-01T00:00:00Z",
) -> list[dict[str, Any]]:
    """Generate realistic multi-step SaaS onboarding event records."""
    if num_users < 1:
        raise ValueError("num_users must be at least 1")

    rng = random.Random(seed)
    base_dt = datetime.fromisoformat(start_iso.replace("Z", "+00:00")).astimezone(timezone.utc)

    cohort_names = [c[0] for c in _COHORTS]
    cohort_weights = [c[1] for c in _COHORTS]
    cohort_mult = {c[0]: c[2] for c in _COHORTS}

    base_rates = [0.76, 0.64, 0.58, 0.72]
    step_delays_sec = [
        (30, 900),
        (120, 7200),
        (300, 43200),
        (600, 86400),
    ]

    records: list[dict[str, Any]] = []

    for idx in range(1, num_users + 1):
        user_id = f"u_{idx:04d}"
        cohort = rng.choices(cohort_names, weights=cohort_weights, k=1)[0]
        channel = rng.choice(_CHANNELS)
        mult = cohort_mult[cohort]

        ts = base_dt + timedelta(seconds=rng.randint(0, 14 * 86400))
        records.append(
            {
                "user_id": user_id,
                "event": DEFAULT_SAMPLE_STEPS[0],
                "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "cohort": cohort,
                "channel": channel,
            }
        )

        current_ts = ts
        for step_idx in range(len(base_rates)):
            from_step = DEFAULT_SAMPLE_STEPS[step_idx]
            next_step = DEFAULT_SAMPLE_STEPS[step_idx + 1]
            prob = min(0.95, base_rates[step_idx] * mult)

            if rng.random() < prob:
                low, high = step_delays_sec[step_idx]
                delta = int(rng.triangular(low, high, low + (high - low) * 0.25))
                current_ts = current_ts + timedelta(seconds=delta)
                records.append(
                    {
                        "user_id": user_id,
                        "event": next_step,
                        "timestamp": current_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "cohort": cohort,
                        "channel": channel,
                    }
                )
            else:
                # Some dropped users emit diagnostic events before churning.
                if rng.random() < 0.78:
                    detour = rng.choice(_DROPOFF_EVENTS[from_step])
                    detour_ts = current_ts + timedelta(seconds=rng.randint(15, 1800))
                    records.append(
                        {
                            "user_id": user_id,
                            "event": detour,
                            "timestamp": detour_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "cohort": cohort,
                            "channel": channel,
                        }
                    )
                # Small fraction convert late (after a 7d window) to test expiration tracking.
                if rng.random() < 0.08:
                    late_ts = ts + timedelta(days=rng.randint(8, 14), seconds=rng.randint(0, 3600))
                    records.append(
                        {
                            "user_id": user_id,
                            "event": next_step,
                            "timestamp": late_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "cohort": cohort,
                            "channel": channel,
                        }
                    )
                break

    records.sort(key=lambda row: (row["timestamp"], row["user_id"]))
    return records


def format_sample_records(records: list[dict[str, Any]], fmt: str = "jsonl") -> str:
    """Serialize sample event records as JSONL or CSV."""
    fmt_lower = fmt.lower()
    if fmt_lower == "jsonl":
        return "\n".join(json.dumps(row, separators=(",", ":")) for row in records) + "\n"
    if fmt_lower == "csv":
        buf = io.StringIO()
        fieldnames = ["user_id", "event", "timestamp", "cohort", "channel"]
        writer = csv.DictWriter(buf, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
        return buf.getvalue()
    raise ValueError(f"unsupported sample format: {fmt!r} (expected 'jsonl' or 'csv')")
