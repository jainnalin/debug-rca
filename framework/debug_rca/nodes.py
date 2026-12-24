"""LangGraph nodes — one per pipeline stage, mirroring the .agents/ roles."""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from . import config as cfg
from .state import RCAState
from . import tools


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso(d: dt.datetime) -> str:
    return d.isoformat()


def _epoch(d: dt.datetime) -> str:
    return str(int(d.timestamp()))


def _finding(name: str, status: str, summary: str, path: str | None = None) -> dict[str, Any]:
    return {"name": name, "status": status, "summary": summary[:4000], "path": path}


def _artifact_text(findings: list[dict[str, Any]], state: RCAState) -> str:
    """Collect artifact file contents for the writer prompt."""
    parts = []
    for f in findings:
        if f.get("path") and Path(f["path"]).exists():
            parts.append(f"### {f['name']}\n\n{Path(f['path']).read_text()[:12000]}")
    pattern = cfg.ARTIFACTS_DIR / "triage" / "rca-pattern-analysis.md"
    if pattern.exists():
        parts.append(f"### rca_pattern_analysis\n\n{pattern.read_text()[:8000]}")
    return "\n\n".join(parts)


# ---------------- stages ----------------

def intake(state: RCAState) -> dict[str, Any]:
    text = state["incident_input"]
    incident_id = cfg.extract_incident_id(text) or state.get("incident_id")
    end = _now()
    start = end - dt.timedelta(hours=24)
    return {"incident_id": incident_id,
            "window_end": state.get("window_end") or _iso(end),
            "window_start": state.get("window_start") or _iso(start)}


def resolve_service(state: RCAState) -> dict[str, Any]:
    services = cfg.load_services()
    svc = cfg.resolve_service(services, state["incident_input"], state.get("service_name"))
    if not svc:
        return {"error": "no matching service in config/services.yaml"}
    return {"service_name": svc.get("name"), "service_config": svc}


def fetch_pagerduty(state: RCAState) -> dict[str, Any]:
    iid = state.get("incident_id")
    svc_name = state.get("service_name") or "unknown"
    if not iid:
        return {"findings": [_finding("pagerduty", "skipped", "no incident id provided")]}
    try:
        data = tools.pagerduty_incident(iid)
        inc = data["incident"]
        created = inc.get("created_at")
        if created:
            try:
                t = dt.datetime.fromisoformat(created.replace("Z", "+00:00"))
                return {"window_start": _iso(t), "window_end": _iso(t + dt.timedelta(hours=2))}
            except ValueError:
                pass
        md = [f"# PagerDuty incident {iid}", f"- title: {inc.get('title')}",
              f"- status: {inc.get('status')}", f"- service: {(inc.get('service') or {}).get('summary')}",
              f"- urgency: {inc.get('urgency')}", "", "## Log entries"]
        for e in data["log_entries"][:50]:
            md.append(f"- {e.get('created_at')} {e.get('channel')} {e.get('summary', '')[:200]}")
        path = cfg.write_artifact("pagerduty", svc_name, f"{iid}.md", "\n".join(md))
        return {"findings": [_finding("pagerduty", "ok",
                                       f"incident '{inc.get('title')}' status={inc.get('status')}",
                                       str(path))]}
    except tools.ToolUnavailable as e:
        return {"findings": [_finding("pagerduty", "unavailable", str(e))]}
    except Exception as e:
        return {"findings": [_finding("pagerduty", "error", str(e))]}


# ---------------- investigators ----------------

def _investigate(name: str, fn) -> dict[str, Any]:
    try:
        result = fn()
        return {"findings": [_finding(name, "ok", "collected", result)]}
    except tools.ToolUnavailable as e:
        return {"findings": [_finding(name, "unavailable", str(e))]}
    except Exception as e:
        return {"findings": [_finding(name, "error", str(e))]}


