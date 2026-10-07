#!/usr/bin/env python3
"""Bounded Gemini-only smoke check using headlines in a committed screener snapshot."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys

import pandas as pd

from screener.news_digest import enrich_news_frame


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--tickers",
        default=os.getenv("VERIFY_TICKERS", ""),
        help="Optional tickers to test; leave blank to auto-select up to four rows with saved headlines.",
    )
    parser.add_argument("--csv", type=Path, help="Optional existing evening snapshot CSV.")
    args = parser.parse_args()
    tickers = list(dict.fromkeys(
        symbol.strip().upper().replace("-", ".")
        for symbol in args.tickers.split(",")
        if symbol.strip()
    ))
    if len(tickers) > 4:
        tickers = tickers[:4]
    if any(not re.fullmatch(r"[A-Z0-9.]{1,10}", symbol) for symbol in tickers):
        print("Provide valid comma-separated ticker symbols.", file=sys.stderr)
        return 2

    csv_path = args.csv
    if csv_path is None:
        snapshots = sorted(
            (ROOT / "data" / "snapshots" / "evening").glob("*_evening_full.csv"),
            reverse=True,
        )
        if not snapshots:
            print("No saved evening snapshot is available to test.", file=sys.stderr)
            return 2
        csv_path = snapshots[0]
    if not csv_path.exists():
        print(f"Snapshot not found: {csv_path}", file=sys.stderr)
        return 2

    frame = pd.read_csv(csv_path, low_memory=False)
    if "Ticker" not in frame.columns:
        print("Snapshot has no Ticker column.", file=sys.stderr)
        return 2
    if tickers:
        selected = frame[
            frame["Ticker"].astype(str).str.strip().str.upper().str.replace("-", ".", regex=False).isin(tickers)
        ].copy()
        if selected.empty:
            print("None of the requested tickers are present in the selected snapshot.", file=sys.stderr)
            return 2
    else:
        required = ["News Title", "News URL", "News Published At"]
        if any(column not in frame.columns for column in required):
            print("Snapshot lacks dated headline fields.", file=sys.stderr)
            return 2
        has_headline = (
            frame["News Title"].fillna("").astype(str).str.strip().ne("")
            & frame["News URL"].fillna("").astype(str).str.strip().ne("")
            & frame["News Published At"].fillna("").astype(str).str.strip().ne("")
        )
        selected = frame.loc[has_headline].head(4).copy()
        if selected.empty:
            print("No saved dated headlines are available in the selected snapshot.", file=sys.stderr)
            return 2

    # Force a fresh, read-only summary check. The CSV itself is never changed.
    selected["Daily Digest"] = ""
    result = enrich_news_frame(selected, gemini_key=os.getenv("GEMINI_API_KEY"))
    rows = [{
        "ticker": str(row.get("Ticker", "")),
        "news_status": str(row.get("News Status", "")),
        "dated_headlines": int(len(json.loads(row.get("News Evidence JSON") or "[]"))),
        "digest_status": str(row.get("Daily Digest AI Status", "")),
        "digest": str(row.get("Daily Digest", "") or "")[:500],
    } for _, row in result.iterrows()]
    print(json.dumps({"snapshot": str(csv_path), "results": rows}, ensure_ascii=False, indent=2))

    if any(row["digest_status"] == "OK" and row["digest"] for row in rows):
        print("Gemini digest smoke check passed using saved headline evidence.")
        return 0
    print("No evidence-backed digest was produced; see per-ticker status above.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
