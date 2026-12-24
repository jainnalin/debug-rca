# debug_RCA — LangGraph pipeline

Standalone Python implementation of the debug_RCA multi-agent RCA flow, powered by **LangGraph** (orchestration) and **Claude** (report synthesis). It runs the same pipeline as the Devin skills — outside Devin — with real API/CLI integrations.

## Architecture

```
incident input
   │
   ├─ intake            → extract incident ID, default 24h window
   ├─ resolve_service   → match against config/services.yaml
   ├─ fetch_pagerduty   → incident details, timeline (anchors window)
   ├─ fan-out (parallel Send):
   │    ├─ slack        → artifacts/slack/
   │    ├─ splunk       → artifacts/splunk/
   │    ├─ newrelic     → artifacts/newrelic/
   │    ├─ cloudwatch   → artifacts/cloudwatch/
   │    └─ github       → artifacts/triage/changes.json
   ├─ analyze_patterns  → index input/RCAdocs/
   ├─ write_report      → Claude synthesis → report.md + report.pdf
   └─ score_report      → independent hypothesis audit → appends "## Score audit" + regenerates PDF
```

State is a `langgraph` `RCAState` (TypedDict) with an `operator.add` reducer for findings. Each investigator writes artifacts to the repo's `artifacts/` tree and returns a status finding — unavailable sources degrade gracefully instead of failing the run.

## Setup

```bash
cd framework
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in credentials
```

## Usage

```bash
python -m debug_rca "Q3UYLJ70P755Z3"
python -m debug_rca "https://workspace.slack.com/archives/C123/p1780815772691679"
python -m debug_rca payments-api --start 2026-12-20T14:00:00Z --end 2026-12-20T15:30:00Z
python -m debug_rca "INC-123" --thread-id inc-123   # checkpointed run — resume/retry safe
```

**Checkpointing**: pass `--thread-id` to persist graph state to `artifacts/triage/checkpoints.sqlite` (via `langgraph-checkpoint-sqlite`). Re-running with the same thread id resumes from the last completed node instead of restarting.

Output: per-source status lines, then `artifacts/triage/<service>-<incident>-report.md` + `.pdf`.

## Credentials

See `.env.example`. Summary:

| Source | Env vars | Fallback |
|--------|----------|----------|
| Claude (report) | `ANTHROPIC_API_KEY` | placeholder report without it |
| PagerDuty | `PAGERDUTY_API_KEY` | — |
| Slack | `SLACK_BOT_TOKEN` | — |
| Splunk | `SPLUNK_URL`, `SPLUNK_TOKEN` | — |
| New Relic | `NEW_RELIC_API_KEY` | account IDs from `config/services.yaml` |
| CloudWatch | AWS CLI creds / `AWS_*` env | boto3 default chain |
| GitHub | — | `gh auth login` |

`.env` is gitignored. Non-secret identifiers (indexes, channels, account IDs) live in `config/services.yaml` — same file the Devin skills use.

## Layout

```
framework/
├── requirements.txt
├── .env.example
└── debug_rca/
    ├── __main__.py      # CLI
    ├── graph.py         # LangGraph StateGraph + Send fan-out
    ├── nodes.py         # pipeline nodes (mirrors .agents/ roles)
    ├── tools.py         # API clients (PD, Slack, Splunk, NR, CW, gh)
    ├── state.py         # RCAState
    └── config.py        # services.yaml loader, .env loader, artifact helpers
```

## Relationship to the Devin skills

The `.agents/` markdown agents/skills remain the primary interface inside Devin sessions. This framework is the standalone equivalent — same sources, same artifacts, same report format — for running RCA outside Devin or in CI.
