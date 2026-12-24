---
name: splunk_debug_skill
description: Query Splunk for errors and anomalies for a service during an incident window
argument-hint: "<service> [time window] [spl query hint]"
allowed-tools:
  - run_subagent
  - read_subagent
  - read
  - grep
  - glob
  - exec
---

Investigate Splunk for the given service.

1. Read `config/services.yaml` and find the service entry — use its `splunk.index`, `splunk.source`, and `splunk.service_field` to scope queries.
2. Spawn the `splunk_investigator` subagent (foreground) with: service name, time window (default: last 24h), and any query hints.
3. Report error signatures, timeline, and the SPL used. Artifacts land in `artifacts/splunk/`.
