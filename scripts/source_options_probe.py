#!/usr/bin/env python3
"""One bounded request per source option; never a per-ticker credit test."""
from datetime import datetime, timezone
import argparse
import gzip
import json
import os
from pathlib import Path
import time

import requests


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.output)
    root.mkdir(parents=True, exist_ok=True)
    rows = []

    def probe(name, url, *, payload=None, params=None):
        start = time.monotonic()
        row = {"source": name, "url": url, "requests": 1}
        try:
            response = requests.request("POST" if payload is not None else "GET", url,
                json=payload, params=params, timeout=12,
                headers={"User-Agent": "AI-Screener/1.0", "Accept": "application/json,text/plain"})
            row["http_status"] = response.status_code
            row["bytes"] = len(response.content)
            row["status"] = "OK" if response.ok else "UNAVAILABLE"
            if response.ok:
                # Requests/params are deliberately omitted: FMP uses a key in
                # its query string. Neither the key nor an exception URL is saved.
                with gzip.open(root / (name + ".response.gz"), "wb") as handle:
                    body = response.text
                    configured_key = os.environ.get("FMP_API_KEY", "").strip()
                    if configured_key:
                        body = body.replace(configured_key, "[REDACTED]")
                    handle.write(body.encode("utf-8"))
                try:
                    data = response.json()
                    items = data if isinstance(data, list) else data.get("data", [])
                    row["returned_rows"] = len(items) if isinstance(items, list) else None
                    row["provider_total"] = data.get("totalCount") if isinstance(data, dict) else None
                    row["fields"] = sorted(items[0]) if items and isinstance(items[0], dict) else []
                    if isinstance(data, dict) and data.get("error"):
                        row["status"] = "PROVIDER_ERROR"
                except ValueError:
                    row["returned_rows"] = max(0, len(response.text.splitlines()) - 2)
            else:
                # Status and error type are sufficient; do not copy response
                # bodies that could echo credentials.
                row["retry"] = "not retried"
        except Exception as exc:
            row.update(status="UNAVAILABLE", error_type=type(exc).__name__)
        row["seconds"] = round(time.monotonic() - start, 3)
        rows.append(row)
        print(f"Source option: {name}: {row['status']}; {row.get('returned_rows', 0)} rows; {row['seconds']}s", flush=True)

    probe("nasdaq_directory", "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt")
    probe("other_listings", "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt")
    probe("tradingview", "https://scanner.tradingview.com/america/scan", payload={
        "symbols": {"query": {"types": ["stock"]}},
        "columns": ["name", "description", "exchange", "close", "market_cap_basic", "volume", "average_volume_30d_calc"],
        "filter": [{"left": "market_cap_basic", "operation": "in_range", "right": [100000000, 10000000000]},
                   {"left": "close", "operation": "greater", "right": 2},
                   {"left": "is_primary", "operation": "equal", "right": True}],
        "range": [0, 500]})
    key = os.environ.get("FMP_API_KEY", "").strip()
    if key:
        probe("fmp_screener", "https://financialmodelingprep.com/stable/company-screener", params={
            "apikey": key, "marketCapMoreThan": 100000000, "marketCapLowerThan": 10000000000,
            "priceMoreThan": 2, "volumeMoreThan": 100000, "country": "US", "limit": 500,
            "isEtf": "false", "isFund": "false", "isActivelyTrading": "true"})
    else:
        rows.append({"source": "fmp_screener", "status": "NO_CONFIGURED_KEY", "requests": 0})
    report = {"collected_utc": datetime.now(timezone.utc).isoformat(), "sources": rows,
        "account_usage_before_test": "Not exposed; earlier test usage must not be treated as zero.",
        "limits": "Availability test only. HTTP success does not establish complete coverage, subscription access, licensing, or repeated-day reliability.",
        "primary_choice": "Existing Yahoo filtered discovery; its runtime/request report is captured by run_research.py.",
        "notes": {"nasdaq": "Free automated directory; lacks cap/price filters and therefore does not solve per-ticker work.",
                  "tradingview": "Public scanner is already used by inherited field adapter, but no supported unattended data API is offered. Manual export remains an option.",
                  "fmp": "Supported screener API; the configured account must actually permit the endpoint. No purchase or upgrade is made."}}
    (root / "source_options.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
