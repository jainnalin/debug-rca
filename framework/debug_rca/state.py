"""LangGraph state for the RCA pipeline."""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class RCAState(TypedDict, total=False):
    incident_input: str
    incident_id: str | None
    service_name: str | None
    service_config: dict[str, Any] | None
    window_start: str | None
    window_end: str | None
    # per-investigator results: name -> {"status": "ok"|"unavailable", "summary": str, "path": str}
    findings: Annotated[list[dict[str, Any]], operator.add]
    report_md: str | None
    report_pdf: str | None
    error: str | None
