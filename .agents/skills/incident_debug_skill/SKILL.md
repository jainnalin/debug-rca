---
name: incident_debug_skill
description: debug_RCA triage — orchestrates multi-agent incident investigation across PagerDuty, Slack, Splunk, New Relic, CloudWatch, and GitHub changes, then writes a scored RCA report
argument-hint: "<pagerduty-id-or-url | slack-link> [service] [time window]"
allowed-tools:
  - run_subagent
  - read_subagent
  - read
  - grep
  - glob
  - exec
---

Run a debug_RCA triage for the given incident.

## Phase 0 — Resolve service

Read `config/services.yaml`. Match the incident to a registered service by PagerDuty service ID, Slack channel, or name. If no match, ask the user for the service name. Note the service's configured slack channels, splunk index, NR accounts, and repo.

## Phase 1 — Fetch incident (foreground where ordering matters)

Spawn **`pagerduty_investigator`** if the input is a PagerDuty ID/URL — its timeline anchors everything else. If the input is only a Slack link, spawn **`slack_search_investigator`** first to extract the incident window and service.

Derive the incident time window from the alert/timeline. If unknown, ask the user.

## Phase 2 — Fan out evidence collection (parallel background subagents)

Spawn in parallel:

1. **`slack_search_investigator`** — incident channels + upstream channels from config
2. **`splunk_investigator`** — errors/anomalies scoped to configured index/source
3. **`newrelic_investigator`** — golden signals, errors, deploy markers via configured accounts
4. **`cloudwatch_investigator`** — logs, metrics, alarms
5. **`github_change_investigator`** — merged PRs, releases, commit diffs in the window

Pass each subagent: service name, incident ID, time window, and relevant config keys. If a subagent reports missing access, record the gap and continue — degrade gracefully and continue.

## Phase 3 — Pattern match (optional)

If `artifacts/triage/rca-pattern-analysis.md` exists, include it in the writer's inputs. If `input/RCAdocs/` has docs but no pattern report, offer to run **`rca_pattern_analyst`** first (or the `/rca_patterns_debug_skill` skill).

## Phase 4 — Synthesize

Spawn **`rca_report_writer`** (foreground) with pointers to all artifacts. It produces `artifacts/triage/<service>-<incident>-report.md` with scored hypotheses and appends to `logs/debug-workflow.log`.

Optionally offer to run `/hypothesis_score_debug_skill <report-path>` afterwards for an independent audit of the hypothesis scores.

## Phase 5 — Report to user

Summarize: top hypothesis + confidence, report path, which sources succeeded/failed and what access would fix gaps.
