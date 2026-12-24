# Benchmarks

Synthetic production-incident suite for evaluating the debug_RCA pipeline. Each incident in `incidents.yaml` describes a realistic failure with an expected root cause, key evidence, and acceptable alternative phrasings.

## Dataset

`incidents.yaml` — 24 incidents across 6 services (`payments-api`, `ledger-service`, `auth-service`, `notification-service`, `search-api`, `checkout-web`) and 11 failure categories:

| Category | Count | Examples |
|----------|-------|----------|
| deploy-regression | 2 | bad deploy, removed idempotency check |
| config-change | 4 | currency typo, CDN misroute, index mapping, cert SAN |
| dependency | 3 | DB lock contention, Redis replication gap, ledger batch |
| upstream | 3 | carrier SMPP deprecation, SDK refresh storm, crawler UA drop |
| runtime | 3 | memory leak, integer overflow, clock skew |
| capacity | 2 | queue backlog, replica lag |
| data | 3 | batch timestamp bug, serializer format, skipped reconciliation |
| queue | 2 | consumer under-scaling, webhook retry storm |
| security | 1 | JWT key rotation race |
| cert-dns | 1 | cert missing SAN |
| feature-flag | 1 | non-idempotent retry in flagged flow |

Difficulty mix: 4 easy / 13 medium / 7 hard. Baseline average score: 84.

## Incident schema

```yaml
- id: BENCH-001
  service: payments-api
  title: ...
  category: deploy-regression
  difficulty: easy|medium|hard
  symptom: ...            # what was observed
  timeline: [...]         # UTC events
  expected:
    root_cause: ...       # ground truth
    key_evidence: [...]   # signals a correct RCA should cite
    acceptable: [...]     # equivalent phrasings/categories
  evaluation:
    mode: synthetic-baseline   # rubric estimate; NOT a live pipeline result
    predicted_root_cause: ...
    score: 0-100
    notes: ...
```

## Evaluation

Prerequisite: `pip install pyyaml` (or `pip install -r framework/requirements.txt`).

`evaluate.py` scores generated RCA reports against expectations:

```bash
# Score all reports in artifacts/triage/ (heuristic mode)
python3 benchmarks/evaluate.py

# Score a specific report or directory
python3 benchmarks/evaluate.py artifacts/triage/payments-api-INC-1-report.md

# LLM-judge mode (semantic match, needs ANTHROPIC_API_KEY)
python3 benchmarks/evaluate.py --llm
```

Results are written to `results/eval-<timestamp>.md`.

### Important caveat

The `evaluation` blocks in `incidents.yaml` are **synthetic baselines** — rubric-scored estimates of how detectable each incident is, produced without live telemetry. They are NOT results from running the pipeline. To get actual evaluation results, run the pipeline (`/incident_debug_skill` or `python -m debug_rca`) against real or replayed incidents, then run `evaluate.py`.

## Comparing implementations

The suite supports A/B evaluation of the two pipeline implementations:

| Implementation | How to produce a run |
|----------------|----------------------|
| `langgraph` | `python3 benchmarks/run_suite.py --run-id <id>` — headless, all 24 incidents |
| `devin-agents` | Run `/incident_debug_skill BENCH-00X` per incident in a Devin session; copy each `artifacts/triage/*-report.md` into `benchmarks/results/<run-id>/devin-agents/` and write a `run-manifest.json` (same schema as run_suite.py produces) |

Then compare:

```bash
python3 benchmarks/compare.py <run-id-langgraph> <run-id-devin> \
    --name-a "LangGraph" --name-b "Devin agents"
```

`compare.py` reports per-implementation: **accuracy** (heuristic root-cause match vs `incidents.yaml`), **avg latency**, **evidence coverage** (fraction of sources returning `ok`), and a per-incident score table. Cost comparison requires token/cost logging — tracked as a TODO.

### First baseline (2026-12-24, no credentials configured)

`results/comparison-20261224-165108.md` — LangGraph pipeline ran all 24 incidents: **avg accuracy 17.0, avg latency 1.4s, evidence coverage 0.0**. Every source reported unavailable/skipped (no API keys configured), so reports contain only source-status placeholders. This is the honest maturity baseline: the orchestration machinery works end-to-end, but RCA quality is bounded by evidence access. Re-run after configuring credentials in `framework/.env` for a meaningful accuracy number.

## Adding incidents

Append to `incidents.yaml` following the schema. Keep `expected.root_cause` specific and technical; list 2–4 `acceptable` phrasings so the evaluator doesn't penalize equivalent answers. Use `mode: pending` in `evaluation` for incidents awaiting a real run.
