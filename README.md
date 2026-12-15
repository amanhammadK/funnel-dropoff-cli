# funnel-dropoff-cli

Event-log conversion funnel analyzer for JSONL, CSV, and TSV product analytics logs. Evaluates strict ordered funnels with configurable conversion windows, computes step-to-step and cumulative conversion rates, calculates p50 and p90 time-to-convert per transition, splits results by cohort or channel, and surfaces dropoff diagnostics (top last events, immediate next detours, and conversions that occurred after the window expired).

Pure Python 3.10+ standard library runtime with zero third-party dependencies.

## Dataflow

```text
JSONL / CSV / TSV / stdin
          |
          v
  +---------------+     ISO-8601 / epoch normalization,
  |    parser     | --> custom column mapping, strict or
  +---------------+     lenient malformed-row accounting
          |
          v
  +---------------+     per-user chronological sorting,
  |    engine     | --> strict ordered step matching,
  +---------------+     window + step-window checks,
          |             p50/p90 latencies, cohort splits,
          |             and dropoff last/next-event diagnostics
          v
  +---------------+
  |   reporter    | --> ASCII funnel bars | Markdown | JSON
  +---------------+
```

## Installation

Install directly from GitHub:

```bash
pip install git+https://github.com/amanhammadK/funnel-dropoff-cli.git
```

Or install in editable mode for local development:

```bash
git clone https://github.com/amanhammadK/funnel-dropoff-cli.git
cd funnel-dropoff-cli
pip install -e .
```

Verify the installation:

```bash
funnel-dropoff --version
```

## Input Event Schema

Each record requires a user identifier, an event name, and a timestamp. Any additional columns or top-level/nested JSON properties (such as `cohort`, `channel`, or `plan`) are preserved as user attributes for `--group-by`.

JSONL example:

```json
{"user_id":"u_0001","event":"signup","timestamp":"2026-01-01T10:00:00Z","cohort":"organic","channel":"web"}
{"user_id":"u_0001","event":"verify_email","timestamp":"2026-01-01T10:04:12Z","cohort":"organic","channel":"web"}
```

CSV example:

```csv
user_id,event,timestamp,cohort,channel
u_0001,signup,2026-01-01T10:00:00Z,organic,web
u_0001,verify_email,2026-01-01T10:04:12Z,organic,web
```

Supported timestamp formats:

- ISO-8601 strings with `Z`, explicit UTC offsets, or naive UTC timestamps (`2026-01-01 10:00:00`).
- Unix epoch timestamps in seconds or milliseconds (numeric or string).

## Quickstart

Generate a deterministic synthetic onboarding log and pipe it directly into `analyze`:

```bash
funnel-dropoff sample --users 400 --seed 42 | \
  funnel-dropoff analyze - \
    --steps signup,verify_email,create_project,invite_team,first_deploy \
    --window 7d \
    --group-by cohort \
    --top-k 3
```

Sample output:

```text
Funnel Analysis: signup -> verify_email -> create_project -> invite_team -> first_deploy
Window: 7d | Attempt: first | Events: 1,413 | Unique users: 400
Entered: 400 | Converted: 118 | Overall conversion: 29.5%
Biggest bottleneck: create_project

#  Step            Funnel                      Users   Step%    Cum%  Drop%      p50      p90
-  --------------  --------------------------  -----  ------  ------  -----  -------  -------
1  signup          [########################]    400  100.0%  100.0%   0.0%        -        -
2  verify_email    [###################-----]    309   77.2%   77.2%  22.8%    6m 2s  10m 44s
3  create_project  [#############-----------]    213   68.9%   53.2%  31.1%  44m 39s   1h 27m
4  invite_team     [#########---------------]    148   69.5%   37.0%  30.5%   4h 58m   8h 37m
5  first_deploy    [#######-----------------]    118   79.7%   29.5%  20.3%   9h 26m  18h 38m

Cohort Comparison (group_by=cohort)
Cohort       Entered  Converted  Conv%  vs Overall  p50 Total  p90 Total
-----------  -------  ---------  -----  ----------  ---------  ---------
paid_search      161         25  15.5%     -14.0pp     13h 4m      1d 2h
organic          149         43  28.9%      -0.6pp    17h 22m         1d
referral          90         50  55.6%     +26.1pp    16h 35m      1d 2h

Dropoff Diagnostics
  signup -> verify_email: 91/400 dropped (22.8%), 6 converted after window expired
    Top last events: resend_verification (27, 29.7%), logout (24, 26.4%), (no further events) (23, 25.3%)
    Top next events: resend_verification (27, 29.7%), logout (24, 26.4%), (no further events) (23, 25.3%)
  verify_email -> create_project: 96/309 dropped (31.1%), 5 converted after window expired
    Top last events: (no further events) (27, 28.1%), docs_viewed (24, 25.0%), template_browsed (24, 25.0%)
    Top next events: (no further events) (27, 28.1%), docs_viewed (24, 25.0%), template_browsed (24, 25.0%)
  create_project -> invite_team: 65/213 dropped (30.5%), 2 converted after window expired
    Top last events: settings_opened (21, 32.3%), (no further events) (20, 30.8%), import_failed (13, 20.0%)
    Top next events: settings_opened (21, 32.3%), (no further events) (20, 30.8%), import_failed (13, 20.0%)
  invite_team -> first_deploy: 30/148 dropped (20.3%), 4 converted after window expired
    Top last events: sso_wall_hit (14, 46.7%), logout (9, 30.0%), (no further events) (4, 13.3%)
    Top next events: sso_wall_hit (14, 46.7%), logout (9, 30.0%), (no further events) (4, 13.3%)
  Overall top dropoff last-events: (no further events) (74, 26.2%), docs_viewed (35, 12.4%), logout (33, 11.7%)
```

