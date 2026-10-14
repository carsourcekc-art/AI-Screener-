#!/usr/bin/env python3
"""Fresh lightweight source discovery. Parent enforces a 90-second process cap."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from screener.compact import atomic_json, consistent_quotes
from screener.profiles import load_settings
from screener.yahoo_requests import PacedYahooClient


def main():
    import yfinance as yf
    from yfinance import EquityQuery as Q
    p = argparse.ArgumentParser()
    p.add_argument("--session", required=True)
    p.add_argument("--output", required=True)
    args = p.parse_args()
    settings = load_settings(ROOT / "config/compact.json")
    client = PacedYahooClient(yf, settings["request_policy"])
    # Deliberately wider than final cuts. No performance/float cuts from stale
    # or incompatible metadata, no sector restrictions, no static ticker cap.
    query = Q("and", [Q("eq", ["region", "us"]),
        Q("is-in", ["exchange", "NMS", "NGM", "NCM", "NYQ"]),
        Q("gte", ["intradaymarketcap", 50_000_000]),
        Q("lte", ["intradaymarketcap", 20_000_000_000]),
        Q("gt", ["intradayprice", 1]), Q("gt", ["avgdailyvol3m", 50_000])])
    quotes = consistent_quotes(client.screen, query, args.output)
    atomic_json(args.output, {"status": "COMPLETE", "session": args.session,
        "collected_utc": datetime.now(timezone.utc).isoformat(),
        "source": "Yahoo EquityQuery; Nasdaq+NYSE; widened numeric prefilter",
        "reported_total": len(quotes), "quotes": quotes, "request_report": client.gate.report(),
        "completeness": "PROVIDER_QUERY_COMPLETE_REFERENCE_RECALL_UNPROVED",
        "limits": "Provider omitted metadata/membership cannot be proven complete without aligned comparison."})


if __name__ == "__main__":
    main()
