"""Short dated market context and sector comparisons from one benchmark batch."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path

import pandas as pd
import pandas_market_calendars as mcal
import requests

SECTORS = {
    "Basic Materials": "XLB", "Communication Services": "XLC",
    "Consumer Cyclical": "XLY", "Consumer Defensive": "XLP",
    "Energy": "XLE", "Financial Services": "XLF", "Healthcare": "XLV",
    "Industrials": "XLI", "Real Estate": "XLRE", "Technology": "XLK",
    "Utilities": "XLU",
}
BENCHMARKS = ["SPY", "QQQ", "IWM", *SECTORS.values()]


def benchmark_changes(histories, session):
    end = pd.Timestamp(session).normalize()
    sessions = mcal.get_calendar("NYSE").schedule(
        start_date=end - pd.Timedelta(days=30), end_date=end
    ).index[-6:]
    result = {}
    for symbol, history in histories.items():
        close = pd.to_numeric(history.get("Close", pd.Series(dtype=float)), errors="coerce")
        index = pd.to_datetime(close.index, errors="coerce")
        if getattr(index, "tz", None) is not None:
            index = index.tz_convert("America/New_York").tz_localize(None)
        close.index = index.normalize()
        close = close.loc[close.index <= end].sort_index()
        if close.index.duplicated().any():
            continue
        close = close.reindex(sessions)
        if len(close) != 6 or not close.map(lambda x: pd.notna(x) and math.isfinite(x) and x > 0).all():
            continue
        result[symbol] = {
            "day_pct": float((close.iloc[-1] / close.iloc[-2] - 1) * 100),
            "week_pct": float((close.iloc[-1] / close.iloc[0] - 1) * 100),
            "week_start": sessions[0].strftime("%Y-%m-%d"), "session": str(session),
        }
    return result


def fetch_benchmarks(session, destination, *, http=None, yahoo_download=None):
    """One capped SIP request, with a bounded Yahoo fallback for missing benchmarks."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    start = (pd.Timestamp(session) - pd.Timedelta(days=30)).strftime("%Y-%m-%d")
    end = (pd.Timestamp(session) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    report = {"session": session, "alpaca_requests": 0, "yahoo_batch_attempts": 0, "status": "UNAVAILABLE", "errors": [],
              "collected_utc": datetime.now(timezone.utc).isoformat(), "sources": {}}
    histories = {}
    key, secret = os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_SECRET_KEY")
    if key and secret:
        try:
            report["alpaca_requests"] += 1
            response = (http or requests).get(
                "https://data.alpaca.markets/v2/stocks/bars",
                params={"symbols": ",".join(BENCHMARKS), "feed": "sip", "timeframe": "1Day",
                        "start": start, "end": end, "adjustment": "split", "limit": 10000},
                headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}, timeout=(5, 15),
            )
            report["http_status"] = response.status_code
            response.raise_for_status()
            payload = response.json()
            (destination / "benchmark_source.json").write_text(json.dumps(payload))
            if payload.get("next_page_token"):
                raise ValueError("INCOMPLETE_BENCHMARK_PAGE")
            for symbol, bars in payload.get("bars", {}).items():
                data = pd.DataFrame(bars)
                if data.empty:
                    continue
                dates = pd.to_datetime(data["t"], utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
                histories[symbol] = pd.DataFrame({"Close": data["c"].values}, index=dates)
                report["sources"][symbol] = "Alpaca historical SIP; price returns"
        except Exception as exc:
            report["errors"].append(type(exc).__name__)
    valid = benchmark_changes(histories, session)
    missing = [symbol for symbol in BENCHMARKS if symbol not in valid]
    if missing:
        try:
            if yahoo_download is None:
                import yfinance as yf
                yahoo_download = yf.download
            report["yahoo_batch_attempts"] += 1
            raw = yahoo_download(missing, start=start, end=end, auto_adjust=False,
                                 progress=False, threads=False, timeout=8, group_by="ticker")
            for symbol in missing:
                data = raw[symbol] if isinstance(raw.columns, pd.MultiIndex) else raw
                histories[symbol] = data
                report["sources"][symbol] = "Yahoo daily bars; price returns"
        except Exception as exc:
            report["errors"].append(type(exc).__name__)
    changes = benchmark_changes(histories, session)
    report.update(status="COMPLETE" if len(changes) == len(BENCHMARKS) else "PARTIAL",
                  usable_symbols=sorted(changes), changes=changes)
    return changes, report


def add_sector_strength(frame, changes):
    out = frame.copy()
    out["Sector Benchmark"] = out.get("Sector", pd.Series(index=out.index, dtype=object)).map(SECTORS)
    for horizon, column in (("Day", "Change"), ("Week", "Performance (Week)")):
        key = "day_pct" if horizon == "Day" else "week_pct"
        benchmark = out["Sector Benchmark"].map({symbol: row[key] for symbol, row in changes.items()})
        out[f"Relative Strength vs Sector ({horizon})"] = pd.to_numeric(
            out.get(column, pd.Series(index=out.index, dtype=float)), errors="coerce"
        ) - benchmark
    return out


def render_market_report(frame, changes, session, headlines=()):
    lines = [f"Market report — {session}", "", "Daily / last five trading sessions:"]
    for symbol in ("SPY", "QQQ", "IWM"):
        row = changes.get(symbol)
        lines.append(f"- {symbol}: {row['day_pct']:+.2f}% day; {row['week_pct']:+.2f}% week" if row else f"- {symbol}: unavailable")
    daily = pd.to_numeric(frame.get("Change", pd.Series(dtype=float)), errors="coerce").dropna()
    if len(daily):
        lines += ["", f"Screener breadth: {int((daily > 0).sum())}/{len(daily)} stocks rose ({(daily > 0).mean():.0%}). This describes this sample."]
    sectors = [(name, changes[etf]["day_pct"]) for name, etf in SECTORS.items() if etf in changes]
    if sectors:
        top, bottom = max(sectors, key=lambda pair: pair[1]), min(sectors, key=lambda pair: pair[1])
        lines.append(f"Sectors today: strongest {top[0]} ({top[1]:+.2f}%); weakest {bottom[0]} ({bottom[1]:+.2f}%).")
    lines += ["", "Market headlines:"]
    for item in list(headlines)[:2]:
        lines.append(f"- [{item['title']}]({item['url']}) ({item['published_at']})")
    if not headlines:
        lines.append("- No independently verified market headlines added.")
    return "\n".join(lines) + "\n"


def field_guide(frame):
    def kind(column):
        name = column.lower()
        if any(word in name for word in ("status", "pending", "quality", "exclusion", "verified")):
            return "status or quality note"
        if any(word in name for word in ("source", "basis", "method", "evidence", "url", "policy")):
            return "source or explanation"
        if any(word in name for word in ("date", "timestamp", "as of", "at utc", "session", "period end")):
            return "date or time"
        return "data field"
    return pd.DataFrame([{"Exact field title": column, "Field type": kind(column),
                          "Populated rows": int((frame[column].notna() & frame[column].astype(str).str.strip().ne("")).sum()), "Total rows": len(frame)}
                         for column in frame])
