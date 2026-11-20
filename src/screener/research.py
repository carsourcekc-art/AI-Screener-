"""Lossless daily research capture: missing fields do not remove useful rows."""
from __future__ import annotations

from datetime import datetime, timezone
import gzip
import json
import os
from pathlib import Path
import re

import pandas as pd

from .compact import atomic_json, discovery_frame
from .news_history import ensure_news_columns, rebucket_news_frame


def atomic_frame(path, frame):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    from .headlines_only import headlines_frame
    headlines_frame(ensure_news_columns(frame)).to_csv(temporary, index=False, na_rep="")
    os.replace(temporary, path)


def discovery_values(record, session):
    """Preserve the actual bulk response, with explicit quote/session dates."""
    frame = discovery_frame(record, session)
    raw = pd.DataFrame(record["quotes"])
    mapping = {
        "Company": "longName", "Market Cap": "marketCap", "Price": "regularMarketPrice",
        "Volume": "regularMarketVolume", "Average Volume": "averageDailyVolume3Month",
        "Open": "regularMarketOpen", "High": "regularMarketDayHigh", "Low": "regularMarketDayLow",
        "Prev Close": "regularMarketPreviousClose", "Change": "regularMarketChangePercent",
        "Country": "country", "Shares Outstanding": "sharesOutstanding",
    }
    for column, source in mapping.items():
        if source in raw:
            frame[column] = raw[source].values
    if "Company" not in frame:
        frame["Company"] = frame["Prefilter Company"]
    else:
        frame["Company"] = frame["Company"].fillna(frame["Prefilter Company"])
    stamp = pd.to_datetime(raw.get("regularMarketTime", pd.Series(index=raw.index, dtype=float)),
                           unit="s", utc=True, errors="coerce")
    dates = stamp.dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d").fillna("")
    frame["Quote Session"] = dates.values
    frame["Quote Time UTC"] = stamp.astype(str).replace("NaT", "").values
    frame["Requested Session"] = session
    frame["Collected At UTC"] = record["collected_utc"]
    frame["Basic Data Source"] = record["source"]
    frame["Data Date"] = dates.values
    frame["Price History Status"] = "NOT_COLLECTED"
    frame["Detail Collection Status"] = "BASIC_QUOTE_ONLY"
    # Do not pass off a stale/undated quote as today's price. Keep its value
    # in an explicitly named field, while the normal Price column stays blank.
    valid = frame["Quote Session"].eq(session)
    frame["Source Quote Price"] = frame.get("Price", pd.Series(index=frame.index, dtype=float))
    # Quote Session preserves the raw quote clock. Data Date describes usable
    # requested-session prices only, so a newer discovery quote cannot block
    # completed-session chart prices during a later checkpoint merge.
    frame.loc[~valid, "Data Date"] = ""
    for column in ("Price", "Volume", "Open", "High", "Low", "Prev Close", "Change"):
        if column in frame:
            frame.loc[~valid, column] = None
    return frame


