#!/usr/bin/env python3
"""Start one explicitly authorized source run through a dedicated request."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent))
from screener_branch import target_branch

PREFIX = "outputs/research/source_requests/"
PREPARED = Path(".screener-source-request.json")
WORKFLOW = "research-screener.yml"
ALLOWED_TARGETS = (25, 50, 100, 200, 500)


def run(*args, **kwargs):
    return subprocess.run(args, check=True, text=True, **kwargs)


def validate_request(path, data):
    request_id = data.get("request_id", "")
    if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", request_id):
        raise ValueError("Invalid source request ID")
    if path != PREFIX + request_id + ".json":
        raise ValueError("Source request filename must match request ID")
    if data.get("enabled") is not True or data.get("action") != "collect":
        raise ValueError("Source collection requires enabled=true and action=collect")
    if data.get("authorization") != "new_collection":
        raise ValueError("Explicit new_collection authorization is required")
    if type(data.get("target")) is not int or data["target"] not in ALLOWED_TARGETS:
        raise ValueError("Collection target must be 25, 50, 100, 200 or 500 tickers")
    required = {"enabled", "action", "authorization", "request_id", "target"}
    optional = {"gpt_research", "gemini_digest", "gemini_request_budget", "fresh_sources"}
    if not required <= set(data) <= required | optional:
        raise ValueError("Unknown flags are not allowed in source requests")
    for name in ("gpt_research", "gemini_digest", "fresh_sources"):
        if name in data and type(data[name]) is not bool:
            raise ValueError(name + " must be boolean")
    if "gemini_request_budget" in data and (type(data["gemini_request_budget"]) is not int
                                            or not 1 <= data["gemini_request_budget"] <= 32):
        raise ValueError("Gemini request budget must be between 1 and 32")
    return dict(data)


def digest(request):
    public = {k: v for k, v in request.items() if not k.startswith("_")}
    return hashlib.sha256(json.dumps(public, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def ensure_no_unfinished_run(state):
    # Holds can be stored by the coordinator anywhere in the shared state.
    # Check recursively before considering whether an older run is complete.
    pending = [state]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            if value.get("user_hold"):
                raise ValueError("Saved user hold prevents new collection")
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
    for active in (state.get("active_run"), state.get("full_run_process", {}).get("active_run")):
        if isinstance(active, dict):
            if active.get("user_hold"):
                raise ValueError("Saved user hold prevents new collection")
            if active.get("run_id") and active.get("complete") is not True:
                # A verified partial export ends source collection when no GPT
                # follow-up was requested. Keep its partial status and snapshot.
                saved_partial = (
                    active.get("status") == "PARTIAL_SOURCE_SAVED"
                    and active.get("source_readback_verified") is True
                    and active.get("gpt_research_enabled") is False
                    and active.get("source_commit")
                    and active.get("csv")
                )
                if not saved_partial:
                    raise ValueError("A saved run still has unfinished work")


def api(method, endpoint, payload=None):
    repository = os.environ["GITHUB_REPOSITORY"]
    token = os.environ["GITHUB_TOKEN"]
    headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "AI-Screener-source-request"}
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request("https://api.github.com/repos/" + repository + "/" + endpoint,
                                     headers=headers, data=data, method=method)
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            body = response.read()
        return json.loads(body) if body else None
    except urllib.error.HTTPError as exc:
        raise RuntimeError("GitHub source-launch API HTTP " + str(exc.code)) from None
    except urllib.error.URLError:
        raise RuntimeError("GitHub source-launch API unavailable; delivery may be unknown") from None


def read_current_state():
    # Read this version's current state immediately before dispatch.
    value = api("GET", "contents/docs/SCREENER_STATE.json?ref=" +
                urllib.parse.quote(target_branch(), safe=""))
    if value.get("encoding") != "base64" or not isinstance(value.get("content"), str):
        raise ValueError("Could not read the latest shared state")
    state = json.loads(base64.b64decode(value["content"]).decode("utf-8"))
    if not isinstance(state, dict):
        raise ValueError("Latest shared state is invalid")
    return state


def find_run(request):
    title = "Screener request " + request["request_id"]
    branch = target_branch()
    for page in range(1, 4):
        data = api("GET", "actions/workflows/" + WORKFLOW +
                   "/runs?event=workflow_dispatch&branch=" +
                   urllib.parse.quote(branch, safe="") + "&per_page=100&page=" + str(page))
        rows = data.get("workflow_runs", [])
        for row in rows:
            if row.get("display_title") == title and row.get("head_branch") == branch:
                return row
        if len(rows) < 100:
            break
    return None


def result_path(request):
    return PREFIX + "results/" + request["request_id"] + ".json"


def write_result(request, status, **extra):
    path = Path(result_path(request))
    path.parent.mkdir(parents=True, exist_ok=True)
    value = dict(request_id=request["request_id"], request_sha256=digest(request),
                 code_branch=target_branch(),
                 status=status, updated_utc=datetime.now(timezone.utc).isoformat(),
                 launcher_run_id=os.environ.get("GITHUB_RUN_ID"), **extra)
    path.write_text(json.dumps(value, indent=2) + "\n")


def write_launch_summary(source_run_id, source_run_url):
    """Expose the confirmed child run link in the launcher Actions summary."""
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    with open(summary_path, "a", encoding="utf-8") as summary:
        summary.write(
            "\n## Source run started\n\n"
            + f"[Open source run {source_run_id}]({source_run_url})\n\n"
            + "Use this link to check whether the run is queued, running, or finished. "
            + "The coordinator does not continuously poll or read logs after launch confirmation.\n"
        )


def push_request_path(sha):
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Missing event commit")
    changed = run("git", "diff-tree", "--root", "--no-commit-id", "--name-status", "-r", sha,
                  capture_output=True).stdout.splitlines()
    expected = re.escape(PREFIX) + r"[^/]+\.json"
    if len(changed) != 1 or not re.fullmatch(r"A\t" + expected, changed[0]):
        raise ValueError("Push must add exactly one new source request and change no other files")
    return changed[0].split("\t", 1)[1]


def prepare():
    branch = target_branch()
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        path = os.environ.get("REQUEST_PATH_INPUT", "")
    elif os.environ.get("GITHUB_EVENT_NAME") == "push":
        path = push_request_path(os.environ.get("GITHUB_SHA", ""))
    else:
        raise ValueError("Unsupported request event")
    request = validate_request(path, json.loads(Path(path).read_text()))
    run("git", "fetch", "--quiet", "origin", branch)
    previous = subprocess.run(["git", "show", "origin/" + branch + ":" + result_path(request)],
                              text=True, capture_output=True)
    request["_new"] = previous.returncode != 0
    if not request["_new"]:
        prior = json.loads(previous.stdout)
        if prior.get("request_sha256") != digest(request):
            raise ValueError("Source request IDs cannot be reused with new settings")
    else:
        state = json.loads(run("git", "show", "origin/" + branch + ":docs/SCREENER_STATE.json",
                               capture_output=True).stdout)
        ensure_no_unfinished_run(state)
        # Do not overlap source jobs, even if shared state has not caught up yet.
        for status in ("queued", "in_progress"):
            jobs = api("GET", "actions/workflows/" + WORKFLOW + "/runs?status=" + status +
                       "&branch=" + urllib.parse.quote(branch, safe=""))
            if jobs.get("workflow_runs"):
                raise ValueError("A source workflow is already running or queued")
        write_result(request, "DISPATCHING", reason="Intent is saved before API dispatch")
    PREPARED.write_text(json.dumps(request, indent=2) + "\n")


def dispatch():
    branch = target_branch()
    request = json.loads(PREPARED.read_text())
    try:
        existing = find_run(request)
        if not existing and request["_new"]:
            ensure_no_unfinished_run(read_current_state())
            # One POST only. Ambiguous delivery is never retried blindly.
            inputs = {"target": str(request["target"]), "request_id": request["request_id"]}
            for name in ("gpt_research", "gemini_digest", "gemini_request_budget", "fresh_sources"):
                if name in request:
                    inputs[name] = str(request[name]).lower()
            api("POST", "actions/workflows/" + WORKFLOW + "/dispatches",
                {"ref": branch, "inputs": inputs})
            for attempt in range(6):
                existing = find_run(request)
                if existing:
                    break
                time.sleep(3)
        if existing:
            write_result(request, "DISPATCHED", source_run_id=str(existing["id"]),
                         source_run_url=existing["html_url"])
            write_launch_summary(str(existing["id"]), existing["html_url"])
            print("Source run", existing["id"], existing["html_url"])
        else:
            write_result(request, "DISPATCH_UNCONFIRMED",
                         reason="No matching run yet; retain intent and check again without a second dispatch")
            raise RuntimeError("Source launch has not been confirmed")
    except Exception as exc:
        write_result(request, "DISPATCH_UNCONFIRMED", reason=str(exc))
        raise


def publish():
    branch = target_branch()
    request = json.loads(PREPARED.read_text())
    path = result_path(request)
    if not Path(path).exists():
        # Replay with a known prior result does not create a new intent.
        return
    run("git", "config", "user.name", "github-actions[bot]")
    run("git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    run("git", "add", "-f", "--", path)
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode != 0:
        run("git", "commit", "-m", "Save source-launch result " + request["request_id"])
    for attempt in range(3):
        if subprocess.run(["git", "push", "origin", "HEAD:" + branch]).returncode == 0:
            return
        run("git", "fetch", "origin", branch)
        run("git", "rebase", "origin/" + branch)
    raise RuntimeError("Could not save source-launch result")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "dispatch", "publish"])
    globals()[parser.parse_args().command]()
