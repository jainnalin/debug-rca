---
name: newrelic_debug_skill
description: Query New Relic for golden signals, errors, and deploy markers for a service during an incident window
argument-hint: "<service> [time window]"
allowed-tools:
  - run_subagent
  - read_subagent
  - read
  - grep
  - glob
  - exec
---

Investigate New Relic for the given service.

1. Read `config/services.yaml` and find the service entry — use its `newrelic.*` fields (account IDs, regions, ASV, routes, policy patterns). Query templates are in `config/newrelic-queries.yaml`.
2. Spawn the `newrelic_investigator` subagent (foreground) with: service name, entity/app name, and time window (default: last 24h).
3. Report error classes, latency/throughput anomalies, deploy correlation, and the NRQL used. Artifacts land in `artifacts/newrelic/`.
