# debug_RCA

Multi-agent incident triage and root-cause analysis framework for Devin. It correlates production alerts with code changes, deployments, logs, upstream activity, and past incidents — then produces a scored root-cause hypothesis report.

Given a PagerDuty incident ID/URL or a Slack alert link, `debug_RCA` fans out specialized subagents across every evidence source you have configured, collects artifacts under `artifacts/`, and synthesizes a structured RCA report with confidence-scored hypotheses.

---

## How it works

```
/incident_debug_skill <incident>
   │
   ├─ Phase 0  Resolve service from config/services.yaml
   ├─ Phase 1  Fetch incident anchor (PagerDuty timeline or Slack alert)
   ├─ Phase 2  Fan out evidence collection (parallel background subagents)
   │             ├─ slack_search_investigator   → artifacts/slack/
   │             ├─ splunk_investigator         → artifacts/splunk/
   │             ├─ newrelic_investigator       → artifacts/newrelic/
   │             ├─ cloudwatch_investigator     → artifacts/cloudwatch/
   │             └─ github_change_investigator  → artifacts/triage/*-changes.md
   ├─ Phase 3  Pattern match against artifacts/triage/rca-pattern-analysis.md
   └─ Phase 4  rca_report_writer → artifacts/triage/<service>-<incident>-report.md
```

Each subagent degrades gracefully: if a backend's credentials or MCP server aren't configured, it records the source as unavailable and triage continues with the rest.

---

## System architecture

```mermaid
flowchart TB
    subgraph ENTRY["Entry points"]
        SKILL["/incident_debug_skill<br/>(Devin session)"]
        CLI["python -m debug_rca<br/>(framework CLI)"]
        SINGLE["/*_debug_skill<br/>(single-source checks)"]
    end

    subgraph ORCH["Orchestration"]
        subgraph DEVIN["Devin layer (.agents/)"]
            ORCH_SKILL["incident_debug_skill<br/>prompt-driven coordinator"]
            SUBS["8 subagent profiles:<br/>pagerduty · slack · splunk · newrelic<br/>cloudwatch · github · patterns · writer"]
        end
        subgraph LG["LangGraph layer (framework/)"]
            GRAPH["StateGraph + RCAState<br/>Send fan-out · checkpoints"]
            NODES["nodes.py:<br/>intake → resolve → pagerduty →<br/>5 investigators ∥ → patterns →<br/>write_report → score_report"]
        end
    end

    subgraph TOOLS["Evidence sources (tools.py / MCP / CLI)"]
        PD["PagerDuty API"]
        SL["Slack API"]
        SP["Splunk REST"]
        NR["New Relic NerdGraph"]
        CW["AWS CloudWatch"]
        GH["GitHub (gh CLI)"]
    end

    subgraph DATA["Shared state & artifacts"]
        CFG["config/services.yaml<br/>service registry"]
        ART["artifacts/<br/>pagerduty · slack · splunk ·<br/>newrelic · cloudwatch · triage"]
        RCADOCS["input/RCAdocs/<br/>historical RCAs"]
        LOG["logs/debug-workflow.log"]
    end

    subgraph LLM["LLM"]
        CLAUDE["Claude API<br/>(report + score synthesis)"]
        DEVIN_LLM["Devin agent model<br/>(subagent reasoning)"]
    end

    OUT["RCA report<br/>report.md + report.pdf"]

    SKILL --> ORCH_SKILL --> SUBS
    SINGLE --> SUBS
    CLI --> GRAPH --> NODES

    SUBS --> TOOLS
    NODES --> TOOLS
    TOOLS -.->|"MCP or REST/CLI fallback"| ART

    CFG -.-> ORCH_SKILL & GRAPH
    RCADOCS -.-> SUBS & NODES
    ART -.-> SUBS & NODES
    SUBS --> DEVIN_LLM
    NODES --> CLAUDE
    SUBS & NODES --> OUT
    OUT -.-> LOG
```

