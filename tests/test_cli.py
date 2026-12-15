"""Tests for the CLI commands, output renderers, and exit codes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from funnel_dropoff.cli import main


def test_sample_and_analyze_jsonl_text_markdown_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sample_file = tmp_path / "events.jsonl"
    rc = main(
        ["sample", "--users", "80", "--seed", "7", "--format", "jsonl", "-o", str(sample_file)]
    )
    assert rc == 0
    assert sample_file.exists()

    # Text output with ASCII funnel bars + cohort split
    rc = main(
        [
            "analyze",
            str(sample_file),
            "--steps",
            "signup,verify_email,create_project,invite_team,first_deploy",
            "--window",
            "7d",
            "--group-by",
            "cohort",
        ]
    )
    assert rc == 0
    text_out = capsys.readouterr().out
    assert "Funnel Analysis: signup -> verify_email -> create_project" in text_out
    assert "[#" in text_out
    assert "Cohort Comparison (group_by=cohort)" in text_out
    assert "Dropoff Diagnostics" in text_out

    # Markdown output
    rc = main(
        [
            "analyze",
            str(sample_file),
            "--steps",
            "signup,verify_email,create_project",
            "--group-by",
            "cohort",
            "--output",
            "markdown",
        ]
    )
    assert rc == 0
    md_out = capsys.readouterr().out
    assert "## Funnel Analysis: signup -> verify_email -> create_project" in md_out
    assert "| # | Step | Users | Step Conv | Cum Conv | Dropoff |" in md_out
    assert "### Cohort Comparison (`cohort`)" in md_out
    assert "### Dropoff Diagnostics" in md_out

    # JSON output written to file
    json_out_path = tmp_path / "report.json"
    rc = main(
        [
            "analyze",
            str(sample_file),
            "--steps",
            "signup,verify_email,create_project",
            "--group-by",
            "cohort",
            "--output",
            "json",
            "-o",
            str(json_out_path),
        ]
    )
    assert rc == 0
    payload = json.loads(json_out_path.read_text(encoding="utf-8"))
    assert payload["summary"]["entered_users"] == 80
    assert len(payload["steps"]) == 3
    assert len(payload["cohorts"]) == 3
    assert len(payload["dropoff_diagnostics"]["transitions"]) == 2


def test_sample_csv_and_inspect_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    csv_file = tmp_path / "events.csv"
    rc = main(["sample", "--users", "50", "--seed", "3", "--format", "csv", "-o", str(csv_file)])
    assert rc == 0

    rc = main(["inspect", str(csv_file), "--output", "json"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["unique_users"] == 50
    assert "cohort" in data["detected_attributes"]
    assert "channel" in data["detected_attributes"]
    event_names = [row["event"] for row in data["events"]]
    assert "signup" in event_names


def test_cli_exit_codes_for_invalid_inputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Missing file -> exit 1
    rc = main(["analyze", str(tmp_path / "missing.jsonl"), "--steps", "a,b"])
    assert rc == 1
    assert "not found" in capsys.readouterr().err

    # Invalid window -> exit 2
    good_file = tmp_path / "good.jsonl"
    good_file.write_text(
        '{"user_id":"u1","event":"a","timestamp":"2026-01-01T00:00:00Z"}\n',
        encoding="utf-8",
    )
    rc = main(["analyze", str(good_file), "--steps", "a,b", "--window", "99lightyears"])
    assert rc == 2
    assert "invalid duration" in capsys.readouterr().err

    # Strict parse error -> exit 2
    bad_file = tmp_path / "bad.jsonl"
    bad_file.write_text('{"user_id":"u1","event":"a","timestamp":"broken"}\n', encoding="utf-8")
    rc = main(["analyze", str(bad_file), "--steps", "a,b", "--strict"])
    assert rc == 2
    assert "parse error" in capsys.readouterr().err


def test_cli_repeated_steps_flag_and_multiple_input_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    f1 = tmp_path / "part1.jsonl"
    f2 = tmp_path / "part2.jsonl"
    f1.write_text(
        '{"user_id":"u1","event":"signup","timestamp":"2026-01-01T00:00:00Z"}\n',
        encoding="utf-8",
    )
    f2.write_text(
        '{"user_id":"u1","event":"deploy","timestamp":"2026-01-01T01:00:00Z"}\n',
        encoding="utf-8",
    )
    rc = main(
        [
            "analyze",
            str(f1),
            str(f2),
            "--steps",
            "signup",
            "--steps",
            "deploy",
            "--output",
            "json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["summary"]["entered_users"] == 1
    assert payload["summary"]["converted_users"] == 1
    assert payload["steps"][1]["time_from_prev"]["p50_seconds"] == pytest.approx(3600.0)
