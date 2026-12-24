"""CLI entrypoint: python -m debug_rca "<incident>" [--service NAME] [--start ISO] [--end ISO]"""
from __future__ import annotations

import argparse
import json
import sys

from .graph import run


def main() -> int:
    p = argparse.ArgumentParser(prog="debug_rca",
                                description="Multi-agent RCA pipeline (LangGraph + Claude)")
    p.add_argument("incident", help="PagerDuty incident ID/URL, Slack link, or service name")
    p.add_argument("--service", help="explicit service name from config/services.yaml")
    p.add_argument("--start", help="window start (ISO 8601)")
    p.add_argument("--end", help="window end (ISO 8601)")
    p.add_argument("--thread-id", help="checkpoint thread id — reuses/resumes saved state")
    args = p.parse_args()

    state = run(args.incident, service=args.service,
                window_start=args.start, window_end=args.end,
                thread_id=args.thread_id)

    print("== Findings ==")
    for f in state.get("findings", []):
        print(f"[{f['status']:>11}] {f['name']}: {f['summary'][:160]}")
    if state.get("error"):
        print(f"ERROR: {state['error']}", file=sys.stderr)
        return 1
    print(f"\nReport: {state.get('report_md')}")
    if state.get("report_pdf"):
        print(f"PDF:    {state.get('report_pdf')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
