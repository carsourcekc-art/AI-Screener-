"""Durable contract for source collection followed by ChatGPT research.

This module makes no network or model calls. The reusable conversation prompt
owns web/plugin research, GitHub publication and remote read-back verification.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import re
import tempfile

from .chatgpt_supplement import (apply_file, timestamp, NEWS_FIELDS, NEWS_CONTRACT_KEYS,
                                 news_contract_metadata, validate_news_contract)
from .news_history import NEWS_BUCKETS
from .digest_runtime import LEGACY_FIELDS, digest_provenance
from .research_quality import assess_research_quality, plugin_tested, source_health

FIELDS = (*NEWS_FIELDS, "Earnings Date", "Revenue Surprise %",
          "EPS Growth This Year", "LT Debt/Equity")
TERMINAL = {"verified", "checked_no_relevant_result", "source_error",
            "unsupported_definition", "not_applicable"}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def blank(value):
    return value is None or not str(value).strip()


def counts(columns, rows):
    return {name: sum(not blank(row.get(name)) for row in rows) for name in columns}


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def prepare(run_directory, cutoff, *, coverage_policy_version=2, news_contract_version=2):
    """Save the entire missing-field queue after the immutable source CSVs exist."""
    root = Path(run_directory)
    if type(coverage_policy_version) is not int or coverage_policy_version not in {1, 2}:
        raise ValueError("Unsupported required research coverage policy")
    news_metadata = news_contract_metadata(cutoff, news_contract_version)
    hashes = {name: digest(root / name) for name in ("extended.csv", "screener.csv")}
    marker = root / "full_run_status.json"
    if marker.exists():
        previous = json.loads(marker.read_text())
        if previous["baseline_hashes"] != hashes or previous["cutoff"] != cutoff:
            raise ValueError("Existing full-run contract does not match baseline")
        return previous
    columns, rows = read_csv(root / "extended.csv")
    symbols = [row.get("Ticker") for row in rows]
    if not rows or not all(symbols) or len(set(symbols)) != len(symbols):
        raise ValueError("Source tickers must be unique and nonblank")
    short_symbols = [row.get("Ticker") for row in read_csv(root / "screener.csv")[1]]
    if symbols != short_symbols:
        raise ValueError("Full and short exports must have the same ticker order")
    queue = []
    fields = FIELDS if news_contract_version == 2 else tuple(name for name in FIELDS if name not in NEWS_FIELDS[1:])
    for row in rows:
        missing = [name for name in fields if blank(row.get(name))]
        if missing:
            queue.append({"ticker": row["Ticker"], "company": row.get("Company", ""),
                          "missing_fields": missing})
    evidence = {"cutoff": cutoff, **news_metadata,
                "baseline_sha256": hashes["extended.csv"],
                "compatibility_baseline_sha256": hashes["screener.csv"], "items": []}
    write_json(root / "chatgpt_work_queue.json",
               {"baseline_hashes": hashes, "cutoff": cutoff, **news_metadata, "rows": queue,
                "required_research_coverage_policy": coverage_policy_version,
                "field_counts_after_sources": counts(columns, rows),
                "batch_size": 20, "pilot_limit": None})
    write_json(root / "chatgpt_evidence_template.json", evidence)
    result = {"version": 1, "run_id": root.name, "status": "AWAITING_CHATGPT_RESEARCH",
              "complete": False, "cutoff": cutoff, **news_metadata, "baseline_hashes": hashes,
              "required_research_coverage_policy": coverage_policy_version,
              "rows": len(rows), "queued_tickers": len(queue),
              "queued_fields": sum(len(row["missing_fields"]) for row in queue),
              "required_phases": ["github_sources_and_apis", "chatgpt_web_and_plugins",
                                  "reviewed_import", "github_save_and_readback"],
              "start_prompt": "docs/RUN_FULL_SCREENER.txt",
              "procedure": "docs/FULL_RUN_PROCEDURE.md",
              "note": "A successful GitHub source job is not a completed combined run."}
    write_json(marker, result)
    return result


def _preserved(source, output, report, digest_tickers=(), *, production_digests=False):
    old_columns, before = read_csv(source)
    _, after = read_csv(output)
    if [row["Ticker"] for row in before] != [row["Ticker"] for row in after]:
        raise ValueError("Ticker rows/order changed")
    changed = {item["ticker"] for item in report["applied"]} | set(digest_tickers)
    news = {item["ticker"] for item in report["applied"] if item["field"] == "News Title"}
    earnings = {item["ticker"] for item in report["applied"] if item["field"] == "Earnings Date"}
    news_metadata = {"News URL", "News Published At", "News Published Date", "News Publication Precision",
                     "News Time", "News Age (Hours)", "News Status", "News Coverage Scope", "News Source Method",
                     "News Publication Cutoff UTC", "News Enriched At UTC", "News Keyless Pending",
                     "Daily Digest AI Status", "News Count Basis", "News Count Lookback", "News Count 24H",
                     "News Evidence JSON", "Daily Digest Method"}
    news_metadata.update({"News Date", "News Days Old"})
    weekly_metadata = {bucket["title"]: {bucket[key] for key in ("date", "days", "url", "published", "status")}
                       for bucket in NEWS_BUCKETS[1:]}
    weekly_applied = {(item["ticker"], item["field"]) for item in report["applied"] if item["field"] in NEWS_FIELDS[1:]}
    for old, new in zip(before, after):
        for field in old_columns:
            if old["Ticker"] in digest_tickers:
                prefix = next((f"Digest {week}w" for week in range(1, 5)
                               if field == f"Digest {week}w" or field.startswith(f"Digest {week}w ")), None)
                if production_digests and (prefix or field in LEGACY_FIELDS):
                    if prefix == field and not blank(old.get(prefix)):
                        exact_saved = (not blank(old.get(prefix + " Cutoff"))
                            and not blank(old.get(prefix + " Evidence JSON"))
                            and old.get(prefix + " Cutoff") == new.get(prefix + " Cutoff")
                            and old.get(prefix + " Evidence JSON") == new.get(prefix + " Evidence JSON")
                            and digest_provenance(old.get(prefix + " Method"), old.get(prefix + " Provider")))
                        if exact_saved and old.get(prefix) != new.get(prefix):
                            raise ValueError("A digest bound to unchanged evidence was replaced: " + prefix)
                    continue
                # The explicit legacy Gemini path keeps its historical contract.
                if prefix and field != prefix:
                    continue
                if prefix and old.get(prefix + " Method") != "gemini_headline_digest":
                    continue
                if (field == "Daily Digest" and old.get("Daily Digest Method") != "gemini_headline_digest"
                        and new.get("Daily Digest Method") == "gemini_headline_digest"):
                    continue
            if (old["Ticker"] in digest_tickers and field == "Daily Digest"
                    and old.get("Daily Digest Method") == "headline_roundup_fallback"
                    and new.get("Daily Digest AI Status") in {"OK", "SOURCE_SUMMARY", "CHATGPT_REVIEWED_HEADLINE_ONLY"}):
                continue
            if old["Ticker"] in changed and field in {"Populated Field Count", "ChatGPT Supplement Cutoff", "ChatGPT Supplement Evidence ID"}:
                continue
            if old["Ticker"] in digest_tickers and field in {"Daily Digest AI Status", "News Evidence JSON", "Daily Digest Method", "Daily Digest Provider"}:
                continue
            if old["Ticker"] in news and field in news_metadata:
                continue
            if any((old["Ticker"], title) in weekly_applied and field in metadata
                   for title, metadata in weekly_metadata.items()):
                continue
            if old["Ticker"] in earnings and field.startswith("Earnings Date "):
                continue
            if not blank(old.get(field)) and old[field] != new.get(field):
                raise ValueError("An existing value changed: " + field)


def finalize(run_directory, evidence_path, research_log_path, output_directory, *, digest_enricher=None, continue_on_rejected=False):
    """Create new reviewed CSVs and a completion report; never overwrite a source."""
    root, destination = Path(run_directory), Path(output_directory)
    if destination.exists():
        raise ValueError("Choose a new output directory")
    contract = json.loads((root / "full_run_status.json").read_text())
    for name, sha in contract["baseline_hashes"].items():
        if digest(root / name) != sha:
            raise ValueError("Baseline hash changed")
    queue = json.loads((root / "chatgpt_work_queue.json").read_text())
    if queue["baseline_hashes"] != contract["baseline_hashes"]:
        raise ValueError("Work queue baseline mismatch")
    evidence = json.loads(Path(evidence_path).read_text())
    if evidence["cutoff"] != contract["cutoff"]:
        raise ValueError("Evidence cutoff does not match run")
    validate_news_contract(evidence, historical_four_days=True)
    template = json.loads((root / "chatgpt_evidence_template.json").read_text())
    for key in ("cutoff", "news_window_start", *NEWS_CONTRACT_KEYS):
        if evidence.get(key) != template.get(key):
            raise ValueError("Evidence window does not match run")
    if contract.get("news_contract_version") == 2:
        for key in ("news_window_start", *NEWS_CONTRACT_KEYS):
            if contract.get(key) != evidence.get(key) or queue.get(key) != evidence.get(key):
                raise ValueError("Weekly news contract metadata changed")
    log = json.loads(Path(research_log_path).read_text())
    if log.get("run_id") != contract["run_id"] or log.get("baseline_sha256") != contract["baseline_hashes"]["extended.csv"]:
        raise ValueError("Research log is not for this run")
    required = {(row["ticker"], field) for row in queue["rows"] for field in row["missing_fields"]}
    attempts = {}
    for entry in log.get("attempts", []):
        pair = (entry["ticker"], entry["field"])
        if pair not in required or pair in attempts:
            raise ValueError("Unknown or duplicate research work item")
        if entry.get("checked_at_utc") is not None:
            timestamp(entry["checked_at_utc"])
        elif entry.get("observation_time_status") == "unknown_historical" and entry.get("saved_at_utc"):
            timestamp(entry["saved_at_utc"])  # Save time is not a claimed observation time.
        elif entry["outcome"] in TERMINAL and not entry.get("audit_requires_retry"):
            raise ValueError("Terminal research attempt needs a real observation time")
        if entry["outcome"] in TERMINAL and not (entry.get("sources_checked") or entry.get("queries") or entry.get("reason")):
            raise ValueError("Research attempt needs an audit trail")
        attempts[pair] = entry
    required_policy = max(contract.get("required_research_coverage_policy", 1),
                          queue.get("required_research_coverage_policy", 1))
    quality = assess_research_quality(log, required_policy)
    quality_pending = {(item["ticker"], item["field"]) for item in quality["pending_fields"]}
    def pending_work():
        return sorted(pair for pair in required if pair not in attempts
                      or attempts[pair]["outcome"] not in TERMINAL
                      or (attempts[pair]["outcome"] == "source_error"
                          and attempts[pair].get("retry_after_repair_completed") is not True)
                      or attempts[pair].get("audit_requires_retry") is True
                      or attempts[pair].get("retry_required") is True
                      or pair in quality_pending)
    pending = pending_work()
    plugins = log.get("plugin_checks", [])
    for check in plugins:
        if type(check.get("calls")) is not int or check["calls"] < 0 or not check.get("name") or not check.get("status"):
            raise ValueError("Plugin check needs a name, status and actual call count")
    plugins_tested = plugin_tested(log, quality)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        stage = Path(work) / "reviewed"
        stage.mkdir()
        full = apply_file(root / "extended.csv", evidence_path, stage / "extended_chatgpt_reviewed.csv")
        short = apply_file(root / "screener.csv", evidence_path, stage / "screener_chatgpt_reviewed.csv", compatibility=True)
        digest_result = {"status": "NOT_REQUESTED"}
        if digest_enricher is not None:
            news_symbols = {item["ticker"] for item in full["applied"] if item["field"] == "News Title"}
            # A failed optional summarizer must not discard accepted research.
            # Roll back partial adapter writes before continuing to save.
            backups = {name: (stage / name).read_bytes() for name in
                       ("extended_chatgpt_reviewed.csv", "screener_chatgpt_reviewed.csv")}
            try:
                digest_result = digest_enricher(stage, contract["cutoff"], news_symbols)
            except Exception as exc:
                for name, data in backups.items():
                    (stage / name).write_bytes(data)
                digest_result = {"status": "GEMINI_FOLLOWUP_FAILED",
                                 "error_type": type(exc).__name__,
                                 "new_digests": 0, "continued_without_gemini": True}
            for name, report in (("extended_chatgpt_reviewed.csv", full), ("screener_chatgpt_reviewed.csv", short)):
                report["output_sha256"] = digest(stage / name)
                report["output_columns"] = len(read_csv(stage / name)[0])
                write_json((stage / name).with_suffix(".report.json"), report)
        applied = {(item["ticker"], item["field"]) for item in full["applied"]}
        for pair, entry in attempts.items():
            if entry["outcome"] == "verified" and pair not in applied:
                if not continue_on_rejected:
                    raise ValueError("Verified research item did not pass reviewed import")
                entry["previous_outcome"] = "verified"
                entry["outcome"] = "source_error"
                if not entry.get("retry_after_repair_completed"):
                    entry["retry_required"] = True
                entry["reason"] = (entry.get("reason", "") +
                    "; evidence was rejected by importer and flagged; remaining run continued").strip("; ")
        digest_tickers = digest_result.get("updated_tickers", [])
        production_digests = digest_result.get("provider") == "production"
        _preserved(root / "extended.csv", stage / "extended_chatgpt_reviewed.csv", full, digest_tickers,
                   production_digests=production_digests)
        _preserved(root / "screener.csv", stage / "screener_chatgpt_reviewed.csv", short, digest_tickers,
                   production_digests=production_digests)
        with (stage / "field_coverage.csv").open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["Export", "Exact field title", "After sources", "After ChatGPT", "Total rows"])
            for original, updated in (("extended.csv", "extended_chatgpt_reviewed.csv"),
                                      ("screener.csv", "screener_chatgpt_reviewed.csv")):
                columns, before = read_csv(root / original)
                new_columns, after = read_csv(stage / updated)
                a, b = counts(columns, before), counts(new_columns, after)
                for name in new_columns:
                    writer.writerow([original, name, a.get(name, 0), b[name], len(after)])
        write_json(stage / "approved_evidence.json", evidence)
        write_json(stage / "research_log.json", log)
        health = source_health(log, full["applied"], evidence.get("items", []),
                               required_policy_version=required_policy)
        write_json(stage / "source_health.json", health)
        pending = pending_work()
        pending_pairs = set(pending)
        not_researched = sorted(required - attempts.keys())
        searched_no_result = sorted(pair for pair, entry in attempts.items()
                                    if entry["outcome"] == "checked_no_relevant_result"
                                    and pair not in pending_pairs)
        outcome_counts, outcome_counts_by_field = {}, {}
        for pair in sorted(required):
            if pair not in attempts:
                label = "not_researched"
            elif pair in pending_pairs:
                label = "pending_review_or_retry"
            elif attempts[pair]["outcome"] == "checked_no_relevant_result":
                label = "searched_no_result"
            else:
                label = attempts[pair]["outcome"]
            outcome_counts[label] = outcome_counts.get(label, 0) + 1
            field_counts = outcome_counts_by_field.setdefault(pair[1], {})
            field_counts[label] = field_counts.get(label, 0) + 1
        research_complete = not pending and plugins_tested and (continue_on_rejected or not full["rejected"])
        historical_unknown = sum(entry.get("observation_time_status") == "unknown_historical"
                                 for entry in attempts.values())
        priority_fields = FIELDS if evidence.get("news_contract_version") == 2 else tuple(field for field in FIELDS if field not in NEWS_FIELDS[1:])
        result = {"version": 1, "run_id": contract["run_id"], "complete": False,
                  **{key: evidence[key] for key in ("cutoff", "news_window_start", *NEWS_CONTRACT_KEYS) if key in evidence},
                  "status": "READY_TO_SAVE" if research_complete else "PARTIAL_CHATGPT_RESEARCH",
                  "research_complete": research_complete, "baseline_hashes": contract["baseline_hashes"],
                  "rows": full["rows_after"], "news_added": full["news_added"],
                  "current_news_added": full["current_news_added"],
                  "news_added_by_period": full["news_added_by_period"],
                  "earnings_dates_added": full["earnings_dates_added"], "fields_added": full["fields_added"],
                  "pending_fields": pending, "plugin_stage_tested": plugins_tested,
                  "not_researched_fields": not_researched,
                  "searched_no_result_fields": searched_no_result,
                  "research_outcome_counts": outcome_counts,
                  "research_outcome_counts_by_field": outcome_counts_by_field,
                  "plugin_checks": plugins, "rejected_evidence": full["rejected"],
                  "warnings": (([str(len(full["rejected"])) + " evidence item(s) rejected and flagged; valid rows retained"] if full["rejected"] else [])
                               + ([str(historical_unknown) + " historical attempts have unknown observation times; saved times are not check times and per-call receipts were unavailable"] if historical_unknown else [])
                               + health["warnings"]),
                  "historical_observation_times_unknown": historical_unknown,
                  "coverage_policy_version": quality["policy_version"],
                  "required_research_coverage_policy": quality["policy_version"],
                  "research_quality_pending_fields": quality["pending_fields"],
                  "source_health": {name: health[name] for name in (
                      "measured_source_checks", "malformed_source_checks", "accepted_field_additions",
                      "accepted_news_additions", "actions", "statuses")},
                  "digest_followup": digest_result,
                  "remaining_priority_gaps": sum(blank(row.get(field)) for row in read_csv(stage / "extended_chatgpt_reviewed.csv")[1] for field in priority_fields),
                  "remaining_gaps": sum(blank(row.get(field)) for row in read_csv(stage / "extended_chatgpt_reviewed.csv")[1] for field in read_csv(root / "extended.csv")[0]),
                  "publication": "Commit all these files, fetch them at that commit, verify the manifest, then save the completion receipt."}
        write_json(stage / "retry_queue.json", {
            "run_id": contract["run_id"], "cutoff": contract["cutoff"],
            "baseline_hashes": contract["baseline_hashes"],
            "pending_fields": pending,
            "policy": "Retry after a relevant repair once; keep useful outputs and report exhausted source failures as gaps."})
        # Reviewed additions and digests must also reach the user-facing view.
        import pandas as pd
        from .finviz_export import write_finviz_exports
        write_finviz_exports(stage, pd.read_csv(stage / "extended_chatgpt_reviewed.csv",
                                              low_memory=False), immutable=True)
        result["primary_csv"] = "finviz.csv"
        result["details_csv"] = "screener_details.csv"
        write_json(stage / "full_run_status.json", result)
        write_json(stage / "manifest.json", {p.name: digest(p) for p in stage.iterdir() if p.is_file()})
        stage.rename(destination)
    return result


def verify_saved(downloaded_directory, commit, *, required_policy_version=None):
    """Verify a folder fetched at a pinned GitHub commit before making a receipt.

    The caller must actually fetch the files from GitHub. This function performs
    no remote calls and cannot itself attest where its input folder came from.
    """
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("A pinned GitHub commit SHA is required")
    root = Path(downloaded_directory)
    manifest = json.loads((root / "manifest.json").read_text())
    required = {"full_run_status.json", "extended_chatgpt_reviewed.csv",
                "screener_chatgpt_reviewed.csv", "approved_evidence.json",
                "research_log.json", "field_coverage.csv"}
    if not required.issubset(manifest):
        raise ValueError("Saved output manifest is incomplete")
    for name, expected in manifest.items():
        if Path(name).name != name or digest(root / name) != expected:
            raise ValueError("Saved output manifest mismatch")
    status = json.loads((root / "full_run_status.json").read_text())
    evidence = json.loads((root / "approved_evidence.json").read_text())
    validate_news_contract(evidence, historical_four_days=True)
    if status.get("news_contract_version") == 2 or evidence.get("news_contract_version") == 2:
        if any(status.get(key) != evidence.get(key) for key in ("cutoff", "news_window_start", *NEWS_CONTRACT_KEYS)):
            raise ValueError("Saved weekly news contract metadata mismatch")
    log = json.loads((root / "research_log.json").read_text())
    required_policy = max(required_policy_version or 1,
                          status.get("required_research_coverage_policy", 1),
                          status.get("coverage_policy_version", 1))
    quality = assess_research_quality(log, required_policy)
    if quality["strict"]:
        if "source_health.json" not in manifest:
            raise ValueError("Version-two research needs a saved source health report")
        if status["research_complete"] and quality["pending_fields"]:
            raise ValueError("Claimed completion does not pass research quality checks")
        if status["research_complete"] and not plugin_tested(log, quality):
            raise ValueError("Claimed completion needs an actual plugin receipt")
    complete = status["research_complete"]
    return dict(status, complete=complete,
                required_research_coverage_policy=quality["policy_version"],
                plugin_stage_tested=plugin_tested(log, quality),
                status=("COMPLETE_WITH_GAPS" if status["remaining_gaps"] else "COMPLETE") if complete else "PARTIAL_CHATGPT_RESEARCH",
                saved_commit=commit, remotely_fetched_files_verified=True)

