---
name: rca_patterns_debug_skill
description: Builds/updates the historical RCA pattern report from input/RCAdocs so triage can match recurring failure modes
allowed-tools:
  - run_subagent
  - read
  - grep
  - glob
---

Run the `rca_pattern_analyst` subagent to (re)build `artifacts/triage/rca-pattern-analysis.md`.

- If `input/RCAdocs/` is empty or missing, tell the user to add past RCA documents there first.
- Otherwise spawn `rca_pattern_analyst` in the foreground and report: number of RCAs analyzed, patterns found, top recurring failure modes, and the report path.
- Re-run this whenever new RCA docs are added to `input/RCAdocs/`.
