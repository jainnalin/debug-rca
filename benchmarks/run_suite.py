#!/usr/bin/env python3
"""Run the LangGraph pipeline over every incident in benchmarks/incidents.yaml.

For each incident, invokes debug_rca.graph with the incident's service and a
synthetic time window, then copies the produced report into
benchmarks/results/<run-id>/langgraph/ and records per-incident latency and
source status in run-manifest.json.

Usage:
    python benchmarks/run_suite.py [--run-id NAME] [--only BENCH-001,BENCH-002]

Requires framework deps: pip install -r framework/requirements.txt
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "framework"))

from debug_rca import config as cfg  # noqa: E402
from debug_rca.graph import build_graph  # noqa: E402

INCIDENTS = Path(__file__).parent / "incidents.yaml"
RESULTS = Path(__file__).parent / "results"

# Synthetic incidents have no real telemetry; use a fixed recent window.
WINDOW_START = "2026-12-20T00:00:00+00:00"
WINDOW_END = "2026-12-24T00:00:00+00:00"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default=dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
    ap.add_argument("--only", help="comma-separated incident ids")
    args = ap.parse_args()

    data = yaml.safe_load(INCIDENTS.read_text())
    incidents = data["incidents"]
    if args.only:
        wanted = set(args.only.split(","))
        incidents = [i for i in incidents if i["id"] in wanted]

    run_dir = RESULTS / args.run_id / "langgraph"
    run_dir.mkdir(parents=True, exist_ok=True)

    graph = build_graph()
    manifest = []
    for inc in incidents:
        init = {
            "incident_input": f"{inc['id']}: {inc['title']}",
            "incident_id": inc["id"],
            "service_name": inc["service"],
            "window_start": WINDOW_START,
            "window_end": WINDOW_END,
            "findings": [],
        }
        t0 = time.time()
        try:
            state = graph.invoke(init)
            err = state.get("error")
        except Exception as e:
            state, err = {}, str(e)
        elapsed = round(time.time() - t0, 2)

        # collect produced report(s) for this incident (match on incident id —
        # service prefix may differ if the service isn't in services.yaml)
        produced = []
        for f in (cfg.ARTIFACTS_DIR / "triage").glob(f"*-{inc['id']}-report.*"):
            dest = run_dir / f.name
            shutil.copy2(f, dest)
            produced.append(dest.name)

        manifest.append({
            "id": inc["id"], "service": inc["service"],
            "category": inc["category"], "difficulty": inc["difficulty"],
            "latency_s": elapsed, "error": err,
            "sources": {f["name"]: f["status"] for f in state.get("findings", [])},
            "reports": produced,
        })
        print(f"{inc['id']}  {inc['service']:<22} {elapsed:>6}s  "
              f"reports={len(produced)}  err={err or '-'}")

    (RESULTS / args.run_id / "run-manifest.json").write_text(
        json.dumps({"run_id": args.run_id, "implementation": "langgraph",
                    "window": [WINDOW_START, WINDOW_END], "incidents": manifest},
                   indent=2))
    print(f"\nManifest: {RESULTS / args.run_id / 'run-manifest.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
