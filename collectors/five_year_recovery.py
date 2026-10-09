"""One bounded late retry of missing current-profile five-year histories.

The broad pass can encounter rate limits while current candidates are first
in its queue. Retry those candidates once after the broad pass; never reuse a
different session's extrema or add unrestricted provider retries.
"""
from __future__ import annotations

import math
import time

import pandas as pd


def _valid(value) -> bool:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(number) and number > 0


def recover_priority_histories(
    frame, cache, target_date, *, archive_capture, fetch_batch,
    extract_frame, calculate_extremes, save_cache, updated_at,
    batch_size=25, max_batches=15, budget_seconds=90.0, clock=time.monotonic,
):
    """Fill missing halves of exact-session extrema for priority candidates.

    ``fetch_batch`` is the collector's existing snapshot-anchored callback.
    One batch runs at a time, at most 15 batches by default. Its existing
    request timeout still applies if a batch starts just before the deadline.
    Every completed recovery is persisted before checking the next deadline.
    Existing finite extrema and their dates are never replaced.
    """
    target = pd.Timestamp(target_date).strftime("%Y-%m-%d")
    if cache.get("__meta__", {}).get("target_date") != target:
        raise ValueError("Five-year recovery requires an exact-session cache")
    if batch_size < 1 or max_batches < 0 or budget_seconds < 0:
        raise ValueError("Invalid five-year recovery budget")
    priority = frame
    if archive_capture:
        if "Current Filter Match" not in frame:
            raise ValueError("Archive recovery requires current-profile eligibility")
        # Collector masks are booleans, but explicit strings remain safe if
        # this helper is reused with a CSV. NaN and the string False exclude.
        mask = frame["Current Filter Match"].map(
            lambda value: str(value).strip().lower() in {"true", "1", "1.0"})
        priority = frame.loc[mask]
    symbols = list(dict.fromkeys(priority["Yahoo Ticker"].dropna().tolist()))
    missing = [symbol for symbol in symbols
               if not isinstance(cache.get(symbol), dict)
               or not all(_valid(cache[symbol].get(field))
                          for field in ("All-Time High", "All-Time Low"))]
    report = {"priority_symbols": len(symbols), "initially_missing": len(missing),
              "requested_symbols": 0, "batches": 0, "recovered_symbols": 0,
              "remaining_symbols": len(missing), "stop_reason": "COMPLETE"}
    deadline = clock() + budget_seconds
    for start in range(0, len(missing), batch_size):
        if report["batches"] >= max_batches:
            report["stop_reason"] = "BATCH_LIMIT"
            break
        if clock() >= deadline:
            report["stop_reason"] = "TIME_LIMIT"
            break
        batch = missing[start:start + batch_size]
        report["batches"] += 1
        report["requested_symbols"] += len(batch)
        try:
            returned_batch, downloaded, error = fetch_batch(batch)
            if error is not None or list(returned_batch) != batch:
                continue
        except Exception:
            continue
        changed = False
        for symbol in batch:
            history = extract_frame(downloaded, symbol)
            if history is None or history.empty:
                continue
            values = calculate_extremes(history, target_date)
            existing = cache.get(symbol)
            row = dict(existing) if isinstance(existing, dict) else {}
            filled = False
            for name, key, date_key in (("All-Time High", "high", "high_date"),
                                        ("All-Time Low", "low", "low_date")):
                if not _valid(row.get(name)) and _valid(values.get(key)):
                    row[name] = values[key]
                    row[name + " Date"] = values.get(date_key)
                    filled = True
            if not filled:
                continue
            row.update({"period": values["period"], "schema_version": 1,
                        "target_date": target, "updated_at": updated_at(),
                        "source": "Yahoo 5-year daily history (split-adjusted OHLC)"})
            cache[symbol] = row
            changed = True
            if all(_valid(row.get(field)) for field in ("All-Time High", "All-Time Low")):
                report["recovered_symbols"] += 1
        if changed:
            save_cache(cache)
    report["remaining_symbols"] = sum(
        not isinstance(cache.get(symbol), dict)
        or not all(_valid(cache[symbol].get(field))
                   for field in ("All-Time High", "All-Time Low"))
        for symbol in missing)
    if report["remaining_symbols"] and report["stop_reason"] == "COMPLETE":
        report["stop_reason"] = "PROVIDER_INCOMPLETE"
    return report
