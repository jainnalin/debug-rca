"""LangGraph workflow — fan-out evidence collection, then synthesis."""
from __future__ import annotations

import sys

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from . import config as cfg
from .nodes import (analyze_patterns, fetch_pagerduty, intake,
                    investigate_cloudwatch, investigate_github,
                    investigate_newrelic, investigate_slack,
                    investigate_splunk, resolve_service, score_report,
                    write_report)
from .state import RCAState

INVESTIGATORS = ["slack", "splunk", "newrelic", "cloudwatch", "github"]


def _fan_out(state: RCAState):
    return [Send(name, state) for name in INVESTIGATORS]


def build_graph(checkpointer=None):
    g = StateGraph(RCAState)
    g.add_node("intake", intake)
    g.add_node("resolve_service", resolve_service)
    g.add_node("fetch_pagerduty", fetch_pagerduty)
    g.add_node("slack", investigate_slack)
    g.add_node("splunk", investigate_splunk)
    g.add_node("newrelic", investigate_newrelic)
    g.add_node("cloudwatch", investigate_cloudwatch)
    g.add_node("github", investigate_github)
    g.add_node("analyze_patterns", analyze_patterns)
    g.add_node("write_report", write_report)
    g.add_node("score_report", score_report)

    g.add_edge(START, "intake")
    g.add_edge("intake", "resolve_service")
    g.add_edge("resolve_service", "fetch_pagerduty")
    g.add_conditional_edges("fetch_pagerduty", _fan_out)
    for node in ("slack", "splunk", "newrelic", "cloudwatch", "github"):
        g.add_edge(node, "analyze_patterns")
    g.add_edge("analyze_patterns", "write_report")
    g.add_edge("write_report", "score_report")
    g.add_edge("score_report", END)
    return g.compile(checkpointer=checkpointer)


def run(incident_input: str, service: str | None = None,
        window_start: str | None = None, window_end: str | None = None,
        thread_id: str | None = None) -> RCAState:
    checkpointer = None
    config = None
    if thread_id:
        try:
            from langgraph.checkpoint.sqlite import SqliteSaver
            import sqlite3
            db = cfg.ARTIFACTS_DIR / "triage" / "checkpoints.sqlite"
            db.parent.mkdir(parents=True, exist_ok=True)
            checkpointer = SqliteSaver(sqlite3.connect(str(db), check_same_thread=False))
            config = {"configurable": {"thread_id": thread_id}}
        except ImportError:
            print("warning: langgraph-checkpoint-sqlite not installed; "
                  "checkpointing disabled", file=sys.stderr)
    graph = build_graph(checkpointer=checkpointer)
    init: RCAState = {"incident_input": incident_input, "service_name": service,
                      "window_start": window_start, "window_end": window_end,
                      "findings": []}
    return graph.invoke(init, config=config) if config else graph.invoke(init)
