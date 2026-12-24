"""Evidence-source clients. Each function degrades gracefully: raises
ToolUnavailable with a precise reason when credentials/access are missing."""
from __future__ import annotations

import json
import os
import subprocess
from typing import Any

import requests


class ToolUnavailable(RuntimeError):
    pass


def _env(*names: str) -> str | None:
    for n in names:
        v = os.environ.get(n)
        if v:
            return v
    return None


# ---------------- PagerDuty ----------------

def pagerduty_incident(incident_id: str) -> dict[str, Any]:
    token = _env("PAGERDUTY_API_KEY", "PAGERDUTY_TOKEN")
    if not token:
        raise ToolUnavailable("PAGERDUTY_API_KEY not set and no PagerDuty MCP server")
    h = {"Authorization": f"Token token={token}", "Accept": "application/vnd.pagerduty+json;version=2"}
    base = "https://api.pagerduty.com"
    inc = requests.get(f"{base}/incidents/{incident_id}", headers=h, timeout=30).json()
    alerts = requests.get(f"{base}/incidents/{incident_id}/alerts", headers=h, timeout=30).json()
    notes = requests.get(f"{base}/incidents/{incident_id}/notes", headers=h, timeout=30).json()
    entries = requests.get(f"{base}/incidents/{incident_id}/log_entries", headers=h,
                           params={"limit": 100}, timeout=30).json()
    return {"incident": inc.get("incident", {}), "alerts": alerts.get("alerts", []),
            "notes": notes.get("notes", []), "log_entries": entries.get("log_entries", [])}


# ---------------- Slack ----------------

def slack_search(channels: list[str], query: str, oldest: str | None,
                 latest: str | None) -> list[dict[str, Any]]:
    token = _env("SLACK_BOT_TOKEN", "SLACK_TOKEN")
    if not token:
        raise ToolUnavailable("SLACK_BOT_TOKEN not set and no Slack MCP server")
    h = {"Authorization": f"Bearer {token}"}
    messages: list[dict[str, Any]] = []
    for ch in channels:
        params: dict[str, Any] = {"channel": ch, "limit": 100}
        if oldest:
            params["oldest"] = oldest
        if latest:
            params["latest"] = latest
        r = requests.get("https://slack.com/api/conversations.history", headers=h,
                         params=params, timeout=30).json()
        if r.get("ok"):
            messages.extend({"channel": ch, **m} for m in r.get("messages", []))
        else:
            messages.append({"channel": ch, "error": r.get("error")})
    if query:
        r = requests.get("https://slack.com/api/search.messages", headers=h,
                         params={"query": query, "count": 100,
                                 "sort": "timestamp", "sort_dir": "desc"}, timeout=30).json()
        if r.get("ok"):
            messages.extend(m.get("message", {}) for m in r.get("messages", {}).get("matches", []))
    return messages


# ---------------- Splunk ----------------

def splunk_search(splunk_cfg: dict[str, Any], service_field: str,
                  earliest: str, latest: str) -> dict[str, Any]:
    url = _env("SPLUNK_URL")
    token = _env("SPLUNK_TOKEN")
    if not (url and token):
        raise ToolUnavailable("SPLUNK_URL/SPLUNK_TOKEN not set and no Splunk MCP server")
    idx = splunk_cfg.get("index", "*")
    src = splunk_cfg.get("source")
    svc = splunk_cfg.get("service_field") or service_field
    search = f'index={idx}' + (f' source="{src}"' if src else "")
    search += f' (ERROR OR FATAL OR Exception OR "level=ERROR")'
    if svc:
        search += f' | search SERVICE="{svc}"'
    search += " | head 200"
    r = requests.post(f"{url.rstrip('/')}/services/search/jobs",
                      headers={"Authorization": f"Bearer {token}"},
                      data={"search": search, "earliest_time": earliest,
                            "latest_time": latest, "output_mode": "json"},
                      timeout=30)
    r.raise_for_status()
    job = r.json()
    sid = job.get("sid")
    if not sid:
        raise ToolUnavailable(f"Splunk job failed: {job}")
    import time
    for _ in range(30):
        res = requests.get(f"{url.rstrip('/')}/services/search/jobs/{sid}",
                           headers={"Authorization": f"Bearer {token}"},
                           params={"output_mode": "json"}, timeout=30).json()
        if res.get("entry", [{}])[0].get("content", {}).get("isDone"):
            break
        time.sleep(2)
    results = requests.get(f"{url.rstrip('/')}/services/search/jobs/{sid}/results",
                           headers={"Authorization": f"Bearer {token}"},
                           params={"output_mode": "json", "count": 200}, timeout=30).json()
    return {"search": search, "results": results.get("results", [])}