**Reading it**: two parallel implementations share the same service registry (`config/services.yaml`), artifact tree (`artifacts/`), and historical RCA corpus (`input/RCAdocs/`). The Devin layer is prompt-orchestrated (skills coordinate markdown-defined subagents); the LangGraph layer is code-orchestrated (explicit graph topology, deterministic nodes, Claude invoked only for synthesis and scoring). Both degrade gracefully per source and converge on the same `report.md` + `report.pdf` output.

---

## Repository layout

```
debug_RCA/
├── README.md                        # this file
├── AGENTS.md                        # agent-facing project notes
├── .gitignore
├── config/
│   ├── services.yaml                # EDIT THIS — service registry
│   ├── services.template.yaml       # blank template + field lookup guide
│   └── newrelic-queries.yaml        # NRQL triage query templates
├── .agents/
│   ├── agents/                      # subagent profiles (<source>_investigator / *_analyst / *_writer)
│   └── skills/                      # slash-invocable skills (<source>_debug_skill)
├── input/
│   └── RCAdocs/                     # drop historical RCA documents here
├── artifacts/                       # all investigation output (gitignored)
│   ├── pagerduty/                   # incident details, timelines, notes
│   ├── slack/                       # channel search findings
│   ├── splunk/                      # log queries and anomalies
│   ├── newrelic/                    # NRQL results, golden signals
│   ├── cloudwatch/                  # logs insights, metrics, alarms
│   └── triage/                      # changes analysis, pattern report, final RCA
├── repos/                           # cloned service repos (gitignored)
├── scripts/
│   └── md_to_pdf.py                 # markdown → PDF via styled HTML + headless Chrome
├── framework/                       # standalone LangGraph + Claude pipeline (see framework/README.md)
├── benchmarks/                      # synthetic incident suite + evaluator (see benchmarks/README.md)
└── logs/
    └── debug-workflow.log           # append-only workflow log
```

---

## Agents

Subagent profiles live in `.agents/agents/`. They can also be invoked individually by name (e.g. "use the `splunk_investigator` subagent to check errors for payments-api").

| Agent | Purpose | Primary output |
|-------|---------|----------------|
| `pagerduty_investigator` | Fetch incident details, alerts, timeline, responder notes via PagerDuty API | `artifacts/pagerduty/<incident-id>.md` |
| `slack_search_investigator` | Search configured Slack channels (app + upstream) for alerts, discussion, mitigations | `artifacts/slack/<service>-<date>.md` |
| `splunk_investigator` | Errors and anomalies scoped to the service's configured index/source | `artifacts/splunk/<service>-<date>.md` |
| `newrelic_investigator` | Golden signals, error classes, deploy markers via NerdGraph/NRQL | `artifacts/newrelic/<service>-<date>.md` |
| `cloudwatch_investigator` | CloudWatch Logs Insights, metrics, alarm history | `artifacts/cloudwatch/<service>-<date>.md` |
| `github_change_investigator` | Recent merged PRs, releases, commit diffs correlated with the incident window; clones repos into `repos/` | `artifacts/triage/<service>-changes.md` |
| `rca_pattern_analyst` | Reads `input/RCAdocs/`, extracts recurring failure patterns into a pattern catalog | `artifacts/triage/rca-pattern-analysis.md` |
| `rca_report_writer` | Synthesizes all artifacts into a scored hypothesis report; appends to `logs/debug-workflow.log` | `artifacts/triage/<service>-<incident>-report.md` |

---

## Skills

Two tiers: per-source debug skills for targeted investigation, and orchestration skills for full triage and maintenance.

### Per-source investigation

| Command | Investigates via |
|---------|------------------|
| `/pagerduty_debug_skill <incident-id-or-url>` | `pagerduty_investigator` |
| `/slack_debug_skill <service> [window]` | `slack_search_investigator` |
| `/splunk_debug_skill <service> [window]` | `splunk_investigator` |
| `/newrelic_debug_skill <service> [window]` | `newrelic_investigator` |
| `/cloudwatch_debug_skill <service> [window]` | `cloudwatch_investigator` |
| `/github_debug_skill <service> [window]` | `github_change_investigator` |

