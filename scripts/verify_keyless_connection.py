#!/usr/bin/env python3
"""Bounded real-source connection pilot; never writes production snapshots."""
import argparse
import ast
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
import pandas as pd

from collectors.keyless_fields import checkpoint, enrich_keyless_news
from collectors.news_ledger import verify_article
from collectors.news_sources import publication_time
from collectors.insider_catchup import run_insider_catchup
from collectors.insider_access import InsiderDocumentCache, InsiderDocumentRequestLimit
from collectors.insider_amendments import reconcile_verified_history
from collectors.sec_request_limiter import SecRequestClient
from screener.source_runtime import BoundedHttpClient


def collector_functions():
    names = {"fetch_insider_data", "_form4_raw_document", "_form4_xml_root",
             "_parse_form4_transactions", "_xml_value", "_filter_form4_transactions_by_date",
             "_summarize_form4_transactions"}
    tree = ast.parse((ROOT / "collectors/smcolab_extended.py").read_text())
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    return ast.Module(body=functions, type_ignores=[])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "diagnostics/fixtures/keyless_candidates_2026-10-12.json"))
    ap.add_argument("--output", default=str(ROOT / "outputs/keyless-connection/report.json"))
    ap.add_argument("--cache", default=str(ROOT / ".cache/keyless-connection"))
    ap.add_argument("--seed-cache")
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--news-seconds", type=int, default=180)
    ap.add_argument("--sec-seconds", type=int, default=120)
    ap.add_argument("--controls")
    ap.add_argument("--require-access", action="store_true")
    ap.add_argument("--resume-from", help="Repeat only insiders at the prior diagnostic cutoff")
    args = ap.parse_args()
    if not 1 <= args.limit <= 300 or not 1 <= args.news_seconds <= 480 or not 1 <= args.sec_seconds <= 300:
        ap.error("Pilot limits outside bounded allowance")
    started = time.monotonic()
    cutoff = datetime.now(timezone.utc)
    previous = json.loads(Path(args.resume_from).read_text()) if args.resume_from else None
    if previous:
        cutoff = datetime.fromisoformat(previous["snapshot_cutoff"])
    source = json.loads(Path(args.input).read_text())
    companies = source["companies"]
    important = ["GRC", "NGVT", "JOE", "VIR", "STGW", "UNFI"]
    by_symbol = {r["Ticker"]: r for r in companies}
    sample = [by_symbol[s] for s in important if s in by_symbol][:args.limit]
    remaining = [r for r in companies if r not in sample]
    slots = args.limit-len(sample)
    if slots:
        sample += [remaining[round(i*(len(remaining)-1)/max(1,slots-1))] for i in range(slots)]
    frame = pd.DataFrame(sample).replace({"": None})
    frame["Yahoo Ticker"] = frame["Ticker"]
    frame["Current Filter Match"] = True
    cache = Path(args.cache); cache.mkdir(parents=True, exist_ok=True)
    if args.seed_cache:
        dest = cache / "insider_form4_documents"
        if not dest.exists():
            shutil.copytree(args.seed_cache, dest)
    report = {"scope": "isolated current-source diagnostic; archived candidate membership, never a new historical snapshot",
              "snapshot_cutoff": cutoff.isoformat(), "input_source_session": source.get("source_session"),
              "news_sample": [{"ticker": r["Ticker"], "company": r["Company"],
                    "website": r.get("Company Website", "")} for r in sample],
              "warm_seed_used": bool(args.seed_cache)}
    checkpoint(args.output, report)
    keywords = {"Offering/Dilution Flag": (["offering", "dilution", "warrant", "private placement"], "Offering/Dilution"),
                "FDA/Clinical Flag": (["fda", "clinical trial"], "FDA/Clinical")}
    if previous:
        report["news"] = previous["news"]
        summary = previous["news"]["summary"]
        report["news_reused_without_new_requests"] = True
        report["cache_continuation"] = True
        report["warm_seed_used"] = previous.get("warm_seed_used", False)
    else:
        connected, summary = enrich_keyless_news(frame, cache_dir=cache, cutoff=cutoff,
                      keyword_groups=keywords, stage_seconds=args.news_seconds, request_limit=300)
        columns = ["Ticker", "News Title", "News URL", "News Published At", "News Keyless Status", "News Coverage Scope", "News Keyless Pending"]
        report["news"] = {"summary": summary, "rows": json.loads(connected[columns].to_json(orient="records"))}
    checkpoint(args.output, report)
    # Known publisher controls test extraction only, separately from discovery.
    if args.controls and not previous:
        client = BoundedHttpClient(request_limit=10, deadline_seconds=60, min_interval_seconds=.2)
        controls = json.loads(Path(args.controls).read_text())
        outcomes = []
        for row in controls[:5]:
            try:
                response = client.get(row["url"], timeout=8, allow_redirects=True)
                response.raise_for_status()
                story, reason = verify_article(response.content, response.url, row["ticker"], row["company"])
                stamp = story["content"]["pubDate"] if story else None
                original = publication_time(stamp) if stamp else None
                outcomes.append({"ticker": row["ticker"], "url": row["url"], "story": story, "reason": reason,
                                 "is_stale_control": row.get("stale", False), "original_date": stamp,
                                 "eligible_in_window": bool(original and cutoff-timedelta(days=4) <= original <= cutoff)})
            except Exception as exc:
                outcomes.append({"ticker": row["ticker"], "url": row["url"], "error": type(exc).__name__})
        report["known_publisher_extraction_controls"] = outcomes
        report["control_http"] = client.report()
        checkpoint(args.output, report)
    contact = os.environ.get("SEC_CONTACT_EMAIL", "").strip()
    if not contact or "@" not in contact:
        report["insider"] = {"status": "not_configured", "reason": "SEC contact identity required"}
        checkpoint(args.output, report)
        print("SEC test not configured: missing declared contact", flush=True)
        if args.require_access:
            raise SystemExit(2)
        return
    transport = BoundedHttpClient(request_limit=160, deadline_seconds=args.sec_seconds+100,
                                 min_interval_seconds=.18, max_body_bytes=5_000_000)
    http = SecRequestClient(transport)
    headers = {"User-Agent": "AI-Screener connection validation/1.0 ("+contact+")"}
    try:
        response = http.get("https://www.sec.gov/files/company_tickers.json", timeout=8, headers=headers)
        response.raise_for_status()
        mapping = {v["ticker"]: {"SEC CIK": v["cik_str"]} for v in response.json().values()}
        symbols = [s for s in ["GRC", "NGVT", "ADX", "ATII", "FCEL", "STGW", "VIR", "LYTS"] if s in by_symbol]
        history = run_insider_catchup(symbols, mapping, http=http, headers=headers, snapshot_cutoff=cutoff,
                    cache_dir=cache, deadline=time.monotonic()+args.sec_seconds, max_requests=100,
                    progress=lambda r: print(f"Insiders: {r['symbol']}: {r.get('available',0)}/{r.get('required',0)} saved", flush=True))
        report["insider_catchup"] = history
        checkpoint(args.output, report)
        target_date = cutoff.astimezone(__import__('zoneinfo').ZoneInfo("America/New_York")).date().isoformat()
        env = {"np": np, "pd": pd, "re": re, "ET": ET, "time": time, "requests": http,
               "_SEC_HTTP": http, "INSIDER_STAGE_DEADLINE": time.monotonic()+75,
               "safe_number": lambda x: pd.to_numeric(x, errors="coerce"), "output_symbol": lambda x: x.replace("-", "."),
               "SEC_TICKER_MAP": mapping, "SEC_HEADERS": headers, "TARGET_DATE_STR": target_date,
               "SOURCE_SNAPSHOT_CUTOFF": cutoff, "CACHE_DIR": cache,
               "INSIDER_LOOKBACK_DAYS": 180, "INSIDER_MAX_FORM4_FILINGS": 20,
               "_insider_document_cache": InsiderDocumentCache(cache),
               "InsiderDocumentRequestLimit": InsiderDocumentRequestLimit,
               "_insider_amendment_resolver": reconcile_verified_history}
        exec(compile(collector_functions(), "<actual connected insider collector>", "exec"), env)
        aggregates = []
        for symbol in symbols:
            # Leave archived ownership inputs out: current percentage accuracy
            # must not be claimed from a two-day-old diagnostic reference.
            row = env["fetch_insider_data"](symbol)
            aggregates.append(json.loads(pd.Series(row).to_json()))
            report["insider_aggregates"] = aggregates
            checkpoint(args.output, report)
        report["insider_http"] = transport.report()
    except Exception as exc:
        report["insider_error"] = type(exc).__name__
        report["insider_http"] = transport.report()
    report["elapsed_seconds"] = round(time.monotonic()-started,3)
    checkpoint(args.output, report)
    print("Connected source test saved", flush=True)
    if args.require_access and (summary["http"]["completed"] == 0 or report.get("insider_error") or not report.get("insider_catchup")):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
