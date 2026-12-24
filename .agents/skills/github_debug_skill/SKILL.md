---
name: github_debug_skill
description: Analyze recent GitHub merges, releases, and commit diffs for a service correlated with an incident window
argument-hint: "<service> [time window] [repo-url]"
allowed-tools:
  - run_subagent
  - read_subagent
  - read
  - grep
  - glob
  - exec
---

Investigate code changes for the given service.

1. Read `config/services.yaml` and find the service entry — use its `repo` and `dependencies`.
2. Spawn the `github_change_investigator` subagent (foreground) with: service name, repo URL, and time window (default: 48h before incident / last 48h).
3. Report suspect PRs/releases/commits ranked by likelihood. Artifacts land in `artifacts/triage/`.
