#!/usr/bin/env python3
"""Optional additions operate on a copy and checkpoint outside the collector."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
from screener.compact import atomic_json
from screener.market_report import fetch_benchmarks, add_sector_strength, render_market_report, field_guide
from screener.news_digest import enrich_news_frame
from screener.research import atomic_frame
from screener.research_runtime import runtime_settings
from screener.web_supplement import supplement


def enrich(frame, *, session, cutoff, destination, cache_dir, settings,
           on_checkpoint=None, benchmark_fetcher=None, web_enricher=None, digest_enricher=None):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    def save(value):
        if on_checkpoint:
            on_checkpoint(value)
    def log(message):
        print("Research extras: " + message, flush=True)
    report = {"session": session, "cutoff": cutoff.isoformat(), "stages": {}}
    changes, headlines = {}, []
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
        log("market data unavailable; keeping screener rows")
    try:
        if os.environ.get("SCREENER_API_ONLY") == "1":
            raise RuntimeError("GPT_SUPPLEMENT_DISABLED_FOR_API_TEST")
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
        log("web supplement unavailable; continuing to Gemini")
    try:
        if os.environ.get("SCREENER_API_ONLY") == "1":
            raise RuntimeError("MODEL_DIGEST_DISABLED_FOR_API_TEST")
        frame = (digest_enricher or enrich_news_frame)(
            frame, gemini_key=os.getenv("GEMINI_API_KEY"), now=cutoff)
        report["stages"]["gemini"] = frame["Daily Digest AI Status"].value_counts(dropna=False).to_dict()
        save(frame)
        log("Gemini digest results and status saved")
    except Exception as exc:
        report["stages"]["gemini"] = type(exc).__name__
        log("Gemini unavailable; keeping verified headlines")
    frame["Populated Field Count"] = frame.drop(columns=["Populated Field Count"], errors="ignore").notna().sum(axis=1)
    (destination / "market_report.md").write_text(render_market_report(frame, changes, session, headlines))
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

