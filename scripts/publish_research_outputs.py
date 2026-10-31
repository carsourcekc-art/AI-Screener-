"""Publish one saved source run and its GPT handoff without repeating collection."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.STDOUT)


def validate_run_owner(work, state, run_id, branch):
    """Allow a pending request only when its saved dispatch names this run."""
    for old in (state.get("active_run"), state.get("full_run_process", {}).get("active_run")):
        if not old or old.get("complete") is True or str(old.get("run_id")) == run_id:
            continue
        request_id = old.get("request_id", "")
        if old.get("run_id") or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", request_id):
            raise ValueError("A different unfinished run owns shared state")
        result_path = work / "outputs/research/source_requests/results" / (request_id + ".json")
        result = json.loads(result_path.read_text()) if result_path.exists() else {}
        if not (result.get("status") == "DISPATCHED"
                and result.get("request_id") == request_id
                and str(result.get("source_run_id")) == run_id
                and result.get("code_branch") == branch):
            raise ValueError("Pending request has no matching saved dispatch for this run")


def publish(root, run_id, branch):
    root = Path(root).resolve()
    if not re.fullmatch(r"[0-9]{1,20}", run_id):
        raise ValueError("Expected exact source run ID")
    git(root, "check-ref-format", "refs/heads/" + branch)
    matches = list((root / "outputs/research").glob("*/" + run_id + "/source_delivery.json"))
    if len(matches) != 1:
        raise ValueError("Expected exactly one source delivery receipt")
    output = matches[0].parent
    relative = output.relative_to(root)
    receipt = json.loads(matches[0].read_text())
    if receipt["run_id"] != run_id or receipt.get("csv") not in {
            "screener.csv", "partial_screener.csv", "source_checkpoint.csv", "selected_basic.csv"}:
        raise ValueError("Invalid source delivery identity")
    csv_path = relative / receipt["csv"]
    csv_bytes = (root / csv_path).read_bytes()
    if hashlib.sha256(csv_bytes).hexdigest() != receipt["sha256"]:
        raise ValueError("Source CSV hash mismatch")
    if len(list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig"))))) != receipt["rows"]:
        raise ValueError("Source CSV row count mismatch")
    csv_rows = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
    tickers = [row.get("Ticker") or row.get("Yahoo Ticker") for row in csv_rows]
    if not all(tickers) or len(tickers) != len(set(tickers)):
        raise ValueError("Missing or duplicate CSV tickers")
    selected_path = output / "selected_basic.csv"
    if selected_path.exists():
        selected_rows = list(csv.DictReader(io.StringIO(selected_path.read_text())))
        selected_tickers = {row.get("Ticker") or row.get("Yahoo Ticker") for row in selected_rows}
        if set(tickers) != selected_tickers:
            raise ValueError("Selected stocks lost or foreign stocks added during saving")
    contract_path = output / "full_run_status.json"
    contract = json.loads(contract_path.read_text()) if contract_path.exists() else {}
    enabled = receipt.get("gpt_research_enabled", False)
    source_complete = (receipt.get("kind", "source") == "source"
                       and receipt.get("collection_complete", True) is True)
    ready_for_gpt = enabled and source_complete
    verified = {str(csv_path): csv_bytes}
    if receipt.get("download_csv"):
        if receipt["download_csv"] != "download/screener.csv":
            raise ValueError("Unexpected CSV download path")
        download_path = relative / receipt["download_csv"]
        if (root / download_path).read_bytes() != csv_bytes:
            raise ValueError("Download CSV does not match source receipt")
        verified[str(download_path)] = csv_bytes
    if (output / "manifest.json").exists():
        manifest = json.loads((output / "manifest.json").read_text())
        for name in ("extended.csv", "chatgpt_work_queue.json", "chatgpt_evidence_template.json", "source_quality.json"):
            if (not ready_for_gpt or name == "source_quality.json") and not (output / name).exists():
                continue
            data = (output / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != manifest.get(name):
                raise ValueError("GPT input hash mismatch: " + name)
            verified[str(relative / name)] = data
    paths = [relative]
    for name in ("news_api_usage.json", "rolling_news_v1.json"):
        if (root / "state" / name).is_file():
            paths.append(Path("state") / name)
    trial = Path("outputs/research/source_trials") / run_id
    if (root / trial).is_dir() and trial != relative:
        paths.append(trial)
    handoff = None
    with tempfile.TemporaryDirectory(prefix="screener-publish-") as temporary:
        work = Path(temporary) / "checkout"
        git(root, "fetch", "origin", branch)
        git(root, "worktree", "add", "--detach", str(work), "origin/" + branch)
        try:
            for phase in ("source", "handoff"):
                for attempt in range(3):
                    git(work, "fetch", "origin", branch)
                    git(work, "reset", "--hard", "origin/" + branch)
                    if phase == "source":
                        for path in paths:
                            destination = work / path
                            destination.parent.mkdir(parents=True, exist_ok=True)
                            if (root / path).is_dir():
                                shutil.copytree(root / path, destination, dirs_exist_ok=True)
                            else:
                                shutil.copy2(root / path, destination)
                        git(work, "add", "-f", "--", *map(str, paths))
                    else:
                        for path, expected in verified.items():
                            if git(work, "show", "HEAD:" + path) != expected:
                                raise ValueError("Published source readback mismatch: " + path)
                        existing_path = work / relative / "chatgpt/handoff.json"
                        if existing_path.exists():
                            existing = json.loads(existing_path.read_text())
                            if existing.get("run_id") != run_id or existing.get("csv_sha256") != receipt["sha256"]:
                                raise ValueError("Conflicting saved handoff")
                            return existing
                        source_commit = git(work, "log", "-1", "--format=%H", "--", str(csv_path)).decode().strip()
                        handoff = dict(run_id=run_id, code_branch=branch,
                            status=("READY_FOR_GPT" if ready_for_gpt else "GPT_DISABLED" if source_complete else "PARTIAL_SOURCE_SAVED"),
                            source_commit=source_commit, source_directory=str(relative),
                            csv=str(csv_path), csv_sha256=receipt["sha256"], rows=receipt["rows"],
                            source_readback_verified=True, gpt_research_enabled=enabled,
                            queue=str(relative / "chatgpt_work_queue.json") if ready_for_gpt else None,
                            queued_tickers=contract.get("queued_tickers"),
                            queued_fields=contract.get("queued_fields"),
                            cutoff=receipt.get("cutoff"), complete=source_complete and not enabled,
                            next_action="Deliver verified source CSV in chat, then claim this saved GPT queue" if ready_for_gpt else "Deliver the saved CSV and report any partial data or failed stages",
                            automatic_chatgpt_execution=False)
                        repository = os.environ.get("GITHUB_REPOSITORY", "carsourcekc-art/AI-Screener-")
                        handoff["run_url"] = "https://github.com/" + repository + "/actions/runs/" + run_id
                        handoff["csv_url"] = "https://github.com/" + repository + "/blob/" + source_commit + "/" + str(csv_path)
                        handoff["csv_download_url"] = "https://github.com/" + repository + "/raw/" + source_commit + "/" + str(csv_path)
                        quality_file = work / relative / "source_quality.json"
                        handoff["source_quality"] = json.loads(quality_file.read_text()) if quality_file.exists() else {"status": "NOT_MEASURED"}
                        handoff_path = relative / "chatgpt/handoff.json"
                        (work / handoff_path).parent.mkdir(parents=True, exist_ok=True)
                        (work / handoff_path).write_text(json.dumps(handoff, indent=2) + "\n")
                        state_path = work / "docs/SCREENER_STATE.json"
                        state = json.loads(state_path.read_text())
                        validate_run_owner(work, state, run_id, branch)
                        active = {**handoff, "phase": handoff["status"]}
                        state.update(active_run=active, status=handoff["status"],
                            current_task=handoff["next_action"], next_command=handoff["next_action"], running_job=None)
                        state.setdefault("full_run_process", {})["active_run"] = active
                        state_path.write_text(json.dumps(state, indent=2) + "\n")
                        git(work, "add", "--", str(handoff_path), "docs/SCREENER_STATE.json")
                    git(work, "config", "user.name", "github-actions[bot]")
                    git(work, "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
                    if git(work, "diff", "--cached", "--name-only"):
                        git(work, "commit", "-m", "Save " + phase + " for source run " + run_id + " [skip ci]")
                    try:
                        git(work, "push", "origin", "HEAD:" + branch)
                        break
                    except subprocess.CalledProcessError:
                        if attempt == 2:
                            raise
                else:
                    raise RuntimeError("Publication retry budget exhausted")
            git(work, "fetch", "origin", branch)
            published = git(work, "show", "origin/" + branch + ":" + str(relative / "chatgpt/handoff.json"))
            if json.loads(published) != handoff:
                raise ValueError("Handoff readback mismatch")
            summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
            if summary_path:
                with open(summary_path, "a") as handle:
                    handle.write("\n## Saved screener results\n\n"
                        + "[View run](" + handoff["run_url"] + ") · "
                        + "[Download CSV](" + handoff["csv_download_url"] + ") · "
                        + "[View CSV](" + handoff["csv_url"] + ")\n\n"
                        + str(handoff["rows"]) + " stocks saved. Data status: "
                        + handoff["source_quality"]["status"] + ".\n")
            return handoff
        finally:
            git(root, "worktree", "remove", "--force", str(work))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    from screener_branch import target_branch
    print(json.dumps(publish(Path(__file__).resolve().parents[1], args.run_id, target_branch())))