# ---------------- New Relic ----------------

def newrelic_query(account_id: str, nrql: str) -> dict[str, Any]:
    key = _env("NEW_RELIC_API_KEY", "NEW_RELIC_USER_API_KEY")
    if not key:
        raise ToolUnavailable("NEW_RELIC_API_KEY not set and no New Relic MCP server")
    query = {"query": "{ actor { account(id: %s) { nrql(query: \"%s\") { results } } } }"
             % (account_id, nrql.replace('"', '\\"'))}
    r = requests.post("https://api.newrelic.com/graphql",
                      headers={"Api-Key": key, "Content-Type": "application/json"},
                      json=query, timeout=30)
    r.raise_for_status()
    return r.json()


def newrelic_golden_signals(nr_cfg: dict[str, Any], app: str,
                            start: str, end: str) -> dict[str, Any]:
    acct = nr_cfg.get("account_id_prod")
    if not acct:
        raise ToolUnavailable("newrelic.account_id_prod missing in services.yaml")
    nrql = (f"SELECT count(*) AS throughput, average(duration)*1000 AS avg_ms, "
            f"percentile(duration,95)*1000 AS p95_ms FROM Transaction "
            f"WHERE appName='{app}' SINCE '{start}' UNTIL '{end}' TIMESERIES 5 minutes")
    err = (f"SELECT count(*) FROM TransactionError WHERE appName='{app}' "
           f"FACET error.class, error.message SINCE '{start}' UNTIL '{end}' LIMIT 20")
    return {"golden": newrelic_query(str(acct), nrql), "errors": newrelic_query(str(acct), err)}


# ---------------- AWS CloudWatch ----------------

def _boto3_client(service: str, region: str | None = None):
    try:
        import boto3
    except ImportError:
        raise ToolUnavailable("boto3 not installed (pip install -r framework/requirements.txt)")
    try:
        return boto3.client(service, region_name=region) if region else boto3.client(service)
    except Exception as e:  # NoCredentialsError, NoRegionError, etc.
        raise ToolUnavailable(f"AWS credentials/region unavailable: {e}")


def cloudwatch_logs(log_group_prefix: str, region: str | None,
                     start: str, end: str) -> dict[str, Any]:
    logs = _boto3_client("logs", region)
    groups = logs.describe_log_groups(logGroupNamePrefix=log_group_prefix).get("logGroups", [])
    names = [g["logGroupName"] for g in groups][:5]
    if not names:
        return {"log_groups": [], "results": []}
    qid = logs.start_query(
        logGroupNames=names,
        startTime=int(__import__("datetime").datetime.fromisoformat(start.replace("Z", "+00:00")).timestamp()),
        endTime=int(__import__("datetime").datetime.fromisoformat(end.replace("Z", "+00:00")).timestamp()),
        queryString='fields @timestamp, @message | filter @message like /ERROR|Exception|FATAL/ | limit 200',
    )["queryId"]
    import time
    for _ in range(30):
        res = logs.get_query_results(queryId=qid)
        if res["status"] in ("Complete", "Failed", "Cancelled"):
            break
        time.sleep(2)
    return {"log_groups": names, "results": res.get("results", []), "status": res["status"]}


def cloudwatch_alarms(alarm_names: list[str], region: str | None) -> dict[str, Any]:
    cw = _boto3_client("cloudwatch", region)
    out = []
    for name in alarm_names:
        try:
            hist = cw.describe_alarm_history(AlarmName=name, MaxRecords=20)
            out.append({"alarm": name, "history": hist.get("AlarmHistoryItems", [])})
        except Exception as e:
            out.append({"alarm": name, "error": str(e)})
    return {"alarms": out}


# ---------------- GitHub ----------------

def gh(cmd: list[str]) -> str:
    try:
        r = subprocess.run(["gh"] + cmd, capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        raise ToolUnavailable("gh CLI not installed")
    if r.returncode != 0:
        raise ToolUnavailable(f"gh failed: {r.stderr.strip()[:300]}")
    return r.stdout


def github_changes(repo: str, since: str) -> dict[str, Any]:
    owner_repo = repo.rstrip("/").split("github.com/")[-1].removeprefix("git@github.com:")
    prs = json.loads(gh(["pr", "list", "--repo", owner_repo, "--state", "merged",
                        "--search", f"merged:>={since}", "--limit", "30",
                        "--json", "number,title,mergedAt,author,files,url"]))
    rels = gh(["release", "list", "--repo", owner_repo, "--limit", "10"]).strip()
    return {"repo": owner_repo, "merged_prs": prs, "releases": rels}