### Orchestration & maintenance

| Command | Purpose |
|---------|---------|
| `/incident_debug_skill <pagerduty-id-or-url \| slack-link> [service] [window]` | Full triage pipeline — the main entrypoint |
| `/service_register_debug_skill [github-repo-url]` | Onboard a service: clones the repo, reads Bogiefile/pom.xml/env vars, auto-fills `config/services.yaml` |
| `/rca_patterns_debug_skill` | Rebuild `artifacts/triage/rca-pattern-analysis.md` from `input/RCAdocs/` |
| `/hypothesis_score_debug_skill [report-path \| hypothesis]` | Score/audit root-cause hypotheses against collected evidence (weighted rubric: timing, error signature, blast radius, historical patterns, contradictions) |

### Examples

```
/incident_debug_skill Q3UYLJ70P755Z3
/incident_debug_skill https://mi-pagerduty.pagerduty.com/incidents/Q3UYLJ70P755Z3
/incident_debug_skill https://workspace.slack.com/archives/C123/p1780815772691679
/incident_debug_skill payments-api "2026-12-20 14:00–15:30 UTC"

/splunk_debug_skill payments-api "2026-12-20 14:00–15:30 UTC"   # targeted single-source check
```

---

## Configuration

### `config/services.yaml`

The service registry — the only file you must edit. One entry per monitored service:

```yaml
services:
  - name: payments-api
    asv: PAYMENTS
    repo: https://github.com/acme/payments-api
    dependencies:
      - name: ledger-service
        repo: https://github.com/acme/ledger-service
    slack:
      name: payments-oncall
      id: C0123456789
      workspace: example-workspace
      upstream_channels: []
    pagerduty:
      service_id: PXXXXXX
    splunk:
      index: payments
      source: payments-api
      service_field: PAYMENTS-API
    newrelic:
      account_id_prod: "1234567"
      account_id_qa: "7654321"
      regions: [us-east-1]
      asv: PAYMENTS
      metric_prefix: payments
      routes: [/api/payments]
      incident_policy_patterns: [payments]
    cloudwatch:
      region: us-east-1
      log_group_prefix: /ecs/payments-api
      alarms: [payments-api-5xx]
```

`config/services.template.yaml` documents every field and where to find it. Fields fall into two groups:

- **Auto-filled** by `/service_register_debug_skill` from the repo (Bogiefile `asv:`, `cloud_waze_app_id:`, OTEL attributes, alarm blocks, `*_URL` dependency vars)
- **Manual** — Slack channel IDs, PagerDuty service IDs, NR account IDs, Splunk `SERVICE` field values

### `config/newrelic-queries.yaml`

NRQL templates for golden signals, error rates, top error classes, deployments, and NR incidents. Variables: `{{APP}}`, `{{ACCOUNT_ID}}`, `{{START}}`, `{{END}}`, `{{ASV}}`.

---

## Setup

### 1. Install / open the project

```bash
cd debug_RCA
```

### 2. Register services

For each service:

```
/service_register_debug_skill https://github.com/acme/payments-api
```

