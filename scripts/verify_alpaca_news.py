#!/usr/bin/env python3
"""Bounded four-day Alpaca news pilot for the screener's existing 30-stock sample."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
import time

TICKERS = [
    "GRC", "NGVT", "JOE", "VIR", "STGW", "UNFI", "SHOO", "LYTS", "SBH", "INSP",
    "SYNA", "EGBN", "BATRK", "ITGR", "EIG", "FLGT", "AMSC", "CRVL", "COYA", "MTN",
    "CRNC", "AMPH", "HIPO", "SBC", "SIBN", "BFAM", "DOCS", "SVC", "SEZL", "PCRX",
]
API_URL = "https://data.alpaca.markets/v1beta1/news"
MAX_PAGES = 5
MAX_SECONDS = 90
PAGE_SIZE = 50


def utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def main() -> int:
    output = Path("outputs/alpaca-news-pilot/report.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=4)
    report: dict = {
        "scope": "isolated Alpaca four-day news test; not a production screener snapshot",
        "tickers_tested": TICKERS,
        "window_start_utc": start.isoformat(),
        "window_end_utc": end.isoformat(),
        "http_statuses": [],
        "pages": 0,
        "articles": [],
        "per_ticker_counts": {ticker: 0 for ticker in TICKERS},
    }
    key = os.environ.get("ALPACA_API_KEY", "").strip()
    secret = os.environ.get("ALPACA_SECRET_KEY", "").strip()
    if not key or not secret:
        report["status"] = "credentials_missing"
        output.write_text(json.dumps(report, indent=2) + "\n")
        print("Alpaca news test not run: one or both repository credentials are unavailable.", flush=True)
        return 2

    import requests

    headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
    params = {
        "symbols": ",".join(TICKERS),
        "start": start.isoformat().replace("+00:00", "Z"),
        "end": end.isoformat().replace("+00:00", "Z"),
        "sort": "desc",
        "limit": PAGE_SIZE,
        "include_content": "false",
    }
    articles: dict[str, dict] = {}
    ticker_set = set(TICKERS)
    page_token = None
    session = requests.Session()
    for page in range(MAX_PAGES):
        if time.monotonic() - started >= MAX_SECONDS:
            report["stopped_reason"] = "90_second_limit"
            break
        query = dict(params)
        if page_token:
            query["page_token"] = page_token
        try:
            response = session.get(API_URL, params=query, headers=headers, timeout=(5, 12))
            report["http_statuses"].append(response.status_code)
            if response.status_code != 200:
                report["error"] = f"http_{response.status_code}"
                report["error_detail"] = response.text[:500]
                break
            payload = response.json()
        except requests.RequestException as exc:
            report["error"] = type(exc).__name__
            break
        except ValueError:
            report["error"] = "invalid_json"
            break

        report["pages"] = page + 1
        for item in payload.get("news", []):
            published = item.get("created_at") or item.get("published_at")
            try:
                stamp = utc(published) if published else None
            except (ValueError, TypeError):
                stamp = None
            if not stamp or not (start <= stamp <= end):
                continue
            matched = sorted(set(item.get("symbols") or []) & ticker_set)
            if not matched:
                continue
            identity = str(item.get("id") or item.get("url") or "")
            if not identity:
                continue
            articles[identity] = {
                "title": item.get("headline") or item.get("title"),
                "url": item.get("url"),
                "published_at": stamp.isoformat(),
                "source": item.get("source"),
                "symbols": matched,
            }
        page_token = payload.get("next_page_token")
        if not page_token:
            break
        time.sleep(0.5)

    counts = Counter(symbol for article in articles.values() for symbol in article["symbols"])
    report["per_ticker_counts"] = {ticker: counts[ticker] for ticker in TICKERS}
    report["articles"] = sorted(articles.values(), key=lambda item: item["published_at"], reverse=True)
    report["unique_article_count"] = len(articles)
    report["tickers_with_articles"] = sum(count > 0 for count in counts.values())
    report["coverage_fraction"] = round(report["tickers_with_articles"] / len(TICKERS), 3)
    report["page_limit_reached"] = bool(page_token and report["pages"] >= MAX_PAGES)
    report["elapsed_seconds"] = round(time.monotonic() - started, 2)
    report["status"] = "ok" if "error" not in report else "provider_error"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"Alpaca news pilot: {report['status']}; {report['unique_article_count']} recent articles; "
        f"{report['tickers_with_articles']}/30 tickers covered; {report['pages']} pages; "
        f"HTTP {report['http_statuses']}; {report['elapsed_seconds']} seconds.",
        flush=True,
    )
    covered = [ticker for ticker, count in report["per_ticker_counts"].items() if count]
    print("Alpaca covered tickers: " + (", ".join(covered) if covered else "none"), flush=True)
    for item in report["articles"][:12]:
        print(
            "Alpaca article: " + ",".join(item["symbols"]) + " | "
            + (item.get("source") or "unknown source") + " | "
            + (item.get("title") or "untitled"),
            flush=True,
        )
    # Preserve the report as an artifact on 401/403/429, but fail the workflow visibly.
    return 1 if "error" in report else 0


if __name__ == "__main__":
    raise SystemExit(main())
