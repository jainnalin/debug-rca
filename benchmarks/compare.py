#!/usr/bin/env python3
"""Compare two benchmark runs (e.g. langgraph vs devin-agents).

Each run directory produced by run_suite.py contains:
  <run-id>/<implementation>/  — report .md/.pdf files
  <run-id>/run-manifest.json — per-incident latency, source status, reports

Usage:
    python benchmarks/compare.py <run-id-A> <run-id-B> [--name-a LABEL] [--name-b LABEL]

Produces benchmarks/results/comparison-<timestamp>.md with per-implementation
accuracy (heuristic scoring vs incidents.yaml expectations), evidence
coverage, and latency metrics.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
from evaluate import heuristic_score, extract_prediction  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
INCIDENTS = Path(__file__).parent / "incidents.yaml"
RESULTS = Path(__file__).parent / "results"


def load_run(run_id: str) -> dict:
    d = RESULTS / run_id
    manifest = json.loads((d / "run-manifest.json").read_text())
    reports = {}
    for impl_dir in d.iterdir():
        if impl_dir.is_dir():
            for f in impl_dir.glob("*-report.md"):
                reports[f.stem] = f.read_text()
    return {"manifest": manifest, "reports": reports}


def score_run(run: dict, incidents: dict) -> dict:
    """Per-incident accuracy + aggregate metrics for one implementation."""
    per_incident = []
    for inc in incidents.values():
        iid = inc["id"]
        report_text = next((t for name, t in run["reports"].items() if iid in name), None)
        if report_text is None:
            per_incident.append({"id": iid, "score": None, "verdict": "no-report"})
            continue
        pred = extract_prediction(report_text)
        score, verdict = heuristic_score(inc["expected"]["root_cause"], pred,
                                          inc["expected"].get("acceptable", []))
        per_incident.append({"id": iid, "score": score, "verdict": verdict})

    entries = run["manifest"].get("incidents", [])
    latencies = [e["latency_s"] for e in entries if e.get("latency_s")]
    coverage = []
    for e in entries:
        ok = sum(1 for s in e.get("sources", {}).values() if s == "ok")
        total = len(e.get("sources", {}))
        coverage.append(ok / total if total else 0)
    scores = [p["score"] for p in per_incident if p["score"] is not None]
    return {
        "per_incident": per_incident,
        "avg_score": round(sum(scores) / len(scores), 1) if scores else None,
        "evaluated": len(scores),
        "avg_latency_s": round(sum(latencies) / len(latencies), 2) if latencies else None,
        "avg_evidence_coverage": round(sum(coverage) / len(coverage), 2) if coverage else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_a")
    ap.add_argument("run_b", nargs="?", help="optional second run to compare against")
    ap.add_argument("--name-a", default=None)
    ap.add_argument("--name-b", default=None)
    args = ap.parse_args()

    data = yaml.safe_load(INCIDENTS.read_text())
    incidents = {i["id"]: i for i in data["incidents"]}

    runs = [(args.name_a or args.run_a, load_run(args.run_a))]
    if args.run_b:
        runs.append((args.name_b or args.run_b, load_run(args.run_b)))

    results = {name: score_run(run, incidents) for name, run in runs}

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = RESULTS / f"comparison-{stamp}.md"
    lines = [f"# Benchmark comparison — {stamp}", ""]
    lines.append("| Implementation | Incidents evaluated | Avg accuracy | Avg latency (s) | Evidence coverage |")
    lines.append("|----------------|---------------------|--------------|-----------------|-------------------|")
    for name, r in results.items():
        lines.append(f"| {name} | {r['evaluated']}/24 | {r['avg_score']} | "
                     f"{r['avg_latency_s']} | {r['avg_evidence_coverage']} |")

    lines += ["", "## Per-incident accuracy", "",
              "| Incident | " + " | ".join(n for n, _ in runs) + " |",
              "|----------|" + "---|" * len(runs)]
    ids = list(incidents)
    for iid in ids:
        cells = []
        for _, r in results.items():
            p = next((x for x in r["per_incident"] if x["id"] == iid), None)
            cells.append(str(p["score"]) if p and p["score"] is not None else p["verdict"] if p else "-")
        lines.append(f"| {iid} | " + " | ".join(cells) + " |")

    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:8]))
    print(f"\nFull report: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