def investigate_slack(state: RCAState) -> dict[str, Any]:
    svc = state.get("service_config") or {}
    slack = svc.get("slack") or {}
    channels = [c for c in [slack.get("id"), slack.get("name")] if c]
    channels += [c.get("id") or c.get("name") for c in slack.get("upstream_channels", [])]
    channels = [str(c) for c in channels if c]
    if not channels:
        return {"findings": [_finding("slack", "skipped", "no slack channels configured")]}
    def run():
        msgs = tools.slack_search(channels, state.get("service_name") or "",
                                  state["window_start"], state["window_end"])
        path = cfg.write_artifact("slack", state["service_name"] or "unknown",
                                  "messages.json", json.dumps(msgs, indent=2, default=str))
        return str(path)
    return _investigate("slack", run)


def investigate_splunk(state: RCAState) -> dict[str, Any]:
    svc = state.get("service_config") or {}
    splunk = svc.get("splunk") or {}
    if not splunk:
        return {"findings": [_finding("splunk", "skipped", "no splunk config")]}
    def run():
        res = tools.splunk_search(splunk, state.get("service_name") or "",
                                  state["window_start"], state["window_end"])
        path = cfg.write_artifact("splunk", state["service_name"] or "unknown",
                                  "results.json", json.dumps(res, indent=2, default=str))
        return str(path)
    return _investigate("splunk", run)


def investigate_newrelic(state: RCAState) -> dict[str, Any]:
    svc = state.get("service_config") or {}
    nr = svc.get("newrelic") or {}
    if not nr:
        return {"findings": [_finding("newrelic", "skipped", "no newrelic config")]}
    app = nr.get("routes", [state.get("service_name")])[0] if nr.get("routes") else state.get("service_name")
    app = state.get("service_name") or app
    def run():
        res = tools.newrelic_golden_signals(nr, app, state["window_start"], state["window_end"])
        path = cfg.write_artifact("newrelic", state["service_name"] or "unknown",
                                  "signals.json", json.dumps(res, indent=2, default=str))
        return str(path)
    return _investigate("newrelic", run)


def investigate_cloudwatch(state: RCAState) -> dict[str, Any]:
    svc = state.get("service_config") or {}
    cw = svc.get("cloudwatch") or {}
    if not cw:
        return {"findings": [_finding("cloudwatch", "skipped", "no cloudwatch config")]}
    def run():
        logs = tools.cloudwatch_logs(cw.get("log_group_prefix", "/"),
                                     cw.get("region"), state["window_start"], state["window_end"])
        alarms = tools.cloudwatch_alarms(cw.get("alarms", []), cw.get("region"))
        path = cfg.write_artifact("cloudwatch", state["service_name"] or "unknown",
                                  "results.json", json.dumps({"logs": logs, "alarms": alarms},
                                                             indent=2, default=str))
        return str(path)
    return _investigate("cloudwatch", run)


def investigate_github(state: RCAState) -> dict[str, Any]:
    svc = state.get("service_config") or {}
    repo = svc.get("repo")
    if not repo:
        return {"findings": [_finding("github", "skipped", "no repo configured")]}
    since = (dt.datetime.fromisoformat(state["window_start"].replace("Z", "+00:00"))
             - dt.timedelta(days=2)).date().isoformat()
    def run():
        res = tools.github_changes(repo, since)
        path = cfg.write_artifact("triage", state["service_name"] or "unknown",
                                  "changes.json", json.dumps(res, indent=2, default=str))
        return str(path)
    return _investigate("github", run)


# ---------------- patterns & writer ----------------

def analyze_patterns(state: RCAState) -> dict[str, Any]:
    docs = [p for p in cfg.RCADOCS_DIR.iterdir() if p.is_file() and p.suffix.lower() in
            (".md", ".txt")] if cfg.RCADOCS_DIR.exists() else []
    if not docs:
        return {"findings": [_finding("rca_patterns", "skipped", "input/RCAdocs empty")]}
    listing = "\n".join(f"- {p.name}" for p in docs)
    path = cfg.write_artifact("triage", "global", "rca-docs-index.md",
                              f"# Historical RCA docs ({len(docs)})\n\n{listing}")
    return {"findings": [_finding("rca_patterns", "ok",
                                   f"{len(docs)} historical RCA docs indexed", str(path))]}


