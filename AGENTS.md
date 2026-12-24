# debug_RCA — Multi-Agent Incident Triage & Root Cause Analysis

Multi-agent incident triage and RCA: a service registry config, per-source evidence collection via subagents, historical RCA pattern matching, and a scored hypothesis report.

## Naming convention

- **Agents** (`.agents/agents/`): `<source>_investigator`, `<source>_analyst`, `*_writer` — snake_case
- **Skills** (`.agents/skills/`): `<source>_debug_skill` for per-source investigation; named skills for orchestration/maintenance
- **Config** (`config/`): `services.yaml`, `services.template.yaml`, `newrelic-queries.yaml`

## Layout

```
debug_RCA/
├── config/
│   ├── services.yaml               # EDIT THIS — service registry
│   ├── services.template.yaml      # blank template with field-by-field lookup guide
│   └── newrelic-queries.yaml       # NRQL triage query templates
├── .agents/
│   ├── agents/                     # subagent profiles
│   └── skills/                     # slash-invocable skills
├── input/RCAdocs/                  # drop historical RCA documents here
├── artifacts/                      # all investigation output (gitignored)
│   ├── pagerduty/  slack/  splunk/  newrelic/  cloudwatch/  triage/
├── repos/                          # cloned service repos (gitignored)
├── framework/                      # standalone LangGraph + Claude pipeline (see framework/README.md)
└── logs/debug-workflow.log         # workflow log
```

## Agents (`.agents/agents/`)

| Agent | Purpose |
|-------|---------|
| `pagerduty_investigator` | Fetch incident details, alerts, timeline, notes |
| `slack_search_investigator` | Search configured channels for discussion/alerts |
| `splunk_investigator` | Errors/anomalies scoped to configured index/source |
| `newrelic_investigator` | Golden signals, errors, deploy markers via NerdGraph |
| `cloudwatch_investigator` | Logs Insights, metrics, alarms |
| `github_change_investigator` | Merged PRs, releases, commit diffs vs. incident window |
| `rca_pattern_analyst` | Extract recurring failure patterns from `input/RCAdocs/` |
| `rca_report_writer` | Scored hypothesis report → `artifacts/triage/` |

## Skills (`.agents/skills/`)

Per-source:

| Skill | Agent it runs |
|-------|---------------|
| `/pagerduty_debug_skill` | `pagerduty_investigator` |
| `/slack_debug_skill` | `slack_search_investigator` |
| `/splunk_debug_skill` | `splunk_investigator` |
| `/newrelic_debug_skill` | `newrelic_investigator` |
| `/cloudwatch_debug_skill` | `cloudwatch_investigator` |
| `/github_debug_skill` | `github_change_investigator` |

Orchestration & maintenance:

| Skill | Purpose |
|-------|---------|
| `/incident_debug_skill <incident>` | Main triage entrypoint — resolves service, fans out agents, writes report |
| `/service_register_debug_skill [repo-url]` | Onboard a service: clone repo, auto-fill `services.yaml` |
| `/rca_patterns_debug_skill` | Rebuild `rca-pattern-analysis.md` from `input/RCAdocs/` |
| `/hypothesis_score_debug_skill [report \| hypothesis]` | Audit/score hypotheses against collected evidence |

## Usage

```
/incident_debug_skill Q3UYLJ70P755Z3                     # PagerDuty incident ID or URL
/incident_debug_skill https://.../archives/C123/p178...  # Slack alert link
/incident_debug_skill payments-api "2026-12-20 14:00–15:30 UTC"
/splunk_debug_skill payments-api "2026-12-20 14:00–15:30 UTC"   # single source
```

Setup order: `/service_register_debug_skill` per service → fill manual fields in `config/services.yaml` → add past RCAs to `input/RCAdocs/` → `/rca_patterns_debug_skill`.

## Git workflow

Never push directly to `main`. Always create a feature branch, open a PR, and let the user merge via GitHub.

## Access requirements

- **GitHub**: `gh auth login`
- **PagerDuty**: `PAGERDUTY_API_KEY` or MCP server
- **Slack**: `SLACK_BOT_TOKEN` (channels:history, search:read) or MCP server
- **Splunk**: `SPLUNK_URL` + token, or MCP server
- **New Relic**: `NEW_RELIC_API_KEY` + account IDs, or MCP server
- **AWS**: configured CLI credentials with CloudWatch read access

Missing access degrades gracefully — the source is recorded as unavailable and triage continues.
