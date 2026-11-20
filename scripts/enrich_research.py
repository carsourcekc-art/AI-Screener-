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
from screener.news_history import rebucket_news_frame
from screener.research import atomic_frame, merge_useful
from screener.research_runtime import runtime_settings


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
    gpt_enabled = False  # Publisher article research is excluded from this copy.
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
    report["stages"]["web_supplement"] = "SKIPPED_HEADLINES_ONLY"
    from screener.headlines_only import headlines_frame
    frame = headlines_frame(frame)
    report["stages"]["news_processing"] = "HEADLINES_AND_URLS_ONLY"
    save(frame)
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

