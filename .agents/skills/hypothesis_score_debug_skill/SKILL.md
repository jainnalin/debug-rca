---
name: hypothesis_score_debug_skill
description: Scores root-cause hypotheses against collected evidence — validates a draft RCA report or scores ad-hoc hypotheses
argument-hint: "[report-path | hypothesis text]"
allowed-tools:
  - read
  - grep
  - glob
  - exec
---

Score root-cause hypotheses against the evidence collected under `artifacts/` for an incident.

## Modes

**Report mode** (default if a path is given or a recent report exists in `artifacts/triage/`):
1. Read the report's hypotheses and the supporting artifacts (`artifacts/pagerduty/`, `slack/`, `splunk/`, `newrelic/`, `cloudwatch/`, `triage/*-changes.md`, `rca-pattern-analysis.md`).
2. Re-score each hypothesis independently — do not inherit the writer's scores.

**Ad-hoc mode** (hypothesis text given):
Score the stated hypothesis against whatever artifacts exist for the relevant service/incident.

## Scoring rubric

For each hypothesis, evaluate:

| Criterion | Weight | What to check |
|-----------|--------|---------------|
| Timing correlation | high | Does the change/deploy/error onset precede the incident? |
| Error signature match | high | Do logs/traces/metrics show the predicted failure mode? |
| Blast radius | medium | Do affected endpoints/users match the hypothesis? |
| Historical pattern | medium | Does `rca-pattern-analysis.md` show this failure mode before? |
| Contradicting evidence | high (penalty) | Any evidence that rules it out? |

Produce a score 0–100 per hypothesis with a one-line justification per criterion.

## Output

- Ranked hypothesis table: hypothesis, score, key supporting evidence, key contradicting evidence
- Verdict: which hypothesis the evidence supports, confidence level (high/medium/low), and what's missing to raise confidence
- If scoring a report file, append a `## Score audit` section to it, then regenerate the PDF with `python3 scripts/md_to_pdf.py <report-path>` so the shared PDF includes the audit; otherwise print the table
