#!/usr/bin/env python3
"""Fresh lightweight source discovery. Parent enforces a 90-second process cap."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from screener.compact import atomic_json, build_first_pass_query, consistent_quotes
from screener.profiles import load_settings
from screener.yahoo_requests import PacedYahooClient


def main():
    import yfinance as yf
    from yfinance import EquityQuery as Q
    p = argparse.ArgumentParser()
    p.add_argument("--session", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--settings", default=str(ROOT / "config/compact.json"))
    args = p.parse_args()
    settings = load_settings(args.settings)
    client = PacedYahooClient(yf, settings["request_policy"])
    profile = settings["profiles"]["current"]
    from screener.bulk_snapshot import (collect_snapshot, discovery_record,
        save_snapshot, shared_data_contract)
    sidecar = Path(args.output).parent
    atomic_json(sidecar / "shared_data_contract.json", shared_data_contract(settings))
    bulk_attempt = None
    if settings.get("discovery_provider") == "tradingview":
        scanner = None
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("screener_field_transport",
                ROOT / "collectors/field_enrichment.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            scanner = module.TestedEnrichment(args.session,
                datetime.now(timezone.utc).isoformat(), sidecar / "snapshot_cache",
                sidecar / "snapshot_evidence", budget_seconds=20)
            snapshot = collect_snapshot(scanner, module.TV_COLUMNS)
            save_snapshot(sidecar / "tradingview_snapshot.json.gz", snapshot)
            record = discovery_record(snapshot, profile, args.session)
            atomic_json(args.output, record)
            atomic_json(sidecar / "bulk_discovery_report.json", {
                "status": "COMPLETE", "provider": "TradingView", "requests": snapshot["requests"],
                "raw_rows": snapshot["reported_total"], "selected_rows": len(record["quotes"]),
                "fallback_used": False, "source_dates": snapshot["source_dates"]})
            print(f"Compact discovery: {len(record['quotes'])} filtered quotes from TradingView snapshot", flush=True)
            return
        except Exception as exc:
            # This optional source must not block the established discovery path.
            bulk_attempt = {"status": "YAHOO_FALLBACK", "provider": "TradingView",
                "requests": getattr(scanner, "snapshot_request_count", 0),
                "error_type": type(exc).__name__, "fallback_used": True}
            atomic_json(sidecar / "bulk_discovery_report.json", bulk_attempt)
    # Float, relative volume, and performance remain later data-backed gates.
    query = build_first_pass_query(Q, profile)
    quotes = consistent_quotes(client.screen, query, args.output)
    paging = json.loads(Path(args.output).read_text())
    atomic_json(args.output, {"status": "COMPLETE", "session": args.session,
        "collected_utc": datetime.now(timezone.utc).isoformat(),
        "source": "Yahoo EquityQuery; current profile exchanges, market cap, price, and average volume",
        "reported_total": paging["reported_total"], "unique_quote_count": len(quotes),
        "initial_reported_total": paging["initial_reported_total"],
        "one_row_drift": paging["one_row_drift"], "duplicates_skipped": paging["duplicates_skipped"],
        "quotes": quotes, "request_report": client.gate.report(),
        "optional_bulk_attempt": bulk_attempt,
        "completeness": ("LIVE_PAGING_DRIFT_COVERAGE_UNPROVED" if paging["one_row_drift"]
                         else "PROVIDER_QUERY_COMPLETE_REFERENCE_RECALL_UNPROVED"),
        "limits": "Yahoo query only supports first-pass filters; float/performance remain later gates. Provider omission cannot be ruled out."})


if __name__ == "__main__":
    main()

