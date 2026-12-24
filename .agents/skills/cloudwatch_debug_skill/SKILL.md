---
name: cloudwatch_debug_skill
description: Query AWS CloudWatch Logs Insights, metrics, and alarms for a service during an incident window
argument-hint: "<service> [time window]"
allowed-tools:
  - run_subagent
  - read_subagent
  - read
  - grep
  - glob
  - exec
---

Investigate AWS CloudWatch for the given service.

1. Read `config/services.yaml` and find the service entry — use its `cloudwatch.region`, `log_group_prefix`, and `alarms`.
2. Spawn the `cloudwatch_investigator` subagent (foreground) with: service name, region, and time window (default: last 24h).
3. Report log patterns, metric anomalies, and alarm transitions. Artifacts land in `artifacts/cloudwatch/`.