def write_report(state: RCAState) -> dict[str, Any]:
    svc_name = state.get("service_name") or "unknown"
    findings = state.get("findings", [])
    evidence = _artifact_text(findings, state)
    status_lines = "\n".join(f"- {f['name']}: {f['status']} — {f['summary'][:200]}"
                             for f in findings)

    prompt = f"""You are an RCA analyst. Synthesize the evidence below into a root-cause analysis report for service '{svc_name}', incident '{state.get('incident_id')}'.

## Source status
{status_lines}

## Evidence artifacts
{evidence if evidence else '(no artifacts collected — all sources unavailable)'}

## Required report structure (markdown)
# RCA Report — {svc_name} {state.get('incident_id') or ''}
## Summary
## Impact
## Timeline
## Root cause
## Alternative hypotheses (scored table: hypothesis | supporting | contradicting | score 0-100)
## Contributing factors
## Evidence appendix
## Recommendations
## Open questions

Rules: separate confirmed facts from hypotheses; cite sources inline; surface conflicts between sources; be concise."""

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        md = f"# RCA Report — {svc_name}\n\n_(ANTHROPIC_API_KEY not set — report generation skipped. Evidence artifacts are under artifacts/.)_\n\n## Source status\n{status_lines}"
    else:
        try:
            import anthropic
            client = anthropic.Anthropic()
            resp = client.messages.create(
                model="claude-sonnet-4-5",
                max_tokens=8192,
                messages=[{"role": "user", "content": prompt}],
            )
            md = resp.content[0].text
        except Exception as e:
            md = f"# RCA Report — {svc_name}\n\n_(report generation failed: {e})_\n\n## Source status\n{status_lines}"

    safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in svc_name)
    iid = state.get("incident_id") or "manual"
    md_path = cfg.ARTIFACTS_DIR / "triage" / f"{safe}-{iid}-report.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(md)

    pdf_path = None
    try:
        r = subprocess.run(["python3", str(cfg.PDF_SCRIPT), str(md_path)],
                           capture_output=True, text=True, timeout=120)
        if r.returncode == 0:
            pdf_path = str(md_path.with_suffix(".pdf"))
    except Exception:
        pass

    cfg.append_log(f"[{_now().isoformat()}] rca_report_writer | service: {svc_name} | "
                   f"incident: {iid} | report: {md_path.name}")
    return {"report_md": str(md_path), "report_pdf": pdf_path}


def score_report(state: RCAState) -> dict[str, Any]:
    """Post-report hypothesis audit — mirrors hypothesis_score_debug_skill."""
    md_path = state.get("report_md")
    if not md_path or not Path(md_path).exists():
        return {"findings": [_finding("hypothesis_score", "skipped", "no report to score")]}
    md = Path(md_path).read_text()
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return {"findings": [_finding("hypothesis_score", "skipped", "ANTHROPIC_API_KEY not set")]}

    prompt = f"""Audit the root-cause hypotheses in this RCA report. Re-score each independently against the evidence — do NOT inherit the report's scores.

Rubric (score 0-100 each): timing correlation (high weight), error-signature match (high), blast radius (medium), historical pattern match (medium), contradicting evidence (high penalty).

Append a '## Score audit' section to the report containing:
- Ranked hypothesis table: hypothesis | score | key supporting evidence | key contradicting evidence
- Verdict: top hypothesis, confidence (high/medium/low), what's missing to raise confidence

Report markdown:

{md}"""
    try:
        import anthropic
        client = anthropic.Anthropic()
        resp = client.messages.create(model="claude-sonnet-4-5", max_tokens=4096,
                                      messages=[{"role": "user", "content": prompt}])
        audit = resp.content[0].text
    except Exception as e:
        return {"findings": [_finding("hypothesis_score", "error", str(e))]}

    if "## Score audit" not in md:
        md = md.rstrip() + "\n\n" + audit
    Path(md_path).write_text(md)

    pdf_path = None
    try:
        r = subprocess.run(["python3", str(cfg.PDF_SCRIPT), md_path],
                           capture_output=True, text=True, timeout=120)
        if r.returncode == 0:
            pdf_path = str(Path(md_path).with_suffix(".pdf"))
    except Exception:
        pass

    cfg.append_log(f"[{_now().isoformat()}] hypothesis_score | report: {Path(md_path).name}")
    return {"report_pdf": pdf_path,
            "findings": [_finding("hypothesis_score", "ok", "score audit appended", md_path)]}

