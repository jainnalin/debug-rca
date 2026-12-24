#!/usr/bin/env python3
"""Evaluate debug_RCA reports against benchmarks/incidents.yaml expectations.

Usage:
    python benchmarks/evaluate.py <report.md|report.pdf-source-dir> [--llm]

For each benchmark incident whose service appears in the report filename
(or all incidents with --all), scores the predicted root cause against the
expected root cause:

- heuristic mode (default): token-overlap + category match
- --llm: uses Claude to judge semantic equivalence (needs ANTHROPIC_API_KEY)

Writes benchmarks/results/<timestamp>.md and prints a summary.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
INCIDENTS = Path(__file__).parent / "incidents.yaml"
RESULTS = Path(__file__).parent / "results"

STOP = {"the", "a", "an", "of", "in", "on", "to", "and", "or", "for", "with",
        "is", "was", "were", "are", "be", "by", "at", "from", "that", "this",
        "it", "its", "as", "after", "before", "caused", "cause"}


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_.\-/]{3,}", text.lower()) if t not in STOP}


def heuristic_score(expected: str, predicted: str, acceptable: list[str]) -> tuple[int, str]:
    exp_tok, pred_tok = tokens(expected), tokens(predicted)
    overlap = len(exp_tok & pred_tok) / max(len(exp_tok), 1)
    acc_hits = sum(1 for a in acceptable if tokens(a) & pred_tok)
    score = min(100, int(55 * overlap + 30 * min(acc_hits / max(len(acceptable), 1), 1) + 15))
    verdict = "match" if score >= 70 else "partial" if score >= 40 else "miss"
    return score, verdict


def llm_score(expected: str, predicted: str, acceptable: list[str]) -> tuple[int, str]:
    import os
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return heuristic_score(expected, predicted, acceptable)
    import anthropic
    prompt = (
        "Score how well the PREDICTED root cause matches the EXPECTED root cause "
        "for a production incident RCA (0-100). Accept equivalent phrasing and "
        "correct technical family. Reply with ONLY: <score> <one-line reason>.\n\n"
        f"EXPECTED: {expected}\nACCEPTABLE: {'; '.join(acceptable)}\nPREDICTED: {predicted}"
    )
    resp = anthropic.Anthropic().messages.create(
        model="claude-sonnet-4-5", max_tokens=100,
        messages=[{"role": "user", "content": prompt}])
    text = resp.content[0].text.strip()
    m = re.match(r"(\d+)", text)
    score = min(100, int(m.group(1))) if m else 0
    return score, text


def extract_prediction(report_text: str) -> str:
    """Pull the top hypothesis/root cause out of an RCA report."""
    for pat in [r"## Root cause\s*\n+(.+?)(?:\n##|\Z)",
                r"top-hypothesis:\s*(.+)",
                r"\*\*Root cause\*\*:?\s*(.+)"]:
        m = re.search(pat, report_text, re.S | re.I)
        if m:
            return m.group(1).strip()[:600]
    return report_text[:600]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("report", nargs="?", help="RCA report .md file (or directory of them)")
    ap.add_argument("--all", action="store_true", help="evaluate every incident in the dataset")
    ap.add_argument("--llm", action="store_true", help="use Claude as judge")
    args = ap.parse_args()

    data = yaml.safe_load(INCIDENTS.read_text())
    incidents = data["incidents"]

    reports: dict[str, str] = {}
    if args.report:
        p = Path(args.report)
        files = sorted(p.glob("*-report.md")) if p.is_dir() else [p]
        for f in files:
            reports[f.stem] = f.read_text()
    elif not args.all:
        # default: all reports in artifacts/triage/
        for f in sorted((ROOT / "artifacts" / "triage").glob("*-report.md")):
            reports[f.stem] = f.read_text()

    scorer = llm_score if args.llm else heuristic_score
    rows = []
    for inc in incidents:
        svc = inc["service"]
        match = next((r for name, r in reports.items() if svc in name), None)
        if match is None:
            rows.append((inc["id"], svc, "no-report", "-", "-"))
            continue
        pred = extract_prediction(match)
        exp = inc["expected"]
        score, verdict = scorer(exp["root_cause"], pred, exp.get("acceptable", []))
        rows.append((inc["id"], svc, verdict, score, pred[:120].replace("\n", " ")))

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = RESULTS / f"eval-{stamp}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    mode = "LLM judge" if args.llm else "heuristic"
    lines = [f"# Benchmark evaluation — {stamp}", f"Mode: {mode}", "",
             "| Incident | Service | Verdict | Score | Predicted (truncated) |",
             "|----------|---------|---------|-------|------------------------|"]
    for r in rows:
        lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |")
    scores = [r[3] for r in rows if isinstance(r[3], int)]
    if scores:
        lines += ["", f"Average score: {sum(scores)/len(scores):.1f} "
                      f"({len(scores)}/{len(rows)} incidents evaluated)"]
    out.write_text("\n".join(lines) + "\n")

    for r in rows:
        print(f"{r[0]}  {r[1]:<20} {r[2]:<10} {r[3]}")
    print(f"\nResults: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
