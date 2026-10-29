#!/usr/bin/env python3
"""Capture a bounded research universe and preserve useful partial results."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
from screener.calendar import latest_completed_session
from screener.collection_supervisor import run_supervised
from screener.compact import atomic_json, coverage, deterministic_candidate_sample, export_frame, immutable_csv
from screener.research import add_vwap_fields, atomic_frame, discovery_values, retain_research_rows
from screener.research_runtime import runtime_settings
from screener.market_report import field_guide, render_market_report
from screener.full_run import prepare as prepare_full_run
from screener.news_history import rebucket_news_frame


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=500)
    parser.add_argument("--bulk-prices", action="store_true", help="Try checked Alpaca batch histories before Yahoo fallbacks")
    args = parser.parse_args()
    if not 1 <= args.target <= 1000:
        parser.error("--target must be between 1 and 1000")
    session = latest_completed_session().strftime("%Y-%m-%d")
    run_id = os.environ.get("GITHUB_RUN_ID", datetime.now(timezone.utc).strftime("local-%Y%m%dT%H%M%SZ"))
    output = ROOT / "outputs/research" / session / run_id
    work = ROOT / ".cache/research_run" / run_id
    cache = ROOT / ".cache/compact"
    results = work / "results"
    for path in (output, results, cache):
        path.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    health = {"status": "STARTED", "session": session, "run_id": run_id,
        "run_mode": "RESEARCH_VALIDATION", "target_tickers": args.target,
        "code_commit": os.environ.get("GITHUB_SHA"),
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "retention_policy": "Keep useful incomplete rows and already-returned basic records",
        "account_credits_before_run": "Unknown; earlier usage is not assumed to be zero",
        "automatic_daily_schedule": False}
    def save(status, **extra):
        health.update(status=status, runtime_seconds=round(time.monotonic() - started, 3), **extra)
        atomic_json(output / "health.json", health)
    if (output / "screener.csv").exists():
        raise RuntimeError("This run already has a saved dataset; refusing to overwrite it")
    settings_path = Path(os.environ.get("SCREENER_RESEARCH_SETTINGS", str(ROOT / "config/research.json"))).resolve()
    runtime = runtime_settings(json.loads(settings_path.read_text()))
    health["local_runtime_budgets"] = runtime
    discovery_path = work / "discovery.json"
    env = os.environ.copy()
    env["SCREENER_PROVIDER_USAGE_PATH"] = str(ROOT / "state/news_api_usage.json")
    env["SCREENER_NEWS_LEDGER_PATH"] = os.environ.get("SCREENER_NEWS_LEDGER_PATH", str(ROOT / "state/rolling_news_v1.json"))
    env.update(SCREENER_COLLECTION_MODE="compact", SCREENER_RESEARCH_MODE="1",
        SCREENER_SETTINGS_FILE=str(settings_path), SCREENER_CACHE_DIR=str(cache),
        SCREENER_RESULTS_DIR=str(results), SCREENER_EVIDENCE_DIR=str(work / "evidence"),
        SCREENER_COMPACT_DISCOVERY=str(discovery_path),
        SCREENER_RESEARCH_CHECKPOINT=str(results / "research_checkpoint.csv"),
        SCREENER_COMPACT_TEST_UNIVERSE_LIMIT=str(args.target),
        SCREENER_COMPACT_MAX_CANDIDATES=str(args.target),
        SCREENER_KEYLESS_NEWS_PRIMARY="1", SCREENER_USE_YAHOO_PREFILTER="0")
    env["SCREENER_RESEARCH_NEWS_SECONDS"] = str(runtime["news_seconds"])
    env["SCREENER_RESEARCH_NEWS_REQUESTS"] = str(runtime["news_request_limit"])
    env["SCREENER_RESEARCH_NEWS_SPACING"] = str(runtime["news_min_interval_seconds"])
    env["SCREENER_RESEARCH_NEWSDATA_CAP"] = str(runtime["newsdata_request_cap"])
    env["SCREENER_RESEARCH_ALPACA_NEWS_CAP"] = str(runtime["alpaca_news_request_cap"])
    # Reuse the proven compact cache rather than repeating prior provider work.
    if not (cache / "seeded.json").exists():
        legacy = ROOT / ".cache/smcolab"
        copied = []
        if legacy.exists():
            for path in legacy.iterdir():
                if path.is_file() and path.suffix in {".pkl", ".gz", ".json"} and not (cache / path.name).exists():
                    shutil.copy2(path, cache / path.name)
                    copied.append(path.name)
        atomic_json(cache / "seeded.json", {"optional_legacy_copy": copied})
    save("DISCOVERY_RUNNING")
    try:
        run_supervised([sys.executable, str(ROOT / "scripts/compact_discovery.py"),
            "--session", session, "--output", str(discovery_path), "--settings", str(settings_path)],
            cwd=work, env=env, deadline_seconds=90, stall_seconds=60, heartbeat_seconds=20,
            progress_prefixes=("Compact discovery:",), checkpoint_file=work / "discovery_supervisor.json")
    except Exception as exc:
        save("FAILED_DISCOVERY", error_type=type(exc).__name__, detail=str(exc)[:300])
        raise
    record = json.loads(discovery_path.read_text())
    with gzip.open(output / "discovery.json.gz", "wt", encoding="utf-8") as handle:
        json.dump(record, handle)
    basic = discovery_values(record, session)
    selected = deterministic_candidate_sample(basic, args.target)
    # Save all useful inexpensive data before making the slower requests.
    immutable_csv(output / "basic_all.csv", basic)
    immutable_csv(output / "selected_basic.csv", selected)
    atomic_json(output / "selection.json", {
        "source_rows": len(basic), "selected_rows": len(selected), "target": args.target,
        "method": "Stable SHA-256 ticker sample, independent of current winners/losers",
        "settings": json.loads(settings_path.read_text()),
        "note": "All basic source rows are preserved; the sample limits new per-ticker work, not saved data."})
    print(f"Saved all {len(basic)} basic source rows; collecting further data for {len(selected)} stocks", flush=True)
    save("COLLECTION_RUNNING", discovered_rows=len(basic), selected_rows=len(selected),
         discovery_requests=record.get("request_report"))
    if args.bulk_prices:
        from screener.bulk_prices import fetch_bulk_prices
        seed, bulk_report = fetch_bulk_prices(selected, session, work / "bulk_prices")
        atomic_json(output / "bulk_prices.json", bulk_report)
        current_bars = work / "bulk_prices/source_current_bars.json.gz"
        if current_bars.exists():
            shutil.copy2(current_bars, output / current_bars.name)
        health["bulk_price_report"] = bulk_report
        if seed is not None:
            env["SCREENER_RESEARCH_PRICE_SEED"] = str(seed)
        save("COLLECTION_RUNNING")
    collector_error = None
    try:
        run_supervised([sys.executable, str(ROOT / "collectors/smcolab_extended.py")],
            cwd=work, env=env, deadline_seconds=runtime["collector_seconds"], stall_seconds=240, heartbeat_seconds=20,
            progress_prefixes=("Compact stage:", "Collection progress:", "News:", "Insiders:",
                "Insider catch-up:", "Saved", "Updated", "Checking", "Stocks proceeding",
                "Market session", "Tested field", "Saving", "Downloading", "Research checkpoint:"),
            progress_file=cache / "compact_stage.json", checkpoint_file=work / "collection_supervisor.json")
    except Exception as exc:
        collector_error = {"error_type": type(exc).__name__, "detail": str(exc)[:300]}
        print(f"Collection stopped: {type(exc).__name__}; preserving completed work", flush=True)
    checkpoint = results / "research_checkpoint.csv"
    extended = results / "compact_extended.csv"
    collected = pd.DataFrame()
    for path in (checkpoint, extended):
        if path.exists():
            from screener.research import merge_useful
            collected = merge_useful(collected, pd.read_csv(path, low_memory=False))
    retained = retain_research_rows(selected, collected, session)
    if retained.empty:
        save("FAILED_NO_USEFUL_ROWS", collector_error=collector_error)
        raise RuntimeError("No useful research records to save")
    bulk_report_path = output / "bulk_prices.json"
    bulk_report = json.loads(bulk_report_path.read_text()) if bulk_report_path.exists() else {}
    accepted_vwap_tickers = [
        item.get("ticker", "") for item in bulk_report.get("accepted", [])
        if isinstance(item, dict)
    ]
    retained = add_vwap_fields(
        retained, output / "source_current_bars.json.gz",
        accepted_vwap_tickers, session,
    )
    if os.environ.get("SCREENER_API_PRIORITY") == "1":
        from collectors.priority_financials import PriorityFinancials
        immutable_csv(output / "before_priority_apis.csv", retained)
        api_env = os.environ.copy()
        api_env["SCREENER_PROVIDER_USAGE_PATH"] = env["SCREENER_PROVIDER_USAGE_PATH"]
        retained, api_report = PriorityFinancials(output / "priority_apis", env=api_env).apply(
            retained, session, output / "source_current_bars.json.gz")
        health["priority_api_fills"] = api_report.get("filled_fields", 0)
        health["priority_api_requests"] = len(api_report["requests"])
    # Optional web, market and Gemini work runs under its own watchdog. Every
    # completed phase saves a working copy; old immutable runs are never edited.
    extras_input, extras_output = results / "extras_input.csv", results / "enhanced.csv"
    atomic_frame(extras_input, retained)
    cutoff = min(pd.Timestamp(session + " 23:59:59", tz="America/New_York"), pd.Timestamp.now(tz="UTC"))
    try:
        run_supervised([sys.executable, str(ROOT / "scripts/enrich_research.py"),
            "--input", str(extras_input), "--output", str(extras_output),
            "--destination", str(output), "--cache", str(cache / "web_supplement"),
            "--session", session, "--cutoff", cutoff.isoformat(), "--settings", str(settings_path)],
            cwd=ROOT, env=env, deadline_seconds=runtime["extras_seconds"], stall_seconds=240,
            heartbeat_seconds=20, progress_prefixes=("Research extras:",),
            checkpoint_file=results / "extras_supervisor.json")
        health["extras_completed"] = True
    except Exception as exc:
        health["extras_completed"] = False
        health["extras_error"] = type(exc).__name__
    if extras_output.exists():
        from screener.research import merge_useful
        retained = merge_useful(retained, pd.read_csv(extras_output, low_memory=False))
    # Every stage uses the same saved cutoff. An extras/checkpoint merge must
    # not restore an old headline to the primary recent-news field.
    retained = rebucket_news_frame(retained, cutoff)
    lifetime_fields = [
        "All-Time High", "All-Time Low", "All-Time High Date", "All-Time Low Date",
        "All-Time High/Low Period", "All-Time High/Low Source",
        "From All-Time High %", "From All-Time Low %",
    ]
    retained = retained.drop(columns=lifetime_fields, errors="ignore")
    field_guide(retained).to_csv(output / "field_guide.csv", index=False)
    if not (output / "market_report.md").exists():
        (output / "market_report.md").write_text(render_market_report(retained, {}, session))
    for report_name in ("keyless_news_report.json", "news_stage_progress.json", "keyed_news_discovery_report.json"):
        if (cache / report_name).exists():
            shutil.copy2(cache / report_name, output / report_name)
    health["digest_status_counts"] = retained.get("Daily Digest AI Status", pd.Series(dtype=object)).value_counts(dropna=False).to_dict()
    reference = json.loads((ROOT / "docs/reference/research_export_schema.json").read_text())
    exported = export_frame(retained, reference)
    immutable_csv(output / "extended.csv", retained)
    if os.environ.get("SCREENER_API_PRIORITY") == "1":
        from screener.news_history import NEWS_BUCKETS
        for bucket in NEWS_BUCKETS:
            for name in (bucket["url"], bucket["published"], bucket["status"]):
                if name in retained: exported[name] = retained[name].values
    immutable_csv(output / "screener.csv", exported)
    for filename in ("research_checkpoint.json", "compact_collection_report.json", "compact_preselection_exclusions.json"):
        if (results / filename).exists():
            shutil.copy2(results / filename, output / filename)
    report = json.loads((results / "compact_collection_report.json").read_text()) if (results / "compact_collection_report.json").exists() else {}
    save("PARTIAL", row_count=len(retained), exported_columns=len(exported.columns),
        saved_basic_rows=len(basic), coverage=coverage(exported),
        vwap_values=int(retained["VWAP Distance %"].notna().sum()),
        vwap_status_counts=retained["VWAP Status"].value_counts(dropna=False).to_dict(),
        collector_completed=collector_error is None and extended.exists(),
        collector_error=collector_error, collection=report,
        end_to_end_status="AWAITING_CHATGPT_RESEARCH",
        missing_columns=[col for col, count in coverage(exported).items() if count == 0],
        limits=["Missing optional fields retained as blank; rows are not removed for completeness",
                "Stable sample of a provider-filtered universe; not every listed stock",
                "Source coverage, repeated-session reliability and all-field accuracy remain unproven",
                "Long-horizon backtests require dated records and later outcomes that do not exist yet"])
    if os.environ.get("SCREENER_API_ONLY") == "1":
        save("COMPLETE_SOURCE_TEST_WITH_GAPS" if health["collector_completed"] else "PARTIAL_SOURCE_TEST",
             end_to_end_status="API_SOURCE_TEST_ONLY", gpt_research_calls=0, model_digest_calls=0)
    else:
        prepare_full_run(output, cutoff.isoformat())
    if os.environ.get("SCREENER_API_PRIORITY") == "1":
        evidence = work / "evidence"
        if evidence.exists(): shutil.copytree(evidence, output / "source_evidence", dirs_exist_ok=True)
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in output.iterdir() if p.is_file() and p.name != "manifest.json"}
    atomic_json(output / "manifest.json", manifest)
    for name, digest in manifest.items():
        if hashlib.sha256((output / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError("Saved research file digest mismatch")
    if set(pd.read_csv(output / "selected_basic.csv")["Ticker"]) - set(pd.read_csv(output / "extended.csv")["Ticker"]):
        raise RuntimeError("A selected ticker was lost during saving")
    print(f"Saved research CSV: {session}; {len(retained)} stocks; {len(basic)} basic records archived; collector completed={health['collector_completed']}", flush=True)
    print("Source stage saved. Full run awaits required ChatGPT web/plugin research and GitHub save; read docs/RUN_FULL_SCREENER.txt", flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write("\n## Source stage saved; combined run still incomplete\n\n"
                          "Required next step: ChatGPT web/plugin research, reviewed import, "
                          "and final GitHub save/read-back.\n\n"
                          "Use docs/RUN_FULL_SCREENER.txt and this run's full_run_status.json.\n")


if __name__ == "__main__":
    main()