def merge_useful(base, newer):
    """Coalesce per ticker, retaining earlier populated values and extra rows."""
    def normalize(frame):
        frame = frame.copy()
        if "Ticker" not in frame and "Yahoo Ticker" in frame:
            frame["Ticker"] = frame["Yahoo Ticker"].astype(str).str.replace("-", ".", regex=False)
        if "Ticker" not in frame:
            return pd.DataFrame(columns=["Ticker"]).set_index("Ticker")
        valid = frame["Ticker"].notna() & frame["Ticker"].astype(str).str.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}")
        frame = frame.loc[valid].copy()
        if frame["Ticker"].duplicated().any():
            raise ValueError("Duplicate research tickers; refusing ambiguous merge")
        return frame.set_index("Ticker").replace(r"^\s*$", float("nan"), regex=True)
    left, right = normalize(base), normalize(newer)
    # An old or missing price date cannot overwrite a saved fresh price.
    if "Data Date" in right and "Data Date" in left:
        shared = left.index.intersection(right.index)
        stale = right.loc[shared, "Data Date"].fillna("").astype(str).lt(left.loc[shared, "Data Date"].fillna("").astype(str))
        for col in ("Price", "Volume", "Open", "High", "Low", "Prev Close", "Change", "Data Date"):
            if col in right:
                protected = stale & left.loc[shared, col].notna() if col in left else stale & False
                if col == "Data Date":
                    protected = stale & left.loc[shared].get("Price", pd.Series(index=shared, dtype=float)).notna()
                right.loc[shared[protected], col] = None
    merged = right.combine_first(left)
    # A headline, URL, date and summary describe one article. Cell-by-cell
    # recovery must not attach a previous article's summary to a newer title.
    from .news_history import NEWS_BUCKETS, news_slot
    slots = [(bucket["title"], bucket["url"], bucket["published"],
              [bucket[key] for key in
                ("title", "date", "days", "url", "published", "summary", "source", "provenance", "status")])
             for bucket in NEWS_BUCKETS]
    slots[0][3].extend(["News Article Summary", "News Time", "News Published Date",
                        "News Publication Precision", "News Source Method"])
    slots += [(slot["title"], slot["url"], slot["published"], list(slot.values()))
              for bucket in NEWS_BUCKETS for number in range(2, 5)
              for slot in [news_slot(bucket, number)]]
    for number in range(2, 5):
        for title, url, stamp, columns in slots:
            if title == f"News Title {number}":
                columns.extend(f"{base} {number}" for base in ("News Published Date", "News Publication Precision", "News Article Summary"))
    for ticker in left.index.intersection(right.index):
        current_changed = False
        for title, url, stamp, columns in slots:
            def changed(fields):
                return any(field in right and pd.notna(right.at[ticker, field])
                           and str(right.at[ticker, field]) != str(left.at[ticker, field] if field in left else "")
                           for field in fields)
            identity_changed = changed((title, url, stamp))
            # Summary/source/provenance edits change Gemini's evidence even
            # when the article identity remains the same. Preserve the article
            # group for a metadata-only partial update, but invalidate its digest.
            digest_inputs = [field for field in columns if field not in {
                "News Time", "News Date", "News Days Old"} and not field.endswith((" Date", " Days Old", " Status"))]
            if not changed(digest_inputs):
                continue
            if identity_changed:
                for field in columns:
                    if field not in merged:
                        merged[field] = None
                    merged.at[ticker, field] = right.at[ticker, field] if field in right else None
            from .news_history import WEEKLY_DIGEST_COLUMNS
            week = next((i for i, bucket in enumerate(NEWS_BUCKETS, 1)
                         if any(news_slot(bucket, number)["title"] == title for number in range(1, 5))), 1)
            prefix = f"Digest {week}w"
            fresh_digest = changed((prefix, prefix + " Evidence JSON"))
            for field in WEEKLY_DIGEST_COLUMNS:
                if field == prefix or field.startswith(prefix + " "):
                    if field in merged:
                        merged.at[ticker, field] = right.at[ticker, field] if fresh_digest and field in right else None
            current_changed |= title.startswith("News Title")
        if current_changed:
            # Preserve a digest explicitly supplied alongside the new evidence;
            # never resurrect an older digest through combine_first.
            fresh_legacy = any(field in right and pd.notna(right.at[ticker, field])
                               and str(right.at[ticker, field]) != str(left.at[ticker, field] if field in left else "")
                               for field in ("Daily Digest", "News Evidence JSON"))
            for field in ("Daily Digest", "Daily Digest Method", "Daily Digest Provider",
                          "Daily Digest AI Status", "News Evidence JSON"):
                if field in merged:
                    merged.at[ticker, field] = right.at[ticker, field] if fresh_legacy and field in right else None
    return merged.sort_index().reset_index()


def save_checkpoint(path, frame, *, request_report=None, cutoff=None):
    path = Path(path)
    previous = pd.read_csv(path, low_memory=False) if path.exists() else pd.DataFrame()
    retained = merge_useful(previous, frame)
    if cutoff is not None:
        retained = rebucket_news_frame(retained, cutoff)
    atomic_frame(path, retained)
    atomic_json(path.with_suffix(".json"), {
        "saved_rows": len(retained), "saved_utc": datetime.now(timezone.utc).isoformat(),
        "yahoo_request_report": request_report,
    })


def retain_research_rows(base, collected, session):
    retained = merge_useful(base, collected)
    cutoff = min(pd.Timestamp(session + " 23:59:59", tz="America/New_York"), pd.Timestamp.now(tz="UTC"))
    retained = rebucket_news_frame(retained, cutoff)
    retained["Requested Session"] = session
    if "Price History Status" in collected:
        status = collected.set_index("Ticker")["Price History Status"] if "Ticker" in collected else None
        if status is not None:
            retained["Price History Status"] = retained["Ticker"].map(status).fillna(retained.get("Price History Status", "NOT_COLLECTED"))
    retained["Populated Field Count"] = retained.notna().sum(axis=1)
    if "Performance (Week)" in retained:
        history = retained["Performance (Week)"].notna()
        retained.loc[history, "Price History Status"] = "COLLECTED"
        retained.loc[history, "Detail Collection Status"] = "PRICE_HISTORY_COLLECTED"
    if "Fundamental Cache Status" in retained:
        attempted = retained["Fundamental Cache Status"].notna()
        retained.loc[attempted, "Detail Collection Status"] = "COMPANY_FIELDS_ATTEMPTED"
    retained["Retention Policy"] = "USEFUL_PARTIAL_ROWS_KEPT"
    retained["Saved At UTC"] = datetime.now(timezone.utc).isoformat()
    return ensure_news_columns(retained)