### Other Common Workflows

Inspect an unfamiliar log file to discover event names and cohort attributes:

```bash
funnel-dropoff inspect events.csv --top-k 15
```

Export a GitHub-flavored Markdown report for an incident review or PR comment:

```bash
funnel-dropoff analyze day1.jsonl day2.jsonl \
  --steps signup,verify_email,create_project \
  --window 48h \
  --step-window 12h \
  --group-by channel \
  --output markdown \
  -o funnel_report.md
```

Export structured JSON with custom CSV column names and strict schema validation:

```bash
funnel-dropoff analyze raw_exports.csv \
  --user-col account_id \
  --event-col action_name \
  --ts-col occurred_at \
  --steps trial_started,workspace_created,paid_plan \
  --attempt-mode best \
  --strict \
  --output json
```

## Subcommands and Flags

### `funnel-dropoff analyze <inputs...>`

| Flag | Default | Description |
|---|---|---|
| `-s, --steps` | required | Ordered funnel steps, comma-separated or repeatable |
| `-w, --window` | `7d` | Max elapsed time from step 1 (`30m`, `24h`, `7d`, `1w`, `1d12h`, `none`) |
| `--step-window` | none | Optional max elapsed time allowed between consecutive steps |
| `--attempt-mode` | `first` | `first` uses earliest step-1 entry; `best` picks deepest valid attempt |
| `-g, --group-by` | none | Attribute or column name for cohort comparison (`cohort`, `channel`, etc.) |
| `--min-cohort-size` | `1` | Minimum entering users required to include a cohort |
| `--top-k` | `5` | Number of top dropoff last/next events reported per transition |
| `--input-format` | `auto` | `auto`, `jsonl`, `csv`, or `tsv` |
| `--user-col` | `user_id` | Field/column name for user ID |
| `--event-col` | `event` | Field/column name for event name |
| `--ts-col` | `timestamp` | Field/column name for timestamp |
| `--strict` | off | Exit with code 2 on any malformed row instead of skipping |
| `--output` | `text` | Output format: `text`, `markdown`, or `json` |
| `--bar-width` | `24` | Width of ASCII funnel bars in `text` output |
| `-o, --out` | stdout | Write report to a file path |

### `funnel-dropoff inspect <inputs...>`

| Flag | Default | Description |
|---|---|---|
| `--top-k` | `20` | Maximum number of events to list |
| `--output` | `text` | Output format: `text` or `json` |
| `--input-format` / `--user-col` / `--event-col` / `--ts-col` / `--strict` | same as `analyze` | Input parsing controls |

### `funnel-dropoff sample`

| Flag | Default | Description |
|---|---|---|
| `--users` | `400` | Number of synthetic users to generate |
| `--seed` | `42` | PRNG seed for reproducible output |
| `--format` | `jsonl` | `jsonl` or `csv` |
| `-o, --out` | stdout | Write generated events to a file path |

### Exit Codes

- `0`: Success.
- `1`: File I/O or runtime error (for example, missing input file).
- `2`: Invalid CLI arguments, invalid duration string, or `--strict` parse failure.

## Python API

The core engine and renderers can also be imported directly:

```python
from funnel_dropoff import analyze_funnel, load_events, parse_duration, render_funnel_markdown

events, stats = load_events(["events.jsonl"])
report = analyze_funnel(
    events,
    ["signup", "verify_email", "create_project"],
    window_seconds=parse_duration("7d"),
    group_by="cohort",
    parse_stats=stats,
)
print(render_funnel_markdown(report))
```

## Development

Run formatting, linting, and tests locally:

```bash
ruff format --check src tests
ruff check src tests
pytest -q
```

## License

MIT License. See [LICENSE](LICENSE).
