#!/usr/bin/env python3
"""Finish the SAME source run; do not repeat stock discovery or provider pulls."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from screener.chatgpt_supplement import timestamp
from screener.full_run import finalize, read_csv, blank
from screener.chatgpt_supplement import apply_file


def _write_digest_updates(stage, updates):
    """Change digest fields only, keeping original CSV string representations."""
    for name, compatibility in (("extended_chatgpt_reviewed.csv", False),
                                ("screener_chatgpt_reviewed.csv", True)):
        file = stage / name
        fields, data = read_csv(file)
        for row in data:
            if row["Ticker"] not in updates:
                continue
            for field, value in updates[row["Ticker"]].items():
                if field not in fields and compatibility:
                    continue
                if field not in fields:
                    fields.append(field)
                row[field] = value
            if "Populated Field Count" in row:
                row["Populated Field Count"] = sum(
                    not blank(value) for field, value in row.items()
                    if field != "Populated Field Count")
        with file.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(data)


def _signature(row, cutoff):
    names = ["Ticker", "News Source Method", "News Publication Precision",
             "News Published Date"]
    for suffix in ("", " 2", " 3"):
        names.extend("News " + field + suffix for field in ("Title", "URL", "Published At"))
    value = {"cutoff": cutoff, "evidence": {name: row.get(name, "") for name in names}}
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def gemini_followup(stage, cutoff, symbols, checkpoint_path=None, *, lookback_days=4):
    """Retry missing summaries independently; failures cannot discard good batches.

    Checkpoints cache successful summaries only and are bound to the exact dated
    headline evidence and cutoff. They never cache a failed attempt as success.
    """
    _, rows = read_csv(stage / "extended_chatgpt_reviewed.csv")
    selected = [
        row for row in rows if blank(row.get("Daily Digest"))
        and (row["Ticker"] in symbols
             or str(row.get("Daily Digest AI Status") or "").startswith("GEMINI_ERROR_")
             or row.get("Daily Digest AI Status") == "AI_INPUT_LIMIT"
             or not blank(row.get("News Title")))
    ]
    existing = sum(row["Ticker"] not in symbols for row in selected)
    if not selected:
        return {"status": "NO_MISSING_DIGESTS", "new_digests": 0,
                "eligible": 0, "retried_existing": 0}

    updates, cached = {}, {}
    checkpoint_error = None
    checkpoint_path = Path(checkpoint_path) if checkpoint_path else None
    if checkpoint_path and checkpoint_path.exists():
        try:
            saved = json.loads(checkpoint_path.read_text())
            if saved.get("cutoff") == cutoff:
                cached = saved.get("successes", {})
                if not isinstance(cached, dict):
                    cached = {}
        except (OSError, ValueError, TypeError):
            checkpoint_error = "UNREADABLE_CHECKPOINT"
    for row in selected:
        entry = cached.get(row["Ticker"], {})
        entry = entry if isinstance(entry, dict) else {}
        fields = entry.get("fields", {})
        fields = fields if isinstance(fields, dict) else {}
        if (entry.get("signature") == _signature(row, cutoff)
                and not blank(fields.get("Daily Digest"))
                and fields.get("Daily Digest AI Status") == "OK"):
            updates[row["Ticker"]] = {
                name: fields[name] for name in
                ("Daily Digest", "Daily Digest AI Status", "News Evidence JSON")
                if name in fields}
    reused = len(updates)

    def save_successes():
        nonlocal checkpoint_error
        if not checkpoint_path:
            return
        successes = {}
        for row in selected:
            fields = updates.get(row["Ticker"], {})
            if not blank(fields.get("Daily Digest")):
                successes[row["Ticker"]] = {
                    "signature": _signature(row, cutoff), "fields": fields}
        try:
            checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = checkpoint_path.with_suffix(checkpoint_path.suffix + ".tmp")
            temporary.write_text(json.dumps({"version": 1, "cutoff": cutoff,
                                            "successes": successes}, indent=2) + "\n")
            temporary.replace(checkpoint_path)
        except OSError as exc:
            checkpoint_error = type(exc).__name__

    key = os.getenv("GEMINI_API_KEY")
    disabled = os.getenv("SCREENER_SKIP_GEMINI", "").lower() in {"1", "true", "yes"}
    status = "ATTEMPTED"
    batch_results = []
    invocations = retry_count = 0
    pending_rows = [row for row in selected if row["Ticker"] not in updates]
    if not pending_rows:
        status = "COMPLETE_FROM_CHECKPOINT"
    elif disabled or not key:
        status = "SKIPPED_BY_REQUEST" if disabled else "GEMINI_API_KEY_MISSING"
        for row in pending_rows:
            updates[row["Ticker"]] = {"Daily Digest AI Status": status}
    elif pending_rows:
        import pandas as pd
        from screener.news_digest import enrich_news_frame

        try:
            budget = min(900.0, max(0.0, float(os.getenv("SCREENER_GEMINI_SECONDS", "480"))))
        except ValueError:
            budget = 480.0
        deadline = time.monotonic() + budget
        permanent_failure = None
        for start in range(0, len(pending_rows), 5):
            batch = pending_rows[start:start + 5]
            pending = batch
            for attempt in range(2):
                if not pending:
                    break
                if permanent_failure or time.monotonic() >= deadline:
                    status = "PARTIAL"
                    for row in pending:
                        updates[row["Ticker"]] = {"Daily Digest AI Status":
                            permanent_failure or "GEMINI_DEFERRED_TIME_BUDGET"}
                    break
                try:
                    invocations += 1
                    enhanced = enrich_news_frame(pd.DataFrame(pending), gemini_key=key,
                                                 now=timestamp(cutoff), lookback_days=lookback_days)
                    received = {}
                    wanted = {row["Ticker"] for row in pending}
                    for row in enhanced.to_dict("records"):
                        symbol = str(row.get("Ticker") or "").strip().upper()
                        if symbol not in wanted or symbol in received:
                            raise ValueError("Unexpected or duplicate digest ticker")
                        result = {"Daily Digest AI Status":
                                  str(row.get("Daily Digest AI Status") or "GEMINI_ERROR_EMPTY_STATUS")}
                        if "News Evidence JSON" in row:
                            result["News Evidence JSON"] = row["News Evidence JSON"]
                        if not blank(row.get("Daily Digest")):
                            result["Daily Digest"] = row["Daily Digest"]
                            result["Daily Digest AI Status"] = "OK"
                        received[symbol] = result
                    for row in pending:
                        symbol = row["Ticker"]
                        updates[symbol] = received.get(symbol, {
                            "Daily Digest AI Status": "GEMINI_ERROR_MISSING_ROW"})
                except Exception as exc:
                    for row in pending:
                        updates[row["Ticker"]] = {"Daily Digest AI Status":
                            "GEMINI_ERROR_ADAPTER_" + type(exc).__name__.upper()}
                # A bad key/model cannot be repaired by repeating every ticker.
                errors = {updates[row["Ticker"]]["Daily Digest AI Status"] for row in pending}
                fatal = sorted(errors & {"GEMINI_ERROR_400", "GEMINI_ERROR_401",
                                         "GEMINI_ERROR_403", "GEMINI_ERROR_404"})
                if fatal:
                    permanent_failure = fatal[0]
                retry = [row for row in pending
                         if blank(updates[row["Ticker"]].get("Daily Digest"))
                         and updates[row["Ticker"]]["Daily Digest AI Status"].startswith("GEMINI_ERROR_")]
                save_successes()
                _write_digest_updates(stage, updates)
                pending = retry if attempt == 0 and not permanent_failure else []
                retry_count += len(pending)
            batch_results.append({"tickers": len(batch), "statuses": {
                row["Ticker"]: updates[row["Ticker"]]["Daily Digest AI Status"] for row in batch}})
    _write_digest_updates(stage, updates)
    save_successes()
    success = sum(not blank(value.get("Daily Digest")) for value in updates.values())
    counts = {}
    for value in updates.values():
        outcome = value.get("Daily Digest AI Status", "")
        counts[outcome] = counts.get(outcome, 0) + 1
    result = {"status": status, "eligible": len(selected),
              "retried_existing": existing, "new_digests": success,
              "newly_generated_digests": success - reused,
              "reused_checkpoint_digests": reused,
              "remaining_digests": len(selected) - success,
              "batch_invocations": invocations, "retried_after_error": retry_count,
              "updated_tickers": list(updates), "statuses": counts,
              "batches": batch_results}
    if checkpoint_path:
        result["checkpoint_path"] = str(checkpoint_path)
    if checkpoint_error:
        result["checkpoint_warning"] = checkpoint_error
    return result


def choose_digest_followup(provider, evidence_path, contract, checkpoint):
    """Select a declared provider; this selection makes no model/API call."""
    if provider not in {"auto", "gemini", "chatgpt", "skip"}:
        raise ValueError("Unknown digest provider")
    if evidence_path and provider in {"gemini", "skip"}:
        raise ValueError("Digest evidence requires the auto or chatgpt provider")
    if provider == "chatgpt" and not evidence_path:
        raise ValueError("ChatGPT digests require a reviewed --digest-evidence file")
    lookback = 7 if contract.get("news_contract_version") == 2 else 4
    if evidence_path:
        from screener.reviewed_digest import reviewed_digest_followup
        return reviewed_digest_followup(evidence_path, run_id=contract["run_id"],
                                        baseline_hashes=contract["baseline_hashes"],
                                        lookback_days=lookback)
    if provider == "skip":
        return lambda stage, cutoff, symbols: {"status": "SKIPPED_BY_REQUEST", "provider": "skip",
                                              "new_digests": 0, "updated_tickers": []}

    def followup(stage, cutoff, symbols):
        result = gemini_followup(stage, cutoff, symbols, checkpoint_path=checkpoint,
                                 lookback_days=lookback)
        result["provider"] = "gemini"
        if result.get("remaining_digests", 0):
            result["next_action"] = ("Prepare a digest template and use ChatGPT to review the saved "
                                     "headline evidence; import it with --digest-evidence. Do not recollect stocks.")
            if provider == "auto" and result["status"] == "GEMINI_API_KEY_MISSING":
                result["status"] = "CHATGPT_DIGEST_EVIDENCE_REQUIRED"
        return result
    return followup


def main():
    parser = argparse.ArgumentParser()
    for name in ("run-directory", "evidence", "research-log", "output"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--digest-provider", choices=("auto", "gemini", "chatgpt", "skip"), default="auto",
                        help="auto prefers reviewed ChatGPT evidence; otherwise uses available Gemini")
    parser.add_argument("--digest-evidence", help="Reviewed ChatGPT digest JSON; no OpenAI API is called")
    parser.add_argument("--digest-template", help="Write a bound review template only, without finalizing or model calls")
    args = parser.parse_args()
    allowed = (ROOT / "outputs/research").resolve()
    for value in (args.run_directory, args.evidence, args.research_log, args.output,
                  args.digest_evidence, args.digest_template):
        if value is None:
            continue
        if not Path(value).resolve().is_relative_to(allowed):
            parser.error("All run paths must stay inside outputs/research")
    contract = json.loads((Path(args.run_directory) / "full_run_status.json").read_text())
    if args.digest_template:
        from screener.reviewed_digest import build_reviewed_digest_template
        target = Path(args.digest_template)
        if target.exists():
            parser.error("Choose a new digest template path to preserve previous review work")
        with tempfile.TemporaryDirectory() as work:
            stage = Path(work)
            for source, output, compatibility in (("extended.csv", "extended_chatgpt_reviewed.csv", False),
                                                   ("screener.csv", "screener_chatgpt_reviewed.csv", True)):
                apply_file(Path(args.run_directory) / source, args.evidence, stage / output,
                           compatibility=compatibility)
            template = build_reviewed_digest_template(
                stage, run_id=contract["run_id"], cutoff=contract["cutoff"],
                baseline_hashes=contract["baseline_hashes"],
                lookback_days=7 if contract.get("news_contract_version") == 2 else 4)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(template, indent=2) + "\n")
        print(json.dumps({"status": "DIGEST_TEMPLATE_SAVED", "path": str(target), "model_calls": 0}))
        return
    checkpoint = Path(args.run_directory) / "chatgpt/gemini_checkpoint.json"

    try:
        followup = choose_digest_followup(args.digest_provider, args.digest_evidence, contract, checkpoint)
    except ValueError as exc:
        parser.error(str(exc))

    result = finalize(args.run_directory, args.evidence, args.research_log, args.output,
                      digest_enricher=followup, continue_on_rejected=True)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
