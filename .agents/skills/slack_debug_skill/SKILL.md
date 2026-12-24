---
name: slack_debug_skill
description: Investigate a service's Slack channels for incident discussion, alerts, and the human timeline
argument-hint: "<service> [time window] [extra channels]"
allowed-tools:
  - run_subagent
  - read_subagent
  - read
  - grep
  - glob
  - exec
---

Investigate Slack for the given service.

1. Read `config/services.yaml` and find the service entry — use its `slack.name`/`id`/`workspace` and `upstream_channels`.
2. Spawn the `slack_search_investigator` subagent (foreground) with: service name, time window (default: last 24h), channel names/IDs, and incident context if provided.
3. Report the key findings, timeline, and people involved. Artifacts land in `artifacts/slack/`.