def add_trade_count_fields(frame, current_bars_path, accepted_tickers, session):
    """Use already downloaded, accepted SIP bars; never estimate trade counts."""
    import math
    out = frame.copy()
    if "Trades" not in out:
        out["Trades"] = float("nan")
    for name in ("Trades Source", "Trades Status", "Trades Session"):
        out[name] = out.get(name, pd.Series("", index=out.index)).astype(object)
    try:
        with gzip.open(current_bars_path, "rt", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError, TypeError):
        return out
    if payload.get("session") != session or payload.get("source") != "Alpaca historical SIP":
        return out
    accepted = set(accepted_tickers)
    for index, row in out.iterrows():
        if pd.notna(row["Trades"]) and str(row["Trades"]).strip().lower() not in {"", "na", "n/a", "nan"}:
            continue
        symbol = row.get("Yahoo Ticker")
        symbol = str(symbol) if pd.notna(symbol) and str(symbol).strip() else str(row["Ticker"])
        if symbol not in accepted:
            out.at[index, "Trades Status"] = "BULK_SOURCE_NOT_ACCEPTED"
            continue
        bar = payload.get("bars", {}).get(symbol, {}).get("bar", {})
        try:
            stamp = pd.Timestamp(bar["t"])
            if stamp.tzinfo is None or stamp.tz_convert("America/New_York").date().isoformat() != session:
                continue
            value = bar.get("n")
            if isinstance(value, bool):
                continue
            count = float(value)
            if not math.isfinite(count) or count < 0 or not count.is_integer():
                continue
        except (KeyError, TypeError, ValueError):
            continue
        out.at[index, "Trades"] = int(count)
        out.at[index, "Trades Source"] = "Alpaca historical SIP daily_bar.n"
        out.at[index, "Trades Session"] = session
        out.at[index, "Trades Status"] = "FILLED_SAVED_SOURCE"
    return out


def add_vwap_fields(frame, current_bars_path, accepted_tickers, session):
    """Add same-session VWAP and close-to-VWAP distance from retained SIP bars.

    Only use bars that passed the existing close/volume comparison. This reads
    saved evidence and makes no provider requests.
    """
    out = frame.copy()
    for column in ("VWAP", "VWAP Distance %"):
        if column not in out:
            out[column] = float("nan")
    if "VWAP Source" not in out:
        out["VWAP Source"] = ""
    if "VWAP Session" not in out:
        out["VWAP Session"] = ""
    if "VWAP Status" not in out:
        out["VWAP Status"] = "SOURCE_BARS_UNAVAILABLE"

    path = Path(current_bars_path)
    if not path.exists() or "Ticker" not in out:
        return out
    try:
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError, TypeError):
        out["VWAP Status"] = "SOURCE_BARS_UNREADABLE"
        return out

    accepted = {str(value).strip().upper() for value in accepted_tickers}
    bars = payload.get("bars", {}) if isinstance(payload, dict) else {}
    if not isinstance(bars, dict):
        out["VWAP Status"] = "SOURCE_BARS_INVALID"
        return out
    source_session = str(payload.get("session", ""))
    if source_session != str(session):
        out["VWAP Status"] = "SOURCE_SESSION_MISMATCH"
        return out

    for index, row in out.iterrows():
        ticker = str(row.get("Ticker", "")).strip().upper()
        source_ticker = str(row.get("Yahoo Ticker", "")).strip().upper() or ticker
        if source_ticker not in accepted:
            out.at[index, "VWAP Status"] = "BULK_SOURCE_NOT_ACCEPTED"
            continue
        record = bars.get(source_ticker, {})
        bar = record.get("bar", {}) if isinstance(record, dict) else {}
        try:
            stamp = pd.Timestamp(bar.get("t"))
            stamp = stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp
            bar_session = stamp.tz_convert("America/New_York").date().isoformat()
            close = float(bar.get("c"))
            vwap = float(bar.get("vw"))
        except (TypeError, ValueError, KeyError, AttributeError):
            out.at[index, "VWAP Status"] = "VWAP_UNAVAILABLE"
            continue
        if (
            bar_session != str(session)
            or not pd.notna(close)
            or not pd.notna(vwap)
            or close <= 0
            or vwap <= 0
        ):
            out.at[index, "VWAP Status"] = "INVALID_OR_WRONG_SESSION_BAR"
            continue
        if pd.isna(out.at[index, "VWAP"]):
            out.at[index, "VWAP"] = vwap
        if pd.isna(out.at[index, "VWAP Distance %"]):
            out.at[index, "VWAP Distance %"] = (close / vwap - 1) * 100
        out.at[index, "VWAP Source"] = "Alpaca historical SIP daily bar"
        out.at[index, "VWAP Session"] = str(session)
        out.at[index, "VWAP Status"] = "OK"
    if "Populated Field Count" in out:
        out["Populated Field Count"] = out.drop(
            columns=["Populated Field Count"]
        ).notna().sum(axis=1)
    return out

