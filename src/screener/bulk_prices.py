"""Bounded completed-session SIP history, checked against saved Yahoo quotes."""
from __future__ import annotations

from datetime import datetime, timezone
import gzip
import json
import os
from pathlib import Path
import time

import pandas as pd
import requests

from .compact import atomic_json


def merge_seed_histories(histories, sources, path, symbols, session, *, normalizer, merger):
    """Only verified, current-session seed groups can suppress Yahoo updates."""
    seed = pd.read_csv(path, parse_dates=["Date"])
    allowed, count = set(symbols), 0
    for symbol, group in seed.groupby("Yahoo Ticker"):
        if symbol not in allowed:
            continue
        frame = normalizer(group.drop(columns=["Yahoo Ticker"]).set_index("Date"))
        target = pd.Timestamp(session)
        if len(frame) < 22 or frame.index.max().normalize() != target.normalize():
            continue
        histories[symbol] = merger(histories.get(symbol, pd.DataFrame()), frame)
        sources[symbol] = "Alpaca historical SIP; checked against Yahoo source quote"
        count += 1
    return count


def fetch_bulk_prices(selected, session, destination, *, http=None, seconds=90):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    report = {"source": "Alpaca historical SIP", "feed": "sip", "session": session,
        "requested_symbols": len(selected), "requests": 0, "http_statuses": [],
        "accepted": [], "rejected": {}, "errors": [], "status": "STARTED",
        "comparison": "Latest close within 0.5% of fresh Yahoo source quote; volume within 15% when both provided",
        "collected_utc": datetime.now(timezone.utc).isoformat()}
    start = time.monotonic()
    key, secret = os.environ.get("ALPACA_API_KEY", ""), os.environ.get("ALPACA_SECRET_KEY", "")
    seed = destination / "alpaca_daily_seed.csv.gz"
    if not key or not secret:
        report["status"] = "NO_CONFIGURED_KEY"
        atomic_json(destination / "bulk_prices.json", report)
        return None, report
    http = http or requests.Session()
    headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
    target = pd.Timestamp(session)
    market_close = pd.Timestamp(session + " 16:00", tz="America/New_York").tz_convert("UTC")
    # A fixed, completed-session cutoff works with free historical SIP access.
    # Keep the query at least 16 minutes old even if a caller runs too early.
    end = min(market_close + pd.Timedelta(minutes=10), pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=16))
    if end < market_close:
        report["status"] = "SESSION_NOT_AVAILABLE_YET"
        atomic_json(destination / "bulk_prices.json", report)
        return None, report
    accepted_frames = []
    current_bars = {}
    source = selected.set_index("Yahoo Ticker")
    symbols = list(source.index)
    for offset in range(0, len(symbols), 60):
        batch = symbols[offset:offset + 60]
        mapping = {symbol.replace("-", "."): symbol for symbol in batch}
        params = {"symbols": ",".join(mapping), "feed": "sip", "timeframe": "1Day",
            "start": (target - pd.Timedelta(days=400)).strftime("%Y-%m-%dT00:00:00Z"),
            "end": end.isoformat(), "adjustment": "split", "sort": "asc", "limit": 10000}
        bars, complete = {}, False
        for page in range(4):
            remaining = seconds - (time.monotonic() - start)
            if remaining <= 0:
                report["errors"].append("TIME_BUDGET_EXHAUSTED")
                break
            try:
                report["requests"] += 1
                response = http.get("https://data.alpaca.markets/v2/stocks/bars", params=params,
                                    headers=headers, timeout=max(.1, min(12, remaining)))
                report["http_statuses"].append(response.status_code)
                if not response.ok:
                    report["errors"].append("HTTP_" + str(response.status_code))
                    break
                payload = response.json()
                # Retain returned fields even when a later comparison rejects
                # the history for normal calculations. No credentials are saved.
                with gzip.open(destination / f"alpaca_history_{offset}_{page}.json.gz", "wt", encoding="utf-8") as handle:
                    json.dump(payload, handle)
                if not isinstance(payload.get("bars"), dict):
                    report["errors"].append("INVALID_RESPONSE")
                    break
                for symbol, values in payload["bars"].items():
                    bars.setdefault(symbol, []).extend(values)
                token = payload.get("next_page_token")
                if not token:
                    complete = True
                    break
                params["page_token"] = token
            except Exception as exc:
                # Exception strings and request headers can contain credentials.
                report["errors"].append(type(exc).__name__)
                break
        if not complete:
            for symbol in batch:
                report["rejected"][symbol] = "INCOMPLETE_BATCH_OR_SOURCE_UNAVAILABLE"
            if report["errors"]:
                # Do not multiply quota/access/network failures across batches.
                break
            continue
        for api_symbol, yahoo_symbol in mapping.items():
            raw = bars.get(api_symbol, [])
            try:
                frame = pd.DataFrame(raw).rename(columns={"o": "Open", "h": "High", "l": "Low", "c": "Close", "v": "Volume"})
                if frame.empty:
                    raise ValueError("NO_BARS")
                stamps = pd.to_datetime(frame["t"], utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
                frame["Date"] = stamps
                if frame["Date"].duplicated().any():
                    raise ValueError("DUPLICATE_DAILY_BARS")
                frame = frame[frame["Date"] <= target].sort_values("Date")
                if len(frame) and frame["Date"].iloc[-1] == target:
                    # Includes source-specific VWAP/trade-count fields that
                    # today's prompts do not use. Keep the provider bar intact.
                    matching = [b for b in raw if pd.Timestamp(b["t"]).tz_convert("America/New_York").date().isoformat() == session]
                    if matching:
                        current_bars[yahoo_symbol] = {"bar": matching[-1], "source_symbol": api_symbol}
                if len(frame) < 22 or frame["Date"].iloc[-1] != target:
                    raise ValueError("INSUFFICIENT_OR_STALE_HISTORY")
                numeric = frame[["Open", "High", "Low", "Close", "Volume"]].apply(pd.to_numeric, errors="coerce")
                if numeric.isna().any().any() or (numeric[["Open", "High", "Low", "Close"]] <= 0).any().any() or (numeric["Volume"] < 0).any():
                    raise ValueError("INVALID_OHLCV")
                frame = frame.assign(**{c: numeric[c] for c in numeric})
                quote = source.loc[yahoo_symbol]
                if quote.get("Quote Session") != session or pd.isna(quote.get("Price")) or float(quote["Price"]) <= 0:
                    raise ValueError("NO_FRESH_COMPARISON_QUOTE")
                latest = frame.iloc[-1]
                difference = abs(float(latest["Close"]) / float(quote["Price"]) - 1)
                if difference > .005:
                    raise ValueError("CLOSE_CONFLICT")
                if pd.notna(quote.get("Volume")) and float(quote["Volume"]) > 0:
                    if abs(float(latest["Volume"]) / float(quote["Volume"]) - 1) > .15:
                        raise ValueError("VOLUME_CONFLICT")
                frame["Yahoo Ticker"] = yahoo_symbol
                accepted_frames.append(frame[["Yahoo Ticker", "Date", "Open", "High", "Low", "Close", "Volume"]])
                report["accepted"].append({"ticker": yahoo_symbol, "bars": len(frame), "latest_close": float(latest["Close"]), "yahoo_close": float(quote["Price"]), "close_difference_pct": round(difference * 100, 6)})
            except (ValueError, KeyError, TypeError) as exc:
                report["rejected"][yahoo_symbol] = str(exc)[:80]
        print(f"Bulk prices: {offset + len(batch)}/{len(symbols)} checked; {len(report['accepted'])} accepted; {report['requests']} requests", flush=True)
    accepted = {row["ticker"] for row in report["accepted"]}
    for symbol in set(symbols) - accepted - set(report["rejected"]):
        report["rejected"][symbol] = "NOT_QUERIED_AFTER_BUDGET_OR_SOURCE_STOP"
    if accepted_frames:
        pd.concat(accepted_frames, ignore_index=True).to_csv(seed, index=False, compression="gzip")
    with gzip.open(destination / "source_current_bars.json.gz", "wt", encoding="utf-8") as handle:
        json.dump({"source": "Alpaca historical SIP", "session": session,
            "collected_utc": report["collected_utc"], "bars": current_bars,
            "rejections_for_normal_calculations": report["rejected"]}, handle)
    report.update(status="COMPLETE" if len(accepted) == len(symbols) else "PARTIAL",
                  accepted_symbols=len(accepted), runtime_seconds=round(time.monotonic() - start, 3))
    atomic_json(destination / "bulk_prices.json", report)
    return (seed if accepted_frames else None), report


def recheck_saved_bars(frame, path, report, session):
    """Compare already downloaded bars with completed-session Yahoo history.

    Discovery quotes can belong to a different day. Wait for the collector's
    dated historical prices rather than treating that as an Alpaca failure.
    This function never makes a request or accepts a price without comparison.
    """
    import copy
    result = copy.deepcopy(report)
    if not Path(path).is_file() or "Ticker" not in frame:
        return result
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        payload = json.load(handle)
    if payload.get("session") != session:
        return result
    for _, row in frame.iterrows():
        symbol = str(row.get("Yahoo Ticker") or row["Ticker"])
        if result.get("rejected", {}).get(symbol) != "NO_FRESH_COMPARISON_QUOTE":
            continue
        bar = payload.get("bars", {}).get(symbol, {}).get("bar", {})
        try:
            if str(row.get("Data Date"))[:10] != session:
                continue
            if pd.Timestamp(bar["t"]).tz_convert("America/New_York").date().isoformat() != session:
                continue
            close, volume = float(row["Price"]), float(row["Volume"])
            if not pd.notna(close) or close <= 0 or not pd.notna(volume) or volume < 0:
                continue
            difference = abs(float(bar["c"]) / close - 1)
            if difference > .005:
                result["rejected"][symbol] = "CLOSE_CONFLICT"
                continue
            if volume > 0 and abs(float(bar["v"]) / volume - 1) > .15:
                result["rejected"][symbol] = "VOLUME_CONFLICT"
                continue
            result["accepted"].append({"ticker": symbol, "latest_close": float(bar["c"]),
                "yahoo_close": close, "close_difference_pct": difference * 100,
                "comparison_source": "completed-session Yahoo collector history"})
            del result["rejected"][symbol]
        except (KeyError, TypeError, ValueError):
            continue
    result["accepted_symbols"] = len(result.get("accepted", []))
    result["status"] = "COMPLETE" if result["accepted_symbols"] == result.get("requested_symbols") else "PARTIAL"
    result["rechecked_after_collection"] = True
    return result
