#!/usr/bin/env python3
"""Bounded live Alpha Vantage + Gemini news digest smoke check."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

import pandas as pd

from screener.news_digest import enrich_news_frame


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--tickers",
        default=os.getenv("VERIFY_TICKERS", "MSFT,NVDA,AAPL,TSLA"),
        help="Comma-separated ticker symbols; one Alpha Vantage fetch and at most one Gemini batch.",
    )
    args = parser.parse_args()
    tickers = list(dict.fromkeys(
        symbol.strip().upper().replace("-", ".")
        for symbol in args.tickers.split(",")
        if symbol.strip()
    ))
    if not tickers or any(not re.fullmatch(r"[A-Z0-9.]{1,10}", symbol) for symbol in tickers):
        print("Provide one or more valid comma-separated ticker symbols.", file=sys.stderr)
        return 2

    frame = pd.DataFrame({"Ticker": tickers})
    result = enrich_news_frame(
        frame,
        alpha_key=os.getenv("ALPHA_VANTAGE"),
        gemini_key=os.getenv("GEMINI_API_KEY"),
    )
    rows = []
    for _, row in result.iterrows():
        digest = str(row.get("Daily Digest") or "").strip()
        rows.append({
            "ticker": row["Ticker"],
            "news_status": row.get("News Status", ""),
            "alpha_vantage_status": row.get("News AV Status", ""),
            "articles_lookback": int(row.get("News Count Lookback", 0) or 0),
            "digest_status": row.get("Daily Digest AI Status", ""),
            "digest": digest[:500],
        })
    print(json.dumps({"results": rows}, ensure_ascii=False, indent=2))

    av_statuses = {str(row["alpha_vantage_status"]) for row in rows}
    if not os.getenv("ALPHA_VANTAGE") or any(
        status.startswith("ALPHA_VANTAGE_ERROR") for status in av_statuses
    ):
        print("Alpha Vantage verification failed; see status above.", file=sys.stderr)
        return 1
    if any(row["digest_status"] == "OK" and row["digest"] for row in rows):
        print("News + digest smoke check passed.")
        return 0
    print("Alpha Vantage responded, but no evidence-backed digest was produced.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
