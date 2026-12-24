---
name: service_register_debug_skill
description: Onboards a service into config/services.yaml — clones its repo, extracts config (Bogiefile/pom.xml/env vars), and auto-fills observability identifiers
argument-hint: "[github-repo-url]"
allowed-tools:
  - run_subagent
  - read
  - grep
  - glob
  - exec
  - edit
---

Register service(s) in `config/services.yaml`.

## Steps

1. Read `config/services.yaml` and `config/services.template.yaml`.
2. For each service with a `repo:` URL (or the repo URL given as argument):
   - Clone into `repos/<name>` (or `git fetch` if present)
   - Read build/config files — `Bogiefile`, `pom.xml`, `Dockerfile`, Helm charts, `.env*`, `OTEL_RESOURCE_ATTRIBUTES` — to auto-fill:
     - `asv`, `splunk.index`/`splunk.source`, `newrelic.regions`/`metric_prefix`, `cloudwatch.alarms`, `dependencies` (from `*_URL` env vars)
   - Use lowercase ASV as defaults where the source doesn't specify
3. Leave blank the fields that require manual lookup (documented in the template): `slack.name`/`id`/`workspace`, `pagerduty.service_id`, `newrelic.account_id_*`, `newrelic.routes`, `splunk.service_field`.
4. Update `config/services.yaml` in place; print a per-service summary of filled vs. still-missing fields.

Do not overwrite manually-entered values. Report what was auto-detected and what the user must fill in.
