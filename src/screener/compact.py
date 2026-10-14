"""Compact discovery, exact export units and honest immutable publication."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import tempfile

import pandas as pd

from .profiles import evaluate_filters, truth_values

INCOMPATIBLE = {
    "All-Time High": "Existing range covers five years, not lifetime",
    "All-Time Low": "Existing range covers five years, not lifetime",
    "Insider Transactions": "Existing estimate is not total ownership change",
    "Institutional Transactions": "Existing holder sample is not total ownership change",
}
ALIASES = {"Revenue Surprise": "Revenue Surprise %"}
SCALE = {"Market Cap": 1e6, "Sales": 1e6, "Shares Float": 1e6,
         "Short Interest": 1e6, "Average Volume": 1e3}
DEFERRED_YAHOO_FIELDS = ("EPS Next Q", "EPS Surprise", "EPS Estimate Last Report",
    "EPS Actual Last Report", "Last Earnings Report Date", "EPS Fiscal Period End",
    "Revenue Estimate Next Q", "EPS Revisions 30D Net", "Latest Analyst Action Date",
    "Latest Analyst Firm", "Latest Analyst Action", "Analyst Actions 30D")


def preserve_deferred_details(data, previous, now=None):
    """Retain dated cache evidence; expired estimates cannot appear freshly fetched."""
    result = dict(data)
    old = previous.get("data") if isinstance(previous, dict) else None
    if not isinstance(old, dict):
        return result
    stamp = previous.get("updated_at")
    current = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now).tz_convert("UTC")
    kept, dates, retained = [], {}, []
    for field in DEFERRED_YAHOO_FIELDS:
        value = old.get(field)
        if value is None or not pd.notna(value):
            value = old.get("Previous " + field)
        if value is None or not pd.notna(value):
            continue
        kept.append(field)
        original = old.get(field + " Cached Retrieved At UTC", stamp)
        parsed = pd.to_datetime(original, utc=True, errors="coerce")
        valid = pd.notna(parsed) and pd.Timedelta(0) <= current-parsed <= pd.Timedelta(days=7)
        dates[field] = original
        result["Previous " + field] = value
        result[field + " Cached Retrieved At UTC"] = original
        if valid and field not in result:
            result[field] = value
            retained.append(field)
    if kept:
        result["Deferred Yahoo Detail Cache"] = json.dumps({"fields": kept,
            "retrieved_utc": dates, "retained_current_fields": retained,
            "status": "DATED_CACHE_RETAINED" if len(retained) == len(kept) else "EXPIRED_OR_UNDATED_PRIOR_VALUES_RETAINED_SEPARATELY"})
    return result


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def mark_stage(name, seconds, checkpoint):
    """Real stage boundary; expiry kills the supervised child process group."""
    def expired(*_):
        # run_supervised creates a private process group for this collector.
        os.killpg(os.getpgrp(), signal.SIGKILL)
    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    atomic_json(checkpoint, {"stage": name, "started_utc": datetime.now(timezone.utc).isoformat(),
                            "stage_budget_seconds": seconds})
    print(f"Compact stage: {name}; budget {seconds}s", flush=True)


class DiscoveryChanged(RuntimeError):
    """A live provider query changed membership between pages."""


def consistent_quotes(screen, query, checkpoint):
    """Discard inconsistent pages and restart once; never mix snapshots."""
    for attempt in range(2):
        try:
            return paged_quotes(screen, query, checkpoint)
        except DiscoveryChanged:
            if attempt:
                raise
            print("Compact discovery: provider total changed; discarding pages and restarting once", flush=True)


def paged_quotes(screen, query, checkpoint):
    """No membership cap or full-market-history fallback. Exhaust reported total."""
    quotes, total, seen = [], None, set()
    while total is None or len(quotes) < total:
        reply = screen(query, offset=len(quotes), size=250, sortField="ticker", sortAsc=True)
        if not isinstance(reply, dict) or not isinstance(reply.get("total"), int):
            raise RuntimeError("Discovery did not supply a verifiable total")
        if total is None:
            total = reply["total"]
        if total <= 0:
            raise RuntimeError("Discovery empty")
        if reply["total"] != total:
            raise DiscoveryChanged(f"Discovery total changed from {total} to {reply['total']} at offset {len(quotes)}")
        page = reply.get("quotes") or []
        if not page or len(quotes) + len(page) > total:
            raise RuntimeError("Discovery pagination incomplete/inconsistent")
        for quote in page:
            ticker = quote.get("symbol")
            if not ticker or ticker in seen:
                raise RuntimeError("Discovery duplicate/missing symbol")
            seen.add(ticker)
        quotes.extend(page)
        atomic_json(checkpoint, {"status": "IN_PROGRESS", "reported_total": total,
                                "completed_quotes": len(quotes), "quotes": quotes})
        print(f"Compact discovery: {len(quotes)}/{total} quotes saved", flush=True)
    return quotes


def discovery_frame(record, session):
    if record.get("status") != "COMPLETE" or record.get("session") != session:
        raise ValueError("Fresh complete discovery for target session required")
    quotes = record["quotes"]
    if len(quotes) != record["reported_total"]:
        raise ValueError("Incomplete discovery")
    frame = pd.DataFrame(quotes)
    if frame["symbol"].duplicated().any():
        raise ValueError("Duplicate discovery symbols")
    return pd.DataFrame({"Yahoo Ticker": frame["symbol"].str.replace(".", "-", regex=False),
                         "Ticker": frame["symbol"].str.replace("-", ".", regex=False),
                         "Prefilter Company": frame.get("longName", frame.get("shortName")),
                         "Prefilter Exchange": frame["exchange"],
                         "Current Prefilter Match": True,
                         "Listing Retrieved At UTC": record["collected_utc"]})


def strict_view(frame, profile, session):
    if frame["Ticker"].duplicated().any():
        raise ValueError("Duplicate collector tickers")
    if not frame["Data Date"].astype(str).eq(session).all():
        raise ValueError("Collector price session mismatch")
    mask, reasons = evaluate_filters(frame, profile)
    known_us = frame.get("Country", pd.Series("", index=frame.index)).fillna("").astype(str).str.lower().str.strip().isin(["usa", "us", "united states"])
    mask &= known_us
    reasons.loc[~known_us] += ";country_unknown_or_non_USA"
    if "Float Is Approximate" in frame:
        approximate = truth_values(frame["Float Is Approximate"])
        mask &= ~approximate
        reasons.loc[approximate] += ";float_approximate"
    return frame.loc[mask].sort_values(["Performance (Week)", "Ticker"], kind="stable").reset_index(drop=True), reasons


def export_frame(frame, reference):
    """Percent-distance technicals already use percentage points; do not rescale."""
    out = pd.DataFrame(index=frame.index)
    pct_fields = set(reference["percent_columns"])
    for field in reference["columns"]:
        if field == "No.":
            out[field] = range(1, len(frame) + 1)
        elif field in INCOMPATIBLE:
            out[field] = ""
        else:
            values = frame.get(ALIASES.get(field, field), pd.Series("", index=frame.index)).copy()
            if field in SCALE:
                values = pd.to_numeric(values, errors="coerce") / SCALE[field]
            if field in pct_fields:
                numbers = pd.to_numeric(values, errors="coerce")
                values = numbers.map(lambda x: f"{x:.2f}%" if pd.notna(x) and math.isfinite(x) else "")
            out[field] = values.replace([float("inf"), float("-inf")], float("nan"))
    return out


def immutable_csv(path, frame):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = frame.to_csv(index=False, na_rep="").encode()
    if path.exists():
        if path.read_bytes() != encoded:
            raise ValueError("Refusing to overwrite different immutable daily output")
        return False
    # Publish only fully flushed bytes. Hard-link creation is atomic and cannot
    # replace an existing immutable destination, including another writer's file.
    fd, name = tempfile.mkstemp(prefix=path.name+".", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != encoded:
                raise ValueError("Concurrent immutable output conflict")
            return False
    finally:
        temporary.unlink(missing_ok=True)
    return True


def validate_publication(directory):
    directory = Path(directory)
    health = json.loads((directory / "health.json").read_text())
    data = (directory / "screener.csv").read_bytes()
    if hashlib.sha256(data).hexdigest() != health.get("csv_sha256"):
        raise ValueError("Immutable CSV digest mismatch; refusing reuse")
    frame = pd.read_csv(directory / "screener.csv", keep_default_na=False)
    if len(frame) != health["row_count"] or len(frame.columns) != health["requested_columns"]:
        raise ValueError("Immutable CSV shape mismatch; refusing reuse")
    if frame["Ticker"].duplicated().any():
        raise ValueError("Immutable CSV contains duplicate tickers")
    return health


def coverage(frame):
    return {str(c): int((frame[c].notna() & frame[c].astype(str).ne("")).sum()) for c in frame}


def comparison(frame, reference_path, reference):
    old = pd.read_csv(reference_path, keep_default_na=False)
    a, b = set(old["Ticker"]), set(frame["Ticker"])
    numeric = {}
    common = sorted(a & b)
    left, right = old.set_index("Ticker"), frame.set_index("Ticker")
    for field in reference["columns"]:
        if field in {"Ticker", "No."}:
            continue
        def values(source):
            raw = source.loc[common, field].astype(str)
            valid = raw.str.fullmatch(r"-?\d+(?:\.\d+)?%?")
            return pd.to_numeric(raw.where(valid).str.rstrip("%"), errors="coerce")
        x, y = values(left), values(right)
        paired = x.notna() & y.notna()
        if not paired.any():
            continue
        delta = (x[paired]-y[paired]).abs()
        numeric[field] = {"paired_rows": int(paired.sum()),
                          "median_absolute_difference": float(delta.median()),
                          "max_absolute_difference": float(delta.max()),
                          "sign_disagreements": int(((x[paired] < 0) != (y[paired] < 0)).sum()),
                          "acceptance": "UNALIGNED_OBSERVATION_ONLY; reuse field-specific accepted tolerances after date alignment"}
    return {"reference_session": reference.get("session"), "reference_session_verified": False,
            "same_session_accuracy_verdict": "PENDING_DATE_ALIGNMENT",
            "observed_overlap": len(a & b), "reference_count": len(a),
            "output_count": len(b), "observed_recall_unaligned": len(a & b)/len(a) if a else None,
            "reference_only": sorted(a-b), "output_only": sorted(b-a),
            "numerical_observations": numeric,
            "note": "Schema comparison is valid; unverified reference date prevents ticker/number accuracy acceptance."}
