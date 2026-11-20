#!/usr/bin/env python3
"""Capture a bounded research universe and preserve useful partial results."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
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
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "collectors"))
from sec_request_limiter import SecRequestClient
from screener_branch import target_branch
from screener.calendar import latest_completed_session
from screener.collection_supervisor import run_supervised
from screener.compact import (atomic_json, coverage, deterministic_candidate_sample,
    export_frame, finish_stage_report, immutable_csv, recover_discovery)
from screener.research import add_trade_count_fields, add_vwap_fields, atomic_frame, discovery_values, retain_research_rows
from screener.research_runtime import runtime_settings
from screener.market_report import field_guide, render_market_report
from screener.full_run import prepare as prepare_full_run
from screener.news_history import rebucket_news_frame, NEWS_BUCKETS
from screener.run_metrics import save_run_summary
from screener.finviz_backup import LONG_TERM_FIELDS, PREFERRED_FIELDS, SOURCE, enrich_retained_finviz
from screener.share_supply import SHARE_SUPPLY_FIELDS, enrich_share_supply
from screener.digest_runtime import RECEIPT, overlay_digest_fields
from screener.source_cache import source_cache_paths, fresh_source_option
from screener.finviz_export import write_finviz_exports


def source_delivery(output, frame, reference, *, run_id, cutoff, gpt_research, final=False):
    """Save a useful download before optional stages or ChatGPT research."""
    output = Path(output)
    path = output / ("screener.csv" if final else "partial_screener.csv")
    if not final:
        atomic_frame(path, export_frame(frame, reference))
    receipt = {"run_id": run_id, "cutoff": cutoff.isoformat(),
               "kind": "source" if final else "partial_source",
               "csv": path.name, "rows": len(frame),
               "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
               "gpt_research_enabled": gpt_research,
               "deliver_before_gpt_research": True,
               "publication_status": "AWAITING_GITHUB_SAVE_AND_READBACK"}
    if final:
        write_finviz_exports(output, frame, immutable=True)
        receipt["primary_csv"] = "finviz.csv"
        receipt["details_csv"] = "screener_details.csv"
        receipt["display_exports"] = {
            name: {"sha256": hashlib.sha256((output / name).read_bytes()).hexdigest(),
                   "rows": len(frame)}
            for name in ("finviz.csv", "screener_details.csv")}
    atomic_json(output / "source_delivery.json", receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=500)
    parser.add_argument("--bulk-prices", action="store_true", help="Try checked Alpaca batch histories before Yahoo fallbacks")
    parser.add_argument("--fresh-sources", action=argparse.BooleanOptionalAction, default=None,
                        help="Use an empty run cache and news ledger; keep shared API limits")
    parser.add_argument("--gpt-research", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--gemini", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--gemini-request-budget", type=int, default=None)
    args = parser.parse_args()
    if args.fresh_sources is None:
        args.fresh_sources = fresh_source_option(os.getenv('SCREENER_FRESH_SOURCES'))
    if not 1 <= args.target <= 1000:
        parser.error("--target must be between 1 and 1000")
    branch = target_branch()
    session = latest_completed_session().strftime("%Y-%m-%d")
    cutoff = min(pd.Timestamp(session + " 23:59:59", tz="America/New_York"), pd.Timestamp.now(tz="UTC"))
    run_id = os.environ.get("GITHUB_RUN_ID", datetime.now(timezone.utc).strftime("local-%Y%m%dT%H%M%SZ"))
    output = ROOT / "outputs/research" / session / run_id
    work = ROOT / ".cache/research_run" / run_id
    cache, news_ledger, provider_usage = source_cache_paths(ROOT, run_id, args.fresh_sources)
    if args.fresh_sources and cache.exists() and any(cache.iterdir()):
        raise RuntimeError('Fresh source cache already contains data; use a new authorized run ID')
    results = work / "results"
    for path in (output, results, cache):
        path.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    health = {"status": "STARTED", "session": session, "run_id": run_id,
        "run_mode": "RESEARCH_VALIDATION", "target_tickers": args.target,
        "code_commit": os.environ.get("GITHUB_SHA"),
        "code_branch": branch,
        "cutoff": cutoff.isoformat(),
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "retention_policy": "Keep useful incomplete rows and already-returned basic records",
        "account_credits_before_run": "Unknown; earlier usage is not assumed to be zero",
        "automatic_daily_schedule": False}
    health['source_cache'] = {
        'mode': 'FRESH_SOURCES' if args.fresh_sources else 'REUSE_CACHE',
        'data_cache': str(cache.relative_to(ROOT)),
        'news_ledger': str(news_ledger.relative_to(ROOT)),
        'provider_usage_ledger': str(provider_usage.relative_to(ROOT)),
        'prior_market_data_reuse_allowed': not args.fresh_sources,
        'provider_limits_reset': False,
        'scope': 'Local source caches only; external providers may cache their own responses.'}
    def save(status, **extra):
        health.update(status=status, runtime_seconds=round(time.monotonic() - started, 3), **extra)
        atomic_json(output / "health.json", health)
    phase_timings = []
    def record_phase(name, phase_started, status):
        phase_timings.append({"stage": name,
            "duration_seconds": round(time.monotonic() - phase_started, 3),
            "status": status})
        health["phase_timings"] = list(phase_timings)
    if (output / "screener.csv").exists():
        raise RuntimeError("This run already has a saved dataset; refusing to overwrite it")
    settings_path = ROOT / "config/research.json"
    runtime = runtime_settings(json.loads(settings_path.read_text()))
    if args.gpt_research is None and "SCREENER_GPT_RESEARCH_ENABLED" in os.environ:
        value = os.environ["SCREENER_GPT_RESEARCH_ENABLED"].lower()
        if value not in {"0", "1", "false", "true"}:
            parser.error("SCREENER_GPT_RESEARCH_ENABLED must be a boolean")
        args.gpt_research = value in {"1", "true"}
    if args.gemini is None and "SCREENER_SKIP_GEMINI" in os.environ:
        value = os.environ["SCREENER_SKIP_GEMINI"].lower()
        if value not in {"0", "1", "false", "true"}:
            parser.error("SCREENER_SKIP_GEMINI must be a boolean")
        args.gemini = value not in {"1", "true"}
    if args.gemini_request_budget is None and "SCREENER_GEMINI_REQUEST_BUDGET" in os.environ:
        args.gemini_request_budget = int(os.environ["SCREENER_GEMINI_REQUEST_BUDGET"])
    for setting, argument in (("gpt_research_enabled", args.gpt_research),
                              ("gemini_enabled", args.gemini),
                              ("gemini_request_budget", args.gemini_request_budget)):
        if argument is not None:
            runtime[setting] = argument
    runtime = runtime_settings({"research_runtime": runtime})
    health["local_runtime_budgets"] = runtime
    reference = json.loads((ROOT / "docs/reference/research_export_schema.json").read_text())
    discovery_path = work / "discovery.json"
    env = os.environ.copy()
    env["SCREENER_PROVIDER_USAGE_PATH"] = str(provider_usage)
    env["SCREENER_NEWS_LEDGER_PATH"] = str(news_ledger)
    env["SCREENER_SOURCE_CUTOFF"] = cutoff.isoformat()
    env["SCREENER_SOURCE_OUTPUT_DIR"] = str(output)
    env["SCREENER_FINANCIAL_SECONDS"] = str(runtime["financial_seconds"])
    env["SCREENER_GPT_RESEARCH_ENABLED"] = "1" if runtime["gpt_research_enabled"] else "0"
    env["SCREENER_SKIP_GEMINI"] = "0" if runtime["gemini_enabled"] else "1"
    env["SCREENER_GEMINI_REQUEST_BUDGET"] = str(runtime["gemini_request_budget"])
    env["SCREENER_GEMINI_USAGE_PATH"] = str(output / "gemini_request_usage.json")
    env["SCREENER_GEMINI_RUN_ID"] = run_id
    env["SCREENER_STAGE_REPORT_PATH"] = str(output / "stage_timings.json")
    env.update(SCREENER_COLLECTION_MODE="compact", SCREENER_RESEARCH_MODE="1",
        SCREENER_SETTINGS_FILE=str(settings_path), SCREENER_CACHE_DIR=str(cache),
        SCREENER_RESULTS_DIR=str(results), SCREENER_EVIDENCE_DIR=str(work / "evidence"),
        SCREENER_COMPACT_DISCOVERY=str(discovery_path),
        SCREENER_RESEARCH_CHECKPOINT=str(output / "source_checkpoint.csv"),
        SCREENER_COMPACT_TEST_UNIVERSE_LIMIT=str(args.target),
        SCREENER_COMPACT_MAX_CANDIDATES=str(args.target),
        SCREENER_KEYLESS_NEWS_PRIMARY="1", SCREENER_USE_YAHOO_PREFILTER="0")
    env["SCREENER_RESEARCH_NEWS_SECONDS"] = str(runtime["news_seconds"])
    env["SCREENER_RESEARCH_NEWS_REQUESTS"] = str(runtime["news_request_limit"])
    env["SCREENER_RESEARCH_NEWS_SPACING"] = str(runtime["news_min_interval_seconds"])
    env["SCREENER_RESEARCH_NEWSDATA_CAP"] = str(runtime["newsdata_request_cap"])
    env["SCREENER_RESEARCH_ALPACA_NEWS_CAP"] = str(runtime["alpaca_news_request_cap"])
    # Reuse the proven compact cache rather than repeating prior provider work.
    if not args.fresh_sources and not (cache / "seeded.json").exists():
        legacy = ROOT / ".cache/smcolab"
        copied = []
        if legacy.exists():
            for path in legacy.iterdir():
                if path.is_file() and path.suffix in {".pkl", ".gz", ".json"} and not (cache / path.name).exists():
                    shutil.copy2(path, cache / path.name)
                    copied.append(path.name)
        atomic_json(cache / "seeded.json", {"optional_legacy_copy": copied})
    save("DISCOVERY_RUNNING")
    discovery_started = time.monotonic()
    try:
        run_supervised([sys.executable, str(ROOT / "scripts/compact_discovery.py"),
            "--session", session, "--output", str(discovery_path), "--settings", str(settings_path)],
            cwd=work, env=env, deadline_seconds=90, stall_seconds=60, heartbeat_seconds=20,
            progress_prefixes=("Compact discovery:",), checkpoint_file=work / "discovery_supervisor.json")
    except Exception as exc:
        try:
            recovered = recover_discovery(discovery_path, session, exc)
        except (OSError, ValueError, KeyError):
            record_phase("discovery", discovery_started, "FAILED")
            save("FAILED_DISCOVERY", error_type=type(exc).__name__, detail=str(exc)[:300])
            raise exc
        health["discovery_partial"] = True
        print(f"Saved {len(recovered['quotes'])} discovery rows after interruption; coverage is partial", flush=True)
    record_phase("discovery", discovery_started, "PARTIAL" if health.get("discovery_partial") else "COMPLETED")
    record = json.loads(discovery_path.read_text())
    health["discovery_coverage"] = record.get("completeness")
    for sidecar in ("tradingview_snapshot.json.gz", "bulk_discovery_report.json", "shared_data_contract.json"):
        candidate = discovery_path.parent / sidecar
        if candidate.is_file():
            shutil.copy2(candidate, output / sidecar)
    with gzip.open(output / "discovery.json.gz", "wt", encoding="utf-8") as handle:
        json.dump(record, handle)
    basic = discovery_values(record, session)
    selected = deterministic_candidate_sample(basic, args.target)
    # Save all useful inexpensive data before making the slower requests.
    immutable_csv(output / "basic_all.csv", basic)
    immutable_csv(output / "selected_basic.csv", selected)
    source_delivery(output, selected, reference, run_id=run_id, cutoff=cutoff,
                    gpt_research=runtime["gpt_research_enabled"])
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
        bulk_started = time.monotonic()
        try:
            seed, bulk_report = fetch_bulk_prices(selected, session, work / "bulk_prices")
        except Exception as exc:
            seed, bulk_report = None, {"status": "OPTIONAL_PRICE_SOURCE_FAILED",
                                       "error_type": type(exc).__name__}
        record_phase("bulk_prices", bulk_started, str(bulk_report.get("status", "UNKNOWN")))
        atomic_json(output / "bulk_prices.json", bulk_report)
        current_bars = work / "bulk_prices/source_current_bars.json.gz"
        if current_bars.exists():
            shutil.copy2(current_bars, output / current_bars.name)
        health["bulk_price_report"] = bulk_report
        if seed is not None:
            env["SCREENER_RESEARCH_PRICE_SEED"] = str(seed)
        save("COLLECTION_RUNNING")
    collector_error = None
    collector_started = time.monotonic()
    try:
        run_supervised([sys.executable, str(ROOT / "collectors/smcolab_extended.py")],
            cwd=work, env=env, deadline_seconds=runtime["collector_seconds"], stall_seconds=240, heartbeat_seconds=20,
            progress_prefixes=("Compact stage:", "Collection progress:", "News:", "Insiders:",
                "Insider catch-up:", "Saved", "Updated", "Checking", "Stocks proceeding",
                "Market session", "Tested field", "Saving", "Downloading", "Research checkpoint:",
                "Financials:", "Priority APIs:"),
            progress_file=cache / "compact_stage.json", checkpoint_file=work / "collection_supervisor.json")
    except Exception as exc:
        collector_error = {"error_type": type(exc).__name__, "detail": str(exc)[:300]}
        print(f"Collection stopped: {type(exc).__name__}; preserving completed work", flush=True)
    finally:
        record_phase("collector", collector_started,
                     "STOPPED" if collector_error else "COMPLETED")
        finish_stage_report(output / "stage_timings.json",
                            status="INTERRUPTED" if collector_error else "COMPLETED")
    checkpoint = output / "source_checkpoint.csv"
    extended = results / "compact_extended.csv"
    collected = pd.DataFrame()
    # Recovery files are chronological: the final collector export wins over
    # the earlier API-only checkpoint, including final field provenance.
    for path in (output / "financial_apis/priority_checkpoint.csv", checkpoint, extended):
        if path.exists():
            from screener.research import merge_useful
            collected = merge_useful(collected, pd.read_csv(path, low_memory=False))
    retained = retain_research_rows(selected, collected, session)
    if retained.empty:
        save("FAILED_NO_USEFUL_ROWS", collector_error=collector_error)
        raise RuntimeError("No useful research records to save")
    finviz_started = time.monotonic()
    finviz_snapshot = None
    with ThreadPoolExecutor(max_workers=1) as sources:
        sec_started = time.monotonic()
        sec = sources.submit(enrich_share_supply, retained[["Ticker"]], cutoff, output,
                             sec=SecRequestClient(requests), contact=os.getenv("SEC_CONTACT_EMAIL", "").strip())
        try:
            retained, finviz_report = enrich_retained_finviz(retained, session, output, cutoff=cutoff)
            finviz_snapshot = retained.copy()
        except Exception as exc:
            finviz_report = {"status": "OPTIONAL_STAGE_FAILED", "error_type": type(exc).__name__}
            atomic_json(output / "finviz_final_report.json", finviz_report)
        record_phase("finviz_final_selected_rows", finviz_started, finviz_report["status"])
        try:
            sec_fields, sec_report = sec.result()
            for column in retained.columns.intersection(sec_fields.columns):
                retained[column] = sec_fields.pop(column).combine_first(retained[column])
            retained = retained.join(sec_fields)
        except Exception as exc:
            sec_report = {"status": "OPTIONAL_STAGE_FAILED", "error_type": type(exc).__name__}
            atomic_json(output / "sec_share_supply_report.json", sec_report)
        record_phase("sec_share_supply", sec_started, sec_report["status"])
    missing = [field for field in (*LONG_TERM_FIELDS, *SHARE_SUPPLY_FIELDS) if field not in retained]
    retained = pd.concat([retained, pd.DataFrame(index=retained.index, columns=missing)], axis=1)
    atomic_frame(checkpoint, retained)
    source_delivery(output, retained, reference, run_id=run_id, cutoff=cutoff,
                    gpt_research=runtime["gpt_research_enabled"])
    bulk_report_path = output / "bulk_prices.json"
    bulk_report = json.loads(bulk_report_path.read_text()) if bulk_report_path.exists() else {}
    from screener.bulk_prices import recheck_saved_bars
    bulk_report = recheck_saved_bars(retained, output / "source_current_bars.json.gz", bulk_report, session)
    atomic_json(bulk_report_path, bulk_report)
    health["bulk_price_report"] = bulk_report
    accepted_vwap_tickers = [
        item.get("ticker", "") for item in bulk_report.get("accepted", [])
        if isinstance(item, dict)
    ]
    retained = add_vwap_fields(
        retained, output / "source_current_bars.json.gz",
        accepted_vwap_tickers, session,
    )
    retained = add_trade_count_fields(
        retained, output / "source_current_bars.json.gz", accepted_vwap_tickers, session,
    )
    # Optional web, market and digest work runs under its own watchdog. Every
    # completed phase saves a working copy; old immutable runs are never edited.
    extras_input, extras_output = results / "extras_input.csv", results / "enhanced.csv"
    atomic_frame(extras_input, retained)
    extras_started = time.monotonic()
    try:
        run_supervised([sys.executable, str(ROOT / "scripts/enrich_research.py"),
            "--input", str(extras_input), "--output", str(extras_output),
            "--destination", str(output), "--cache", str(cache / "web_supplement"),
            "--session", session, "--cutoff", cutoff.isoformat(), "--settings", str(settings_path)],
            cwd=ROOT, env=env, deadline_seconds=runtime["extras_seconds"], stall_seconds=240,
            heartbeat_seconds=20, progress_prefixes=("Research extras:",),
            checkpoint_file=results / "extras_supervisor.json")
        health["extras_completed"] = True
        record_phase("extras", extras_started, "COMPLETED")
    except Exception as exc:
        health["extras_completed"] = False
        health["extras_error"] = type(exc).__name__
        record_phase("extras", extras_started, "STOPPED")
    enhanced = None
    if extras_output.exists():
        from screener.research import merge_useful
        enhanced = pd.read_csv(extras_output, low_memory=False)
        retained = merge_useful(retained, enhanced)
    # Every stage uses the same saved cutoff. An extras/checkpoint merge must
    # not restore an old headline to the primary recent-news field.
    retained = rebucket_news_frame(retained, cutoff)
    if enhanced is not None and (output / RECEIPT).is_file():
        retained = overlay_digest_fields(retained, enhanced, cutoff)
    # Preserve the selected Finviz values through the optional extras merge.
    if finviz_snapshot is not None and "Ticker" in retained and "Ticker" in finviz_snapshot:
        saved = finviz_snapshot.set_index("Ticker")
        for field in PREFERRED_FIELDS:
            source_column = field + " Source"
            if field not in saved or source_column not in saved:
                continue
            columns = [column for column in saved if column == field or column.startswith(field + " ")]
            for index, ticker in retained["Ticker"].items():
                if ticker not in saved.index or saved.at[ticker, source_column] != SOURCE:
                    continue
                for column in columns:
                    retained.at[index, column] = saved.at[ticker, column]
    lifetime_fields = [
        "All-Time High", "All-Time Low", "All-Time High Date", "All-Time Low Date",
        "All-Time High/Low Period", "All-Time High/Low Source",
        "From All-Time High %", "From All-Time Low %",
    ]
    # Preserve rolling range provenance with its real five year horizon.
    for old, new in {
        "All-Time High Date": "5-Year High Date",
        "All-Time Low Date": "5-Year Low Date",
        "All-Time High/Low Period": "5-Year High/Low Period",
        "All-Time High/Low Source": "5-Year High/Low Source",
    }.items():
        if old in retained and new not in retained:
            retained[new] = retained[old]
    retained = retained.drop(columns=lifetime_fields, errors="ignore")
    field_guide(retained).to_csv(output / "field_guide.csv", index=False)
    if not (output / "market_report.md").exists():
        (output / "market_report.md").write_text(render_market_report(retained, {}, session))
    for report_name in ("keyless_news_report.json", "news_stage_progress.json", "keyed_news_discovery_report.json",
                        "keyed_news_discovery_partial.json", "rolling_news_v1.json"):
        source_report = cache / report_name
        if source_report.exists() and (report_name == "rolling_news_v1.json" or
                source_report.stat().st_mtime >= datetime.fromisoformat(health["started_utc"]).timestamp()):
            shutil.copy2(source_report, output / report_name)
    durable_ledger = news_ledger
    if durable_ledger.exists():
        shutil.copy2(durable_ledger, output / "rolling_news_v1.json")
    from screener.news_history import news_slot
    slot_columns = [news_slot(bucket, number)["title"] for bucket in NEWS_BUCKETS for number in range(1, 5)]
    health["saved_headline_slots"] = sum(
        int((retained.get(name, pd.Series(index=retained.index, dtype=object)).fillna("")
             .astype(str).str.strip().ne("")).sum()) for name in slot_columns)
    partial_archive = output / "keyed_news_discovery_partial.json"
    health["api_receipt_records_this_run"] = (
        len(json.loads(partial_archive.read_text()).get("api_records", []))
        if partial_archive.exists() else None)
    health["digest_status_counts"] = retained.get("Daily Digest AI Status", pd.Series(dtype=object)).value_counts(dropna=False).to_dict()
    quote_fields = ("Price", "Volume", "Open", "High", "Low", "Prev Close", "Change")
    price_counts = {name: int(pd.to_numeric(retained.get(name, pd.Series(dtype=float)), errors="coerce").notna().sum())
                    for name in quote_fields}
    quality = {"run_id": run_id, "rows": len(retained), "selected_rows": len(selected),
               "quote_field_counts": price_counts,
               "discovery_coverage": health.get("discovery_coverage"),
               "status": "COMPLETE_WITH_GAPS" if not health.get("discovery_partial") and len(retained) == len(selected) and all(
                   count == len(selected) for count in price_counts.values()) else "PARTIAL",
               "note": "Optional blanks remain saved; complete quote coverage is checked separately from job success."}
    atomic_json(output / "source_quality.json", quality)
    exported = export_frame(retained, reference)
    immutable_csv(output / "extended.csv", retained)
    immutable_csv(output / "screener.csv", exported)
    source_delivery(output, retained, reference, run_id=run_id, cutoff=cutoff,
                    gpt_research=runtime["gpt_research_enabled"], final=True)
    for filename in ("research_checkpoint.json", "compact_collection_report.json", "compact_preselection_exclusions.json"):
        if (results / filename).exists():
            shutil.copy2(results / filename, output / filename)
    report = json.loads((results / "compact_collection_report.json").read_text()) if (results / "compact_collection_report.json").exists() else {}
    save("PARTIAL", row_count=len(retained), exported_columns=len(exported.columns),
        saved_basic_rows=len(basic), coverage=coverage(exported),
        vwap_values=int(retained["VWAP Distance %"].notna().sum()),
        vwap_status_counts=retained["VWAP Status"].value_counts(dropna=False).to_dict(),
        collector_completed=collector_error is None and extended.exists() and not health.get("discovery_partial"),
        collector_error=collector_error, collection=report,
        end_to_end_status=("AWAITING_CHATGPT_RESEARCH" if runtime["gpt_research_enabled"]
                           else "AWAITING_GITHUB_SAVE_AND_DELIVERY"),
        missing_columns=[col for col, count in coverage(exported).items() if count == 0],
        limits=["Missing optional fields retained as blank; rows are not removed for completeness",
                "Stable sample of a provider-filtered universe; not every listed stock",
                "Source coverage, repeated-session reliability and all-field accuracy remain unproven",
                "Long-horizon backtests require dated records and later outcomes that do not exist yet"])
    save_run_summary(output, health)
    contract = prepare_full_run(output, cutoff.isoformat())
    contract["execution_options"] = {key: runtime[key] for key in
        ("gpt_research_enabled", "gemini_enabled", "gemini_request_budget")}
    contract["source_delivery"] = "source_delivery.json"
    if not runtime["gpt_research_enabled"]:
        contract["status"] = "SOURCE_SAVED_GPT_DISABLED"
        contract["required_phases"] = ["github_sources_and_apis", "github_save_and_readback"]
    atomic_json(output / "full_run_status.json", contract)
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in output.iterdir() if p.is_file() and p.name not in
                {"manifest.json", "gemini_request_usage.json"}}
    atomic_json(output / "manifest.json", manifest)
    for name, digest in manifest.items():
        if hashlib.sha256((output / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError("Saved research file digest mismatch")
    if set(pd.read_csv(output / "selected_basic.csv")["Ticker"]) - set(pd.read_csv(output / "extended.csv")["Ticker"]):
        raise RuntimeError("A selected ticker was lost during saving")
    print(f"Saved research CSV: {session}; {len(retained)} stocks; {len(basic)} basic records archived; collector completed={health['collector_completed']}", flush=True)
    print("Source CSV saved. Deliver it before any requested ChatGPT research; read source_delivery.json", flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write("\n## Source CSV saved\n\n"
                          "Deliver the source CSV before any requested ChatGPT research.\n\n"
                          + ("ChatGPT research is enabled.\n" if runtime["gpt_research_enabled"]
                             else "ChatGPT research is disabled by request.\n")
                          + "Use this run's source_delivery.json and full_run_status.json.\n")


if __name__ == "__main__":
    main()
