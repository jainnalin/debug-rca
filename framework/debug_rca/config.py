"""Load config/services.yaml and resolve incident input to a service."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG_PATH = REPO_ROOT / "config" / "services.yaml"
ARTIFACTS_DIR = REPO_ROOT / "artifacts"
LOG_PATH = REPO_ROOT / "logs" / "debug-workflow.log"
PDF_SCRIPT = REPO_ROOT / "scripts" / "md_to_pdf.py"
RCADOCS_DIR = REPO_ROOT / "input" / "RCADocs"
REPOS_DIR = REPO_ROOT / "repos"
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def load_env(path: Path = ENV_PATH) -> None:
    """Minimal .env loader (no python-dotenv dependency)."""
    import os
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()


def load_services(path: Path = CONFIG_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text()) or {}
    return data.get("services", [])


def service_matches(service: dict[str, Any], query: str) -> bool:
    """Loose match of an incident input against a service registry entry."""
    q = query.lower()
    candidates = [
        service.get("name", ""),
        service.get("asv", ""),
        (service.get("slack") or {}).get("name", ""),
        (service.get("slack") or {}).get("id", ""),
        (service.get("pagerduty") or {}).get("service_id", ""),
    ]
    return any(q and str(c).lower() in q or q in str(c).lower() for c in candidates if c)


def resolve_service(services: list[dict[str, Any]], incident_input: str,
                    explicit: str | None = None) -> dict[str, Any] | None:
    if explicit:
        for s in services:
            if s.get("name") == explicit:
                return s
    for s in services:
        if service_matches(s, incident_input):
            return s
    return services[0] if len(services) == 1 else None


def extract_incident_id(text: str) -> str | None:
    """Pull a PagerDuty-style incident ID (e.g. Q3UYLJ70P755Z3) from URLs or text."""
    m = re.search(r"incidents/([A-Z0-9]{8,})", text, re.I)
    if m:
        return m.group(1)
    m = re.search(r"\b([A-Z0-9]{10})\b", text)
    return m.group(1) if m else None


def write_artifact(kind: str, service: str, filename: str, content: str) -> Path:
    d = ARTIFACTS_DIR / kind
    d.mkdir(parents=True, exist_ok=True)
    p = d / filename
    p.write_text(content)
    return p


def append_log(line: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a") as f:
        f.write(line.rstrip() + "\n")
