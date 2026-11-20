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
        start_date=end - pd.Timedelta(days=60), end_date=end
    ).index[-22:]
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
        full = close.reindex(sessions)
        close = full.iloc[-6:]
        if len(close) != 6 or not close.map(lambda x: pd.notna(x) and math.isfinite(x) and x > 0).all():
            continue
        result[symbol] = {
            "day_pct": float((close.iloc[-1] / close.iloc[-2] - 1) * 100),
            "week_pct": float((close.iloc[-1] / close.iloc[0] - 1) * 100),
            "week_start": close.index[0].strftime("%Y-%m-%d"), "session": str(session),
            "month_pct": float((full.iloc[-1] / full.iloc[0] - 1) * 100)
                if len(full) == 22 and full.map(lambda x: pd.notna(x) and math.isfinite(x) and x > 0).all() else None,
            "month_start": sessions[0].strftime("%Y-%m-%d") if len(full) == 22 else None,
        }
    return result


def fetch_benchmarks(session, destination, *, http=None, yahoo_download=None):
    """One capped SIP request, with a bounded Yahoo fallback for missing benchmarks."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    start = (pd.Timestamp(session) - pd.Timedelta(days=60)).strftime("%Y-%m-%d")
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
    missing = [symbol for symbol in BENCHMARKS if symbol not in valid or valid[symbol].get("month_pct") is None]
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
    report.update(status="COMPLETE" if len(changes) == len(BENCHMARKS) and all(row.get("month_pct") is not None for row in changes.values()) else "PARTIAL",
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


def _markdown(value):
    return str(value).replace("\n", " ").replace("[", "\\[").replace("]", "\\]").strip()


def _news_category(story):
    import re
    title = story["title"].lower()
    if re.search(r"\b(fed|federal reserve|inflation|cpi|pce|payrolls|jobs report|interest rates?|central bank|treasur(?:y|ies)|tariffs?|gdp|election|war|oil prices?|recession)\b", title):
        return "Major market events"
    if re.search(r"\b(sector|industry|semiconductors?|banks?|banking|energy|utilities|healthcare|biotech|retailers?|automakers?|software|real estate|housing)\b", title):
        return "Sector and industry news"
    return "Company and other market news"


def render_market_report(frame, changes, session, headlines=(), *, period="daily", cutoff=None, news_report=None):
    """Render sampled source evidence with explicit dates, bounds and gaps."""
    from .market_news import report_window, window_stories
    from .news_history import NEWS_TIMEZONE
    from datetime import time
    if cutoff is None:
        cutoff = datetime.combine(pd.Timestamp(session).date(), time.max, NEWS_TIMEZONE)
    low, high = report_window(period, session, cutoff)
    key, label = {"daily": ("day_pct", "one trading session"),
                  "weekly": ("week_pct", "five trading sessions"),
                  "monthly": ("month_pct", "21 trading sessions")}[period]
    lines = [f"# {period.title()} market report; {session}", "",
             f"News window: {low.isoformat()} through {high.isoformat()} (New York calendar; cumulative daily/7/28-day reports).",
             f"Price context: {label}, ending {session}. These trading session returns differ from the calendar news windows.",
             "", "## Benchmark price returns", "", "| Benchmark | Return |", "| --- | ---: |"]
    for symbol in ("SPY", "QQQ", "IWM"):
        value = changes.get(symbol, {}).get(key)
        lines.append(f"| {symbol} | {value:+.2f}% |" if value is not None else f"| {symbol} | unavailable |")
    lines += ["", "Historical daily closing prices; price returns, excluding dividends. Source details: market_data.json."]
    if period == "daily":
        daily = pd.to_numeric(frame.get("Change", pd.Series(dtype=float)), errors="coerce").dropna()
        if len(daily):
            lines += ["", f"Screener breadth: {int((daily > 0).sum())}/{len(daily)} stocks rose ({(daily > 0).mean():.0%}). This describes the screener sample only."]
    sectors = [(name, changes.get(etf, {}).get(key)) for name, etf in SECTORS.items()]
    sectors = [(name, value) for name, value in sectors if value is not None]
    lines += ["", "## Sector price context", ""]
    if sectors:
        for name, value in sorted(sectors, key=lambda pair: pair[1], reverse=True):
            lines.append(f"- {name}: {value:+.2f}%")
        if len(sectors) < len(SECTORS):
            lines.append(f"- Partial benchmark coverage: {len(sectors)}/{len(SECTORS)} sectors available.")
    else:
        lines.append("- Sector prices unavailable for this horizon.")
    stories = window_stories(headlines, period, session, cutoff)
    status = (news_report or {}).get("status", "PARTIAL" if stories else "UNAVAILABLE")
    lines += ["", "## News coverage", "",
              f"{status}: bounded sampled source headlines and source descriptions, selected deterministically. These are not Gemini digests or independently verified publisher summaries.",
              (news_report or {}).get("coverage", "News coverage is partial; no exhaustive scan of market events, sectors, industries or companies was performed."),
              "Publications with date precision retain date precision; no publication time is inferred. Evidence and source receipts: market_news.json."]
    tickers = set(frame.get("Ticker", pd.Series(dtype=str)).dropna().astype(str).str.upper())
    for category in ("Major market events", "Sector and industry news", "Company and other market news"):
        candidates = [story for story in stories if _news_category(story) == category]
        lines += ["", f"## {category}", ""]
        for story in candidates[:12]:
            symbols = story.get("symbols", [])
            scope = ("; screener: " + ", ".join(symbol for symbol in symbols if symbol in tickers)) if tickers.intersection(symbols) else "; broad source item (not restricted to screener)"
            context = "; ".join(value for value in (story.get("sector"), story.get("industry")) if value)
            lines.append(f"- [{_markdown(story['title'])}]({story['url'].replace(' ', '%20').replace(')', '%29')}); {story['published_at']}; {_markdown(story['source'])}; {story['provenance']}{scope}" + (f"; {_markdown(context)}" if context else ""))
            if story.get("summary"):
                lines.append(f"  Source description: {_markdown(story['summary'])[:350]}")
        if not candidates:
            lines.append("- No qualifying sourced item in the observed coverage; this does not establish that no event occurred.")
        elif len(candidates) > 12:
            lines.append(f"- Showing 12 of {len(candidates)} eligible sampled items; all retained in market_news.json.")
    return "\n".join(lines) + "\n"


def write_market_reports(frame, changes, session, *, cutoff, destination, headlines=(), news_report=None):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for period in ("daily", "weekly", "monthly"):
        text = render_market_report(frame, changes, session, headlines, period=period, cutoff=cutoff, news_report=news_report)
        (destination / f"market_report_{period}.md").write_text(text, encoding="utf-8")
        if period == "daily":
            (destination / "market_report.md").write_text(text, encoding="utf-8")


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