Then fill the remaining manual fields in `config/services.yaml` (the skill prints what's still missing).

### 3. Historical RCAs (optional but recommended)

Drop past incident RCA documents into `input/RCAdocs/`, then:

```
/rca_patterns_debug_skill
```

This builds `artifacts/triage/rca-pattern-analysis.md`. During triage, `rca_report_writer` matches current evidence against known recurring failure patterns. Re-run whenever new RCAs are added.

### 4. Configure access

Each agent uses the best available access path. Configure whichever applies:

| Backend | Option A — MCP server | Option B — CLI / API |
|---------|----------------------|----------------------|
| GitHub | GitHub MCP server | `gh auth login` |
| PagerDuty | PagerDuty MCP server | `PAGERDUTY_API_KEY` env var |
| Slack | Slack MCP server | `SLACK_BOT_TOKEN` (scopes: `channels:history`, `search:read`) |
| Splunk | Splunk MCP server | `SPLUNK_URL` + `SPLUNK_TOKEN` |
| New Relic | New Relic MCP server | `NEW_RELIC_API_KEY` (+ account IDs in config) |
| AWS CloudWatch | AWS MCP server | AWS CLI configured (`aws configure` / SSO) |

#### Connection fallback order

Every investigator tries access methods in this order and uses the first that works:

1. **MCP tools** — if a matching MCP server is configured (`.devin/mcp_config.json`), its tools are used
2. **Direct API / CLI** — `curl` against the vendor REST API or the official CLI (`gh`, `aws`), authenticated via env vars or local CLI config
3. **Graceful degradation** — if neither works, the agent reports exactly which credentials/config are missing; the source is marked unavailable and triage continues with the remaining sources

You don't need to configure every backend — each additional one simply increases coverage. Agents never print secrets.

To add an MCP server:

```bash
devin mcp add <name> <URL>          # remote HTTP server
devin mcp add <name> -- <command>   # stdio server
```

Project-shared servers go in `.devin/mcp_config.json`; personal credentials belong in `.devin/mcp_config.local.json` (gitignored).

---

## The RCA report

`rca_report_writer` produces two files in `artifacts/triage/`:

- `<service>-<incident>-report.md` — canonical markdown report
- `<service>-<incident>-report.pdf` — formatted PDF for sharing/explaining the analysis (generated via `scripts/md_to_pdf.py`, requires Google Chrome installed)

Report contents:

1. **Summary** — what happened and the most likely root cause
2. **Impact** — affected service, users/systems, duration, severity
3. **Timeline** — alert → detection → mitigation → resolution, with sources
4. **Root cause** — technical explanation with inline citations
5. **Alternative hypotheses** — scored table (supporting vs. contradicting evidence)
6. **Contributing factors**
7. **Evidence appendix** — condensed findings per source
8. **Recommendations** — fixes, alerting gaps, runbook updates
9. **Open questions**

Facts and hypotheses are kept separate; conflicting evidence across sources is surfaced rather than silently resolved.

To independently audit the scoring, run `/hypothesis_score_debug_skill <report-path>` — it re-scores each hypothesis against the raw artifacts with a weighted rubric, appends a `## Score audit` section to the report, and regenerates the PDF.

---

## Standalone framework

`framework/` contains a runnable Python implementation of the same pipeline using **LangGraph** (orchestration) and **Claude** (report synthesis) — for running RCA outside Devin sessions. See `framework/README.md` for setup (`pip install -r framework/requirements.txt`, `framework/.env`).

## Logging

All agents append structured lines to `logs/debug-workflow.log`:

```
[2026-12-24T15:42:11Z] rca_report_writer | service: payments-api | incident: Q3UYLJ70P755Z3 | top-hypothesis: bad deploy of v2.14 | confidence: high
```

---

## Security notes

- Never commit credentials — use env vars or `.devin/mcp_config.local.json`
- Agents are instructed never to print tokens/keys
- `repos/`, `artifacts/`, `logs/*.log`, and `input/RCAdocs/` contents are gitignored
- Agents are read-only against external systems; `rca_report_writer` only writes under `artifacts/` and `logs/`

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| "service not registered" | Run `/service_register_debug_skill <repo-url>` or add an entry to `config/services.yaml` |
| Source reported unavailable | Configure the matching credential/MCP server (see access table), then re-run the debug skill |
| No pattern matching | Add RCAs to `input/RCAdocs/` and run `/rca_patterns_debug_skill` |
| `gh` errors | Run `gh auth login` |
| AWS errors | Check `aws sts get-caller-identity` and region/profile config |
