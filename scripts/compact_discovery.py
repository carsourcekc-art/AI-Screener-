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
        "completeness": "PROVIDER_QUERY_COMPLETE_REFERENCE_RECALL_UNPROVED",
        "limits": "Yahoo query only supports first-pass filters; float/performance remain later gates. Provider omission cannot be ruled out."})


if __name__ == "__main__":
    main()

