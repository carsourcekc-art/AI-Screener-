#!/usr/bin/env python3
"""Optional additions operate on a copy and checkpoint outside the collector."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import time

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
from screener.compact import atomic_json
from screener.market_report import fetch_benchmarks, add_sector_strength, render_market_report, write_market_reports, field_guide
from screener.market_news import collect_market_news
from screener.digest_budget import GeminiRequestBudget
from screener.digest_runtime import RECEIPT, quota_directory, state_directory
from screener.news_history import rebucket_news_frame
from screener.research import atomic_frame, merge_useful
from screener.research_runtime import runtime_settings
from screener.web_supplement import supplement


def enrich(frame, *, session, cutoff, destination, cache_dir, settings,
           on_checkpoint=None, benchmark_fetcher=None, web_enricher=None, digest_enricher=None,
           news_enricher=None, market_news_collector=None):
    started = time.monotonic()
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    saved_frame = None
    def save(value):
        nonlocal saved_frame
        saved_frame = value.copy(deep=True)
        if on_checkpoint:
            on_checkpoint(value)
    def log(message):
        print("Research extras: " + message, flush=True)
    def env_bool(name, default):
        value = os.getenv(name)
        return default if value is None else value.strip().lower() not in {"0", "false", "no", "off"}
    gpt_enabled = env_bool("SCREENER_GPT_RESEARCH_ENABLED", settings.get("gpt_research_enabled", True))
    digests_enabled = env_bool("SCREENER_SKIP_GEMINI", not settings.get("gemini_enabled", True)) is False
    report = {"session": session, "cutoff": cutoff.isoformat(), "stages": {}}
    changes, headlines = {}, []
    # Retained discovery-only rows may never enter the price-history collector.
    # Give only unvisited rows a bounded source-news attempt before digests.
    try:
        blank = lambda values: values.fillna("").astype(str).str.strip().eq("")
        unvisited = (blank(frame["News Keyless Status"]) & blank(frame["News Title"])) if "News Keyless Status" in frame else pd.Series(False, index=frame.index)
        if unvisited.any():
            if news_enricher is None:
                from collectors.keyless_fields import enrich_keyless_news
                news_enricher = enrich_keyless_news
            pending = frame.loc[unvisited].head(25).copy()
            visited, news_report = news_enricher(
                pending, cache_dir=destination / "unvisited_source_news", cutoff=cutoff,
                keyword_groups={}, include_all_rows=True,
                stage_seconds=120, max_elapsed_seconds=90, request_limit=60,
                min_interval_seconds=.5,
                provider_request_caps={"alpaca": 1, "finnhub": 3, "marketaux": 1,
                    "gnews": 2, "newsdata": 1, "parallel": 2, "tavily": 2, "linkup": 2},
                on_checkpoint=lambda value: save(merge_useful(frame, value)),
            )
            frame = merge_useful(frame, visited)
            report["stages"]["unvisited_source_news"] = news_report
            save(frame)
            log("source news attempt saved for rows without price history")
        else:
            report["stages"]["unvisited_source_news"] = "NO_UNVISITED_ROWS"
    except Exception as exc:
        report["stages"]["unvisited_source_news"] = type(exc).__name__
        log("source news catch up stopped; keeping saved rows")
    try:
        changes, market = (benchmark_fetcher or fetch_benchmarks)(session, destination)
        frame = add_sector_strength(frame, changes)
        atomic_json(destination / "market_data.json", market)
        report["stages"]["market"] = market.get("status", "UNKNOWN")
        (destination / "market_report.md").write_text(render_market_report(frame, changes, session))
        save(frame)
        log("market prices and sector comparisons saved")
    except Exception as exc:
        report["stages"]["market"] = type(exc).__name__
        atomic_json(destination / "market_data.json", {"session": session,
                    "status": "UNAVAILABLE", "error": type(exc).__name__, "changes": {}})
        log("market data unavailable; keeping screener rows")
    try:
        if not gpt_enabled:
            report["stages"]["web_supplement"] = "SKIPPED_BY_REQUEST"
            log("web supplement skipped by request; continuing to news digests")
        else:
            frame, web = (web_enricher or supplement)(
                frame, cutoff, destination, cache_dir,
                max_tickers=settings["web_max_tickers"], model=settings["web_model"],
                candidates_path=os.getenv("SCREENER_PLUGIN_NEWS_CANDIDATES"),
                progress=print, on_checkpoint=save,
            )
            headlines = web.get("market_headlines", [])
            report["stages"]["web_supplement"] = web.get("status")
            save(frame)
            log("web/plugin source review saved")
    except Exception as exc:
        report["stages"]["web_supplement"] = type(exc).__name__
        log("web supplement skipped or unavailable; continuing to news digests")
    try:
        if not digests_enabled:
            # Disabled means cached prose must not be delivered as a digest.
            for column in frame:
                if ("digest" in column.lower() and not column.endswith(" AI Status")) or (
                        column.startswith("News") and " Summary" in column):
                    frame[column] = ""
            frame["Daily Digest AI Status"] = frame.get("Daily Digest AI Status", "")
            missing_digest = frame.get("Daily Digest", pd.Series("", index=frame.index)).fillna("").astype(str).str.strip().eq("")
            frame.loc[missing_digest, "Daily Digest AI Status"] = "SKIPPED_BY_REQUEST"
            for week in range(1, 5):
                prefix = f"Digest {week}w"
                missing = frame.get(prefix, pd.Series("", index=frame.index)).fillna("").astype(str).str.strip().eq("")
                frame.loc[missing, prefix + " AI Status"] = "SKIPPED_BY_REQUEST"
        else:
            limit = int(os.getenv("SCREENER_GEMINI_REQUEST_BUDGET",
                                  str(settings.get("gemini_request_budget", 16))))
            if digest_enricher is not None:
                frame = digest_enricher(frame, now=cutoff, on_checkpoint=save,
                                        max_requests=limit)
            else:
                from screener.digest_dispatch import enrich_production_digests

                # Finish news normalization before binding a digest to its evidence.
                frame = rebucket_news_frame(frame, cutoff)
                run_id = os.getenv("SCREENER_GEMINI_RUN_ID") or destination.name
                budget_path = os.getenv("SCREENER_GEMINI_USAGE_PATH") or destination / "gemini_request_usage.json"
                budget = GeminiRequestBudget(budget_path, limit, run_id, cutoff.isoformat())
                remaining = settings.get("extras_seconds", 900) - (time.monotonic() - started)

                def checkpoint(value):
                    receipt = value.attrs.get("production_digest_receipt")
                    if isinstance(receipt, dict):
                        atomic_json(destination / RECEIPT, receipt)
                    save(value)
                    log("news digest checkpoint saved")

                frame = enrich_production_digests(
                    frame, now=cutoff, ledger_root=state_directory(ROOT), run_id=run_id,
                    quota_root=quota_directory(ROOT),
                    max_gemini_requests=limit, gemini_budget=budget,
                    deadline_seconds=max(0, min(780, remaining - 60)),
                    on_checkpoint=checkpoint,
                )
                checkpoint(frame)
        report["stages"]["gemini"] = frame["Daily Digest AI Status"].value_counts(dropna=False).to_dict()
        report["stages"]["gemini_by_bucket"] = {
            f"{week}w": frame.get(f"Digest {week}w AI Status", pd.Series(dtype=object)).value_counts(dropna=False).to_dict()
            for week in range(1, 5)}
        report["gemini_accounting"] = {
            "bucket_outcomes": frame.attrs.get("gemini_bucket_outcomes", {}),
            "requests": frame.attrs.get("gemini_request_count", 0),
            "batches": frame.attrs.get("gemini_batch_reports", []),
            "ticker_outcomes": frame.attrs.get("gemini_ticker_outcomes", {}),
        }
        report["stages"]["digests"] = report["stages"]["gemini"]
        report["stages"]["digests_by_bucket"] = report["stages"]["gemini_by_bucket"]
        report["production_digest_receipt"] = frame.attrs.get("production_digest_receipt", {})
        save(frame)
        log("news digest results and status saved")
    except Exception as exc:
        report["stages"]["digests"] = type(exc).__name__
        report["stages"]["gemini"] = type(exc).__name__
        log("digest stage stopped; keeping saved rows")
        # A later extras stage must not overwrite the latest digest checkpoint.
        if isinstance(saved_frame, pd.DataFrame):
            frame = saved_frame
    frame["Populated Field Count"] = frame.drop(columns=["Populated Field Count"], errors="ignore").notna().sum(axis=1)
    try:
        market_headlines, market_news = (market_news_collector or collect_market_news)(
            frame, session=session, cutoff=cutoff, destination=destination, cache_dir=cache_dir)
        headlines = market_headlines + list(headlines)
        report["stages"]["market_news"] = market_news.get("status", "UNKNOWN")
        atomic_json(destination / "market_news.json", market_news)
    except Exception as exc:
        market_news = {"session": session, "cutoff": cutoff.isoformat(), "status": "UNAVAILABLE",
                       "coverage": "Broad market news unavailable; saved ticker/web evidence only, if present.",
                       "error": type(exc).__name__, "stories": list(headlines)}
        from screener.market_news import saved_ticker_stories
        headlines = saved_ticker_stories(frame) + list(headlines)
        market_news["stories"] = headlines
        report["stages"]["market_news"] = "UNAVAILABLE"
        atomic_json(destination / "market_news.json", market_news)
    write_market_reports(frame, changes, session, cutoff=cutoff, destination=destination,
                         headlines=headlines, news_report=market_news)
    field_guide(frame).to_csv(destination / "field_guide.csv", index=False)
    atomic_json(destination / "extras_report.json", report)
    save(frame)
    return frame, report


def main():
    parser = argparse.ArgumentParser()
    for name in ("input", "output", "destination", "cache", "session", "cutoff", "settings"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    settings = runtime_settings(json.loads(Path(args.settings).read_text()))
    frame = pd.read_csv(args.input, low_memory=False)
    cutoff = datetime.fromisoformat(args.cutoff)
    if cutoff.tzinfo is None:
        raise ValueError("News cutoff needs a timezone")
    enrich(frame, session=args.session, cutoff=cutoff, destination=args.destination,
           cache_dir=args.cache, settings=settings,
           on_checkpoint=lambda value: atomic_frame(args.output, value))


if __name__ == "__main__":
    main()
