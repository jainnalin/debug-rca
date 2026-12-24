---
name: pagerduty_debug_skill
description: Fetch PagerDuty incident details — alerts, timeline, notes, service — for RCA triage
argument-hint: "<incident-id-or-url>"
allowed-tools:
  - run_subagent
  - read_subagent
  - read
  - grep
  - glob
  - exec
---

Fetch PagerDuty incident details.

1. If an incident ID or URL is provided, spawn the `pagerduty_investigator` subagent (foreground) with it.
2. Otherwise, read `config/services.yaml`, pick the service, and ask the user for the incident ID/URL (or list recent incidents via the API if accessible).
3. Report the incident summary, timeline, alerts, and notes. Details land in `artifacts/pagerduty/`.
