#!/usr/bin/env python3
"""Fetch committed combined outputs and save an honest final receipt.

This command runs only after output publication. It reads pinned GitHub bytes;
it does not mistake the checkout or a successful import for remote publication.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from screener.full_run import TERMINAL, verify_saved
from screener.research_quality import assess_research_quality, plugin_tested
from screener.chatgpt_supplement import NEWS_CONTRACT_KEYS, validate_news_contract

RECEIPT_ROOT = Path("outputs/research/full_runs")


def fetch_bytes(url):
    token = os.environ.get("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github.raw+json",
               "User-Agent": "AI-Screener-committed-output-verifier"}
    if token:
        headers["Authorization"] = "Bearer " + token
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                        timeout=20) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise RuntimeError("GitHub read failed: HTTP " + str(exc.code)) from None
        except urllib.error.URLError:
            if attempt == 2:
                raise RuntimeError("GitHub read failed after three attempts") from None
        time.sleep(attempt + 1)
    raise RuntimeError("GitHub read did not return data")


def download_and_verify(repository, output_directory, commit, run_id, fetch=None):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Repository must be owner/name")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("An exact 40-character commit SHA is required")
    if not re.fullmatch(r"[0-9]{8,16}", run_id):
        raise ValueError("Invalid source run ID")
    match = re.fullmatch(r"(outputs/research/[0-9]{4}-[0-9]{2}-[0-9]{2}/" +
                         re.escape(run_id) + r")/chatgpt/reviewed-[0-9]{3}",
                         output_directory)
    if not match:
        raise ValueError("Output directory must belong to the source run")
    fetch = fetch or fetch_bytes
    base = "https://raw.githubusercontent.com/" + repository + "/" + commit + "/"

    def remote_json(path):
        return json.loads(fetch(base + path).decode("utf-8"))

    with tempfile.TemporaryDirectory(prefix="screener-readback-") as temporary:
        root = Path(temporary)
        manifest_bytes = fetch(base + output_directory + "/manifest.json")
        manifest = json.loads(manifest_bytes.decode("utf-8"))
        if not isinstance(manifest, dict) or not manifest:
            raise ValueError("Invalid output manifest")
        for name, sha in manifest.items():
            if (not isinstance(name, str) or Path(name).name != name or
                    name in {".", "..", "manifest.json"} or
                    not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or
                    not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha)):
                raise ValueError("Unsafe or invalid output manifest entry")
            (root / name).write_bytes(fetch(base + output_directory + "/" + name))
        (root / "manifest.json").write_bytes(manifest_bytes)
        source = match.group(1)
        queue = remote_json(source + "/chatgpt_work_queue.json")
        contract = remote_json(source + "/full_run_status.json")
        required_policy = max(queue.get("required_research_coverage_policy", 1),
                              contract.get("required_research_coverage_policy", 1))
        receipt = verify_saved(root, commit, required_policy_version=required_policy)
        if receipt.get("run_id") != run_id:
            raise ValueError("Output status belongs to a different run")
        if (queue.get("baseline_hashes") != receipt.get("baseline_hashes") or
                contract.get("baseline_hashes") != receipt.get("baseline_hashes")):
            raise ValueError("Pinned source contract and combined output disagree")
        if any(value.get("news_contract_version") == 2 for value in (contract, queue, receipt)):
            validate_news_contract(contract, historical_four_days=True)
            for key in ("cutoff", "news_window_start", *NEWS_CONTRACT_KEYS):
                if queue.get(key) != contract.get(key) or receipt.get(key) != contract.get(key):
                    raise ValueError("Pinned weekly source window and combined output disagree")
        log = json.loads((root / "research_log.json").read_text())
        if (log.get("run_id") != run_id or log.get("baseline_sha256") !=
                receipt["baseline_hashes"]["extended.csv"]):
            raise ValueError("Output research log belongs to a different source")
        required = {(row["ticker"], field) for row in queue["rows"]
                    for field in row["missing_fields"]}
        attempts = {}
        for entry in log.get("attempts", []):
            pair = (entry["ticker"], entry["field"])
            if pair not in required or pair in attempts:
                raise ValueError("Unknown or duplicate research attempt")
            attempts[pair] = entry
        pending = {pair for pair in required if pair not in attempts or
                   attempts[pair].get("outcome") not in TERMINAL or
                   attempts[pair].get("audit_requires_retry") is True or
                   attempts[pair].get("retry_required") is True}
        quality = assess_research_quality(log, receipt["required_research_coverage_policy"])
        pending.update((item["ticker"], item["field"]) for item in quality["pending_fields"])
        called = plugin_tested(log, quality)
        report_path = root / "extended_chatgpt_reviewed.report.json"
        if not report_path.exists():
            raise ValueError("Reviewed import report is missing")
        report = json.loads(report_path.read_text())
        accepted = {(item["ticker"], item["field"]) for item in report.get("applied", [])}
        invalid_verified = {pair for pair, entry in attempts.items()
                            if entry.get("outcome") == "verified" and pair not in accepted}
        if receipt.get("research_complete") and (pending or not called or invalid_verified):
            raise ValueError("Claimed completion does not match queue, plugins or accepted imports")
        receipt.update(repository=repository, output_directory=output_directory,
                       readback_method="pinned GitHub raw HTTPS, all manifest entries",
                       queued_fields_total=len(required),
                       queued_fields_terminal=len(required) - len(pending),
                       queued_fields_pending=len(pending),
                       verified_import_mismatches=len(invalid_verified),
                       verified_at_utc=datetime.now(timezone.utc).isoformat())
        return receipt


def save_receipt(receipt, request_id, state_path):
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", request_id):
        raise ValueError("Invalid request ID")
    run_id = receipt["run_id"]
    path = RECEIPT_ROOT / (run_id + ".json")
    receipt = dict(receipt, request_id=request_id)
    # Fetch/validation finish before any receipt or shared-state write.
    state = json.loads(Path(state_path).read_text())
    updates = {"phase": receipt["status"], "completion_receipt": str(path),
               "output_directory": receipt["output_directory"],
               "saved_commit": receipt["saved_commit"],
               "complete": receipt["complete"]}
    for active in (state.get("active_run"),
                   state.get("full_run_process", {}).get("active_run")):
        if isinstance(active, dict) and str(active.get("run_id")) == run_id:
            active.update(updates)
            if isinstance(active.get("chatgpt"), dict):
                active["chatgpt"]["final_output_directory"] = receipt["output_directory"]
    state["updated_utc"] = receipt["verified_at_utc"]
    state["last_verified_combined_run"] = dict(updates, run_id=run_id)
    if str(state.get("active_run", {}).get("run_id")) == run_id:
        state["status"] = receipt["status"]
        state["next_command"] = ("Report saved combined CSVs and remaining gaps."
                                 if receipt["complete"] else
                                 "Resume pending research from the saved queue; preserve partial combined CSVs.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
    Path(state_path).write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--output-directory", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--request-id", required=True)
    parser.add_argument("--state", default="docs/SCREENER_STATE.json")
    args = parser.parse_args()
    receipt = download_and_verify(args.repository, args.output_directory,
                                  args.commit, args.run_id)
    path = save_receipt(receipt, args.request_id, args.state)
    print(json.dumps({"receipt": str(path), "status": receipt["status"],
                      "complete": receipt["complete"],
                      "saved_commit": receipt["saved_commit"]}))


if __name__ == "__main__":
    main()

