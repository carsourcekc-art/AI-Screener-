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
import time

import pandas as pd

from .profiles import evaluate_filters, truth_values

INCOMPATIBLE = {
    "All-Time High": "Existing range covers five years, not lifetime",
    "All-Time Low": "Existing range covers five years, not lifetime",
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


_COMPACT_STAGE_HISTORY = []
_COMPACT_ACTIVE_STAGE = None


def finish_stage_report(report_path, *, status="COMPLETED"):
    """Close the last collector stage after its supervised child exits."""
    global _COMPACT_ACTIVE_STAGE
    if not report_path:
        return
    path = Path(report_path)
    if not path.exists():
        return
    try:
        report = json.loads(path.read_text())
    except (OSError, UnicodeError, json.JSONDecodeError):
        return
    if not isinstance(report, dict):
        return
    active = report.get("current_stage")
    if not isinstance(active, dict):
        return
    ended = datetime.now(timezone.utc)
    try:
        started = datetime.fromisoformat(active["started_utc"])
        seconds = max(0.0, (ended - started).total_seconds())
    except (KeyError, TypeError, ValueError):
        seconds = None
    stages = report.get("stages") if isinstance(report.get("stages"), list) else []
    stages.append({**active, "ended_utc": ended.isoformat(),
                   "duration_seconds": round(seconds, 3) if seconds is not None else None,
                   "status": status})
    try:
        atomic_json(path, {"schema_version": 1, "stages": stages, "current_stage": None})
    except OSError:
        return
    _COMPACT_STAGE_HISTORY[:] = stages
    _COMPACT_ACTIVE_STAGE = None


def mark_stage(name, seconds, checkpoint):
    """Real stage boundary; expiry kills the supervised child process group."""
    global _COMPACT_ACTIVE_STAGE
    def expired(*_):
        # run_supervised creates a private process group for this collector.
        os.killpg(os.getpgrp(), signal.SIGKILL)
    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    started_utc = datetime.now(timezone.utc).isoformat()
    previous = _COMPACT_ACTIVE_STAGE
    if previous is not None:
        ended = datetime.now(timezone.utc)
        _COMPACT_STAGE_HISTORY.append({**previous, "ended_utc": ended.isoformat(),
            "duration_seconds": round(max(0.0, time.monotonic() - previous["started_monotonic"]), 3),
            "status": "COMPLETED"})
    _COMPACT_ACTIVE_STAGE = {"stage": str(name), "started_utc": started_utc,
        "stage_budget_seconds": int(seconds), "started_monotonic": time.monotonic()}
    report_path = os.environ.get("SCREENER_STAGE_REPORT_PATH", "").strip()
    # Do not put the process-local clock value in the saved report.
    saved_history = [{key: value for key, value in stage.items() if key != "started_monotonic"}
                     for stage in _COMPACT_STAGE_HISTORY]
    saved_active = {key: value for key, value in _COMPACT_ACTIVE_STAGE.items()
                    if key != "started_monotonic"}
    if report_path:
        try:
            atomic_json(report_path, {"schema_version": 1, "stages": saved_history,
                                      "current_stage": saved_active})
        except OSError:
            pass  # Optional reporting must not stop data collection.
    atomic_json(checkpoint, {"stage": name, "started_utc": started_utc,
                            "stage_budget_seconds": seconds})
    print(f"Compact stage: {name}; budget {seconds}s", flush=True)


class DiscoveryChanged(RuntimeError):
    """A live provider query changed membership between pages."""


def consistent_quotes(screen, query, checkpoint):
    """Retry large paging changes once, preserving both attempts."""
    for attempt in range(2):
        try:
            return paged_quotes(screen, query, checkpoint)
        except DiscoveryChanged:
            if attempt:
                raise
            path = Path(checkpoint)
            if path.exists():
                atomic_json(path.with_suffix(".attempt1.json"), json.loads(path.read_text()))
            print("Compact discovery: provider total changed; discarding pages and restarting once", flush=True)


def paged_quotes(screen, query, checkpoint):
    """Traverse live results with bounded churn and unique, checkpointed rows."""
    quotes, total, latest_total, seen = [], None, None, set()
    raw_count = duplicates_skipped = 0
    drift_seen = False
    while latest_total is None or raw_count < latest_total:
        reply = screen(query, offset=raw_count, size=250, sortField="ticker", sortAsc=True)
        if not isinstance(reply, dict) or not isinstance(reply.get("total"), int):
            raise RuntimeError("Discovery did not supply a verifiable total")
        if total is None:
            total = reply["total"]
        latest_total = reply["total"]
        drift_seen = drift_seen or latest_total != total
        if latest_total <= 0:
            raise RuntimeError("Discovery empty")
        drift_limit = max(10, math.ceil(total * .01))
        if abs(latest_total - total) > drift_limit:
            raise DiscoveryChanged(f"Discovery total changed from {total} to {latest_total} at offset {raw_count}")
        page = reply.get("quotes") or []
        if not page or len(page) > 250:
            raise RuntimeError("Discovery pagination incomplete/inconsistent")
        page_symbols = [q.get("symbol") for q in page if isinstance(q, dict)]
        if len(page_symbols) != len(page) or not all(page_symbols) or len(set(page_symbols)) != len(page_symbols):
            raise RuntimeError("Discovery page has missing or duplicate symbols")
        for quote in page:
            ticker = quote.get("symbol")
            if not ticker:
                raise RuntimeError("Discovery missing symbol")
            if ticker in seen:
                duplicates_skipped += 1
                if duplicates_skipped > drift_limit:
                    raise DiscoveryChanged("Discovery overlap exceeded bounded live churn")
                continue
            seen.add(ticker)
            quotes.append(quote)
        raw_count += len(page)
        atomic_json(checkpoint, {"status": "IN_PROGRESS", "collected_utc": datetime.now(timezone.utc).isoformat(),
                                "reported_total": latest_total,
                                "initial_reported_total": total, "completed_quotes": len(quotes),
                                "raw_quotes_seen": raw_count, "duplicates_skipped": duplicates_skipped,
                                "one_row_drift": drift_seen or duplicates_skipped > 0,
                                "quotes": quotes})
        print(f"Compact discovery: {len(quotes)} unique quotes; provider reports {latest_total}", flush=True)
    if abs(len(quotes) - latest_total) > drift_limit:
        raise DiscoveryChanged(f"Unique quote count {len(quotes)} does not match provider total {latest_total}")
    atomic_json(checkpoint, {"status": "COMPLETE", "collected_utc": datetime.now(timezone.utc).isoformat(),
                            "reported_total": latest_total,
                            "initial_reported_total": total, "completed_quotes": len(quotes),
                            "raw_quotes_seen": raw_count, "duplicates_skipped": duplicates_skipped,
                            "one_row_drift": drift_seen or duplicates_skipped > 0,
                            "quotes": quotes})
    return quotes


def recover_discovery(checkpoint, session, error):
    """Keep returned records after interruption; never certify full coverage."""
    path = Path(checkpoint)
    record = json.loads(path.read_text())
    quotes = record.get("quotes")
    if (record.get("status") not in {"IN_PROGRESS", "COMPLETE"}
            or not isinstance(quotes, list) or not quotes
            or not record.get("collected_utc")):
        raise ValueError("No usable discovery checkpoint")
    tickers = [q.get("symbol") for q in quotes if isinstance(q, dict)]
    if len(tickers) != len(quotes) or not all(tickers) or len(set(tickers)) != len(tickers):
        raise ValueError("Invalid discovery checkpoint symbols")
    record.update(status="PARTIAL", session=session,
        source="Yahoo EquityQuery partial checkpoint",
        completeness="PARTIAL_DISCOVERY_COVERAGE_UNKNOWN",
        interruption_type=type(error).__name__)
    atomic_json(path, record)
    return record


def deterministic_candidate_sample(frame, limit):
    """Choose a repeatable, ticker-independent sample for a capped live test."""
    if limit is None or len(frame) <= limit:
        return frame.copy()
    if limit <= 0 or "Yahoo Ticker" not in frame:
        raise ValueError("A positive test limit and Yahoo Ticker column are required")
    order = frame["Yahoo Ticker"].astype(str).map(
        lambda symbol: hashlib.sha256(symbol.encode("utf-8")).hexdigest())
    chosen = order.sort_values(kind="stable").index[:limit]
    return frame.loc[chosen].sort_values("Yahoo Ticker", kind="stable").copy()


def build_first_pass_query(query_type, profile):
    """Build Yahoo's inexpensive first pass from the active profile."""
    yahoo_exchanges = {"NASDAQ": ("NMS", "NGM", "NCM"), "NYSE": ("NYQ",)}
    exchanges = [code for exchange in profile["exchanges"] for code in yahoo_exchanges[exchange]]
    clauses = [query_type("eq", ["region", "us"]), query_type("is-in", ["exchange", *exchanges])]
    if profile["min_market_cap"] is not None:
        clauses.append(query_type("gte", ["intradaymarketcap", profile["min_market_cap"]]))
    if profile["max_market_cap"] is not None:
        clauses.append(query_type("lte", ["intradaymarketcap", profile["max_market_cap"]]))
    if profile["min_price"] is not None:
        clauses.append(query_type("gt", ["intradayprice", profile["min_price"]]))
    if profile["min_average_volume"] is not None:
        clauses.append(query_type("gt", ["avgdailyvol3m", profile["min_average_volume"]]))
    return query_type("and", clauses)


def discovery_frame(record, session):
    if record.get("status") not in {"COMPLETE", "PARTIAL"} or record.get("session") != session:
        raise ValueError("Fresh complete discovery for target session required")
    quotes = record["quotes"]
    if record["status"] == "COMPLETE" and abs(len(quotes) - record["reported_total"]) > max(10, math.ceil(record["reported_total"] * .01)):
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
    from .finviz_export import long_term_display
    from .news_history import NEWS_USER_COLUMNS, NEWS_BUCKETS, WEEKLY_DIGEST_COLUMNS
    pct_fields = set(reference["percent_columns"])
    provenance_columns = [bucket[field] for bucket in NEWS_BUCKETS
                          for field in ("url", "source", "provenance")]
    provenance_columns += ["Daily Digest AI Status", "Daily Digest Method", "Daily Digest Provider"]
    financial_prefixes = ('Revenue Surprise ', 'EPS Growth This Year ', 'LT Debt/Equity ',
                         'Total Debt/Equity ', 'Insider Transactions ', 'Institutional Transactions ',
                         'Analyst Recom ', 'EPS Surprise ', 'Financial Detail ',
                         'Insider Form4 Net P/S Activity ', 'Institutional Holder Sample Transactions ')
    provenance_columns += [name for name in frame if name.startswith(financial_prefixes)]
    provenance_columns += [field + " " + suffix
        for field in ("Shares Float", "Insider Ownership", "Institutional Ownership", "Short Float", "Short Ratio")
        for suffix in ("Source", "Status", "Retrieved At", "Source Date", "Available At UTC", "Snapshot Basis")
        if field + " " + suffix in frame]
    estimates = ['Insider Form4 Net P/S Activity % Est', 'Institutional Holder Sample Transactions % Est']
    provenance_columns += [name for name in estimates if name in frame]
    pct_fields.update(estimates)
    columns = list(dict.fromkeys(list(reference["columns"]) + list(NEWS_USER_COLUMNS) + list(WEEKLY_DIGEST_COLUMNS) + provenance_columns))
    for field in columns:
        if field == "No.":
            out[field] = range(1, len(frame) + 1)
        elif field in INCOMPATIBLE:
            out[field] = ""
        else:
            values = frame.get(ALIASES.get(field, field), pd.Series("", index=frame.index)).copy()
            if field in {'Insider Transactions', 'Institutional Transactions'}:
                from .finviz_export import transaction_values_supported
                values = values.where(transaction_values_supported(frame, field), '')
            if field in SCALE:
                values = pd.to_numeric(values, errors="coerce") / SCALE[field]
            if field in pct_fields:
                numbers = pd.to_numeric(values, errors="coerce")
                values = numbers.map(lambda x: f"{x:.2f}%" if pd.notna(x) and math.isfinite(x) else "")
            out[field] = values.replace([float("inf"), float("-inf")], float("nan"))
    new_fields = long_term_display(frame).drop(columns=out.columns, errors="ignore")
    return pd.concat([out, new_fields], axis=1)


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
