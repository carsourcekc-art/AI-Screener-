"""Finviz-shaped delivery export for the 2026-10-30 reference CSV.

The input is the retained internal frame: percentage fields are percentage
points, and scale fields are in base units (USD, shares, or shares per day).
This module only formats and selects fields; it does not calculate missing
financial, market, or all-time range values.
"""
from __future__ import annotations

from datetime import date, datetime
import math
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd

from .finviz_backup import LONG_TERM_FIELDS, LONG_TERM_PERCENT_FIELDS, LONG_TERM_RATIOS
from .share_supply import DIVIDEND_GROWTH, EVENT_AMOUNT_FIELDS, REPORTED_SHARES, SHARE_CHANGE_FIELDS, SHARE_SUPPLY_FIELDS


FINVIZ_COLUMNS = (
    "No.", "Ticker", "Company", "Sector", "Industry", "Market Cap",
    "EPS (ttm)", "EPS Next Q", "EPS Growth This Year",
    "Sales Growth Quarter Over Quarter", "EPS Growth Quarter Over Quarter",
    "Sales", "EPS Surprise", "Revenue Surprise", "EV/EBITDA",
    "Shares Float", "Float %", "Insider Ownership", "Insider Transactions",
    "Institutional Ownership", "Institutional Transactions", "Short Float",
    "Short Ratio", "Short Interest", "Current Ratio", "Quick Ratio",
    "LT Debt/Equity", "Total Debt/Equity", "Gross Margin", "Operating Margin",
    "Profit Margin", "Performance (4 Hours)", "Performance (Week)",
    "Performance (Month)", "Performance (Quarter)", "Performance (Half Year)",
    "Performance (YTD)", "Performance (Year)", "Beta", "Average True Range",
    "Volatility (Week)", "Volatility (Month)", "20-Day Simple Moving Average",
    "50-Day Simple Moving Average", "200-Day Simple Moving Average",
    "50-Day High", "50-Day Low", "52-Week High", "52-Week Low",
    "All-Time High", "All-Time Low", "Relative Strength Index (14)",
    "Earnings Date", "Change from Open", "Gap", "Analyst Recom",
    "Average Volume", "Relative Volume", "Volume", "Trades", "Prev Close",
    "Open", "High", "Low", "Price", "Change", "After-Hours Close",
    "After-Hours Change", "After-Hours Volume", "News Time", "News Title",
    "Daily Digest",
)

# The reference stores these values as percentage points with a percent sign.
PERCENT_COLUMNS = frozenset({
    *LONG_TERM_PERCENT_FIELDS, DIVIDEND_GROWTH, *SHARE_CHANGE_FIELDS.values(),
    "EPS Growth This Year", "Sales Growth Quarter Over Quarter",
    "EPS Growth Quarter Over Quarter", "EPS Surprise", "Revenue Surprise",
    "Float %", "Insider Ownership", "Insider Transactions",
    "Institutional Ownership", "Institutional Transactions", "Short Float",
    "Gross Margin", "Operating Margin", "Profit Margin",
    "Performance (4 Hours)", "Performance (Week)", "Performance (Month)",
    "Performance (Quarter)", "Performance (Half Year)", "Performance (YTD)",
    "Performance (Year)", "Volatility (Week)", "Volatility (Month)",
    "20-Day Simple Moving Average", "50-Day Simple Moving Average",
    "200-Day Simple Moving Average", "50-Day High", "50-Day Low",
    "52-Week High", "52-Week Low", "All-Time High", "All-Time Low",
    "Change from Open", "Gap", "Change", "After-Hours Change",
})

# Internal input units match the collector's base values. Scaled values are
# converted to the units represented in the reference CSV.
SCALES = {
    "Market Cap": 1_000_000,
    "Sales": 1_000_000,
    "Shares Float": 1_000_000,
    "Short Interest": 1_000_000,
    "Average Volume": 1_000,
}

DECIMAL_2_COLUMNS = frozenset({
    *SCALES, *LONG_TERM_RATIOS,
    "EPS (ttm)", "EPS Next Q", "EV/EBITDA", "Short Ratio", "Current Ratio",
    "Quick Ratio", "LT Debt/Equity", "Total Debt/Equity", "Beta",
    "Average True Range", "Relative Strength Index (14)", "Analyst Recom",
    "Relative Volume", "Prev Close", "Open", "High", "Low", "Price",
    "After-Hours Close",
})
INTEGER_COLUMNS = frozenset({"Volume", "Trades", "After-Hours Volume", REPORTED_SHARES,
                             *EVENT_AMOUNT_FIELDS.values()})
ALIASES = {"Revenue Surprise": ("Revenue Surprise %",)}
OWNERSHIP_TRANSACTION_FIELDS = {
    "Insider Transactions": "Percent change in total insider ownership",
    "Institutional Transactions": "Percent change in total institutional ownership",
}
_FINVIZ_TRANSACTION_STATUS = "FINVIZ_REPORTED_OWNERSHIP_CHANGE_PERIOD_UNKNOWN"
_FINVIZ_TRANSACTION_SOURCE = "Finviz (finvizfinance scraper)"
_FINVIZ_HELP_URL = "https://finviz.com/help/screener"
_RANGE_FIELDS = {
    "All-Time High": "High",
    "All-Time Low": "Low",
    "All-Time High Date": "High Date",
    "All-Time Low Date": "Low Date",
}
_RANGE_PERIOD_FIELD = "All-Time High/Low Period"
_RANGE_SOURCE_FIELD = "All-Time High/Low Source"

_MISSING_TEXT = frozenset({"", "-", "--", "n/a", "na", "null", "none"})


def _is_missing(value) -> bool:
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        pass
    return isinstance(value, str) and value.strip().lower() in _MISSING_TEXT


def _source_values(frame: pd.DataFrame, field: str) -> pd.Series:
    """Resolve explicit aliases without ever treating five-year ranges as all-time."""
    candidates = (field, *ALIASES.get(field, ()))
    result = pd.Series(pd.NA, index=frame.index, dtype="object")
    for candidate in candidates:
        if candidate not in frame.columns:
            continue
        values = frame[candidate]
        use = result.map(_is_missing) & ~values.map(_is_missing)
        result.loc[use] = values.loc[use]
    return result


def _number(value):
    if _is_missing(value) or isinstance(value, bool):
        return None
    text = str(value).strip().replace(",", "")
    if text.endswith("%"):
        text = text[:-1].strip()
    try:
        number = float(text)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _finviz_quote_matches(value, ticker) -> bool:
    if _is_missing(value) or _is_missing(ticker):
        return False
    try:
        parsed = urlparse(str(value).strip())
        symbols = parse_qs(parsed.query).get("t", [])
    except (TypeError, ValueError):
        return False
    return (
        parsed.scheme.lower() == "https"
        and (parsed.hostname or "").lower() == "finviz.com"
        and parsed.path == "/quote.ashx"
        and len(symbols) == 1
        and symbols[0].strip().upper() == str(ticker).strip().upper()
    )


def transaction_values_supported(frame: pd.DataFrame, field: str) -> pd.Series:
    """Mask unsupported ownership-transaction claims before either export.

    Existing independently verified position changes keep their original
    status. The direct Finviz snapshot status is accepted only when its
    per-field source, definition, help URL, and quote URL match the recorded
    Finviz provenance. Estimates and other statuses remain blank.
    """
    if field not in OWNERSHIP_TRANSACTION_FIELDS:
        raise ValueError(f"Unsupported ownership transaction field: {field}")
    index = frame.index
    status = frame.get(field + " Status", pd.Series("", index=index)).fillna("").astype(str)
    legacy = status.eq("OK_EXPLICIT_TOTAL_POSITION_CHANGE")
    expected_definition = OWNERSHIP_TRANSACTION_FIELDS[field]
    source = frame.get(field + " Source", pd.Series("", index=index)).fillna("").astype(str)
    definition = frame.get(field + " Source Definition", pd.Series("", index=index)).fillna("").astype(str)
    definition_url = frame.get(field + " Definition URL", pd.Series("", index=index)).fillna("").astype(str)
    source_url = frame.get(field + " Source URL", pd.Series("", index=index)).fillna("").astype(str)
    ticker = frame.get("Ticker", pd.Series("", index=index)).fillna("").astype(str)
    matching_quote = pd.Series(
        [_finviz_quote_matches(url, symbol) for url, symbol in zip(source_url, ticker)],
        index=index,
        dtype=bool,
    )
    direct = (
        status.eq(_FINVIZ_TRANSACTION_STATUS)
        & source.isin([_FINVIZ_TRANSACTION_SOURCE, "Finviz (public quote page)"])
        & definition.eq(expected_definition)
        & definition_url.eq(_FINVIZ_HELP_URL)
        & matching_quote
    )
    return legacy | direct


def _period_kind(value) -> str:
    """Classify explicit all-time range basis metadata conservatively."""
    if _is_missing(value):
        return "unsupported"
    text = " ".join(str(value).strip().lower().replace("-", " ").split())
    if text in {"all time", "lifetime", "full lifetime", "since inception"}:
        return "all_time"
    if re.search(r"\b(?:5|five)\s*years?\b|\b5y\b", text):
        return "five_year"
    return "unsupported"


def _range_period_kinds(frame: pd.DataFrame) -> pd.Series:
    if _RANGE_PERIOD_FIELD not in frame:
        return pd.Series("unsupported", index=frame.index, dtype="object")
    return frame[_RANGE_PERIOD_FIELD].map(_period_kind)


def _format_value(field: str, value, *, input_format: str = "raw"):
    if field in PERCENT_COLUMNS:
        number = _number(value)
        return f"{number:.2f}%" if number is not None else ""
    if field in SCALES or field in DECIMAL_2_COLUMNS:
        number = _number(value)
        if number is None:
            return ""
        if field in SCALES and input_format == "raw":
            number /= SCALES[field]
        return f"{number:.2f}"
    if field in INTEGER_COLUMNS:
        number = _number(value)
        if number is None:
            return ""
        return str(int(number)) if number >= 0 and number.is_integer() else ""
    return "" if _is_missing(value) else value


def long_term_display(frame):
    """Append only fields carried by the current run, preserving old CSV contracts."""
    return pd.DataFrame({
        field: frame[field].map(lambda value: _format_value(field, value))
        for field in (*LONG_TERM_FIELDS, *SHARE_SUPPLY_FIELDS) if field in frame
    }, index=frame.index)


def _date_display(value, *, news: bool = False) -> str:
    """Render known ET date/time precision without inventing missing times."""
    if _is_missing(value) or isinstance(value, (bool, int, float)):
        return ""
    text = str(value).strip()
    date_only = (isinstance(value, date) and not isinstance(value, datetime)) or bool(
        re.fullmatch(r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}", text))
    if text.endswith(" ET"):
        text = text[:-3]
    try:
        stamp = pd.Timestamp(text)
    except (TypeError, ValueError, OverflowError):
        return ""
    if pd.isna(stamp):
        return ""
    if stamp.tzinfo is not None:
        stamp = stamp.tz_convert("America/New_York")
    if news:
        return stamp.strftime("%Y-%m-%d" if date_only else "%Y-%m-%d %H:%M:%S")
    day = f"{stamp.month}/{stamp.day}/{stamp.year}"
    if date_only:
        return day
    return f"{day} {stamp.hour % 12 or 12}:{stamp.minute:02d}:{stamp.second:02d} {'AM' if stamp.hour < 12 else 'PM'}"


def finviz_compatible_exports(frame: pd.DataFrame, *, input_format: str = "raw") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return `(screener, extras)` views in the reference row order.

    `screener` has exactly the 72 reference columns. `extras` starts with
    Ticker and retains every non-reference input column, including source
    metadata and five-year range values. Primary all-time percentages use only
    explicit distance fields with lifetime period metadata; raw high/low prices
    remain in extras under names that identify their range and units.
    """
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("frame must be a pandas DataFrame")
    if frame.columns.duplicated().any():
        raise ValueError("Input columns must be unique")
    if input_format not in {"raw", "legacy"}:
        raise ValueError("input_format must be 'raw' or 'legacy'")

    period_kinds = _range_period_kinds(frame)
    out = pd.DataFrame(index=frame.index)
    for field in FINVIZ_COLUMNS:
        if field == "No.":
            out[field] = [str(i) for i in range(1, len(frame) + 1)]
            continue
        # In particular, these fields intentionally have no 5-year aliases.
        values = _source_values(frame, field)
        if field in {"All-Time High", "All-Time Low"}:
            # The primary reference columns are percentage distances. Raw
            # collector high/low values are price levels and must never be
            # formatted into those percentage columns.
            values = _source_values(frame, f"From {field} %")
            values = values.where(period_kinds.eq("all_time"), "")
        if field in OWNERSHIP_TRANSACTION_FIELDS:
            values = values.where(transaction_values_supported(frame, field), "")
        if field == "Earnings Date":
            out[field] = values.map(_date_display)
        elif field == "News Time":
            original = _source_values(frame, "News Published At")
            values = original.where(~original.map(_is_missing), values)
            out[field] = values.map(lambda value: _date_display(value, news=True))
        else:
            out[field] = values.map(lambda value: _format_value(field, value, input_format=input_format))

    # The collector's legacy fields were named All-Time although their explicit
    # period identifies a rolling five-year range. Keep those measurements in
    # extras with a truthful range name, never with the all-time label.
    range_extras = pd.DataFrame(index=frame.index)
    needs_range_export = period_kinds.ne("all_time")
    for original, suffix in _RANGE_FIELDS.items():
        if original not in frame.columns:
            continue
        if suffix in {"High", "Low"} and period_kinds.eq("all_time").any():
            name = f"All-Time {suffix} Price"
            if name not in frame:
                values = frame[original].where(period_kinds.eq("all_time"), "")
                range_extras[name] = values
        if period_kinds.eq("five_year").any():
            name = f"5-Year {suffix}"
            mask = period_kinds.eq("five_year")
            values = frame[original].where(mask, "")
            # These legacy fields are prices. Preserve their original units,
            # and never overwrite an existing explicitly named 5-year value.
            if name not in frame:
                range_extras[name] = values
        if period_kinds.eq("unsupported").any():
            name = f"Reported {suffix}"
            mask = period_kinds.eq("unsupported")
            values = frame[original].where(mask, "")
            range_extras[name] = values
        # When the period is explicitly all-time or absent, dates remain useful
        # alongside their supported high/low percentages.
        if suffix.endswith("Date"):
            name = "All-Time " + suffix if (period_kinds.eq("all_time")).any() else ""
            if name:
                mask = period_kinds.eq("all_time")
                range_extras[name] = frame[original].where(mask, "")

    if _RANGE_PERIOD_FIELD in frame and needs_range_export.any():
        range_extras["Reported Range Period"] = frame[_RANGE_PERIOD_FIELD]
    if _RANGE_SOURCE_FIELD in frame and needs_range_export.any():
        range_extras["Reported Range Source"] = frame[_RANGE_SOURCE_FIELD]

    reserved_range_columns = set(_RANGE_FIELDS) | {_RANGE_PERIOD_FIELD, _RANGE_SOURCE_FIELD}
    extra_columns = [column for column in frame.columns
                     if column not in FINVIZ_COLUMNS and column != "No."
                     and not (column in reserved_range_columns and needs_range_export.any())]
    extra_columns = list(dict.fromkeys((["Ticker"] if "Ticker" in frame else []) + extra_columns))
    extras = frame.loc[:, extra_columns].copy()
    if "Ticker" not in extras:
        extras.insert(0, "Ticker", "")
    if not range_extras.empty:
        # Build hundreds of provenance fields in one operation; repeated column
        # insertion fragments the full research frame and emits warning floods.
        range_extras = range_extras.loc[:, ~range_extras.columns.isin(extras.columns)]
        extras = pd.concat([extras, range_extras], axis=1)

    return out.reset_index(drop=True), extras.reset_index(drop=True)


def _atomic_replace_csv(path: Path, frame: pd.DataFrame) -> None:
    """Atomically replace a mutable CSV after fully writing its bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = frame.to_csv(index=False, na_rep="").encode("utf-8")
    fd, temporary_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def finviz_frame(frame: pd.DataFrame, *, input_format: str = "raw") -> pd.DataFrame:
    """Reference display with Mike's five-year range replacement."""
    from .news_digest import DIGEST_WARNING_LABELS
    from .digest_runtime import FALLBACK_LABELS, digest_provenance

    primary = finviz_compatible_exports(frame, input_format=input_format)[0]
    primary = primary.rename(columns={"All-Time High": "5-Year High",
                                      "All-Time Low": "5-Year Low"})
    for side in ("High", "Low"):
        field = f"5-Year {side}"
        distances = _source_values(frame, f"From {field} %").map(_number)
        # Explicit range inputs are price levels. Fill a missing distance from
        # the same row's price, never from a lifetime range or a percent string.
        levels = _source_values(frame, field).map(
            lambda value: None if isinstance(value, str) and value.strip().endswith("%")
            else _number(value))
        prices = _source_values(frame, "Price").map(_number)
        values = []
        for distance, level, price in zip(distances, levels, prices):
            if pd.isna(distance) and pd.notna(level) and level > 0 and pd.notna(price) and price > 0:
                distance = 100 * (price / level - 1)
            values.append(f"{distance:.2f}%" if pd.notna(distance) and math.isfinite(distance) else "")
        primary[field] = values
    # Only the primary delivery changes; the reference/legacy export above
    # retains News Time, News Title and Daily Digest for existing consumers.
    primary = primary.drop(columns=["News Time", "News Title", "Daily Digest"])
    from .news_history import NEWS_BUCKETS, news_slot
    for week, bucket in enumerate(NEWS_BUCKETS, 1):
        for number in range(1, 5):
            slot = news_slot(bucket, number)
            label = f"News {week}w" + ("" if number == 1 else f" {number}")
            for suffix, key in (("", "title"), (" URL", "url"), (" Date", "date"), (" Days Old", "days")):
                if number == 1 and key != "url":
                    continue
                primary[label + suffix] = ["" if _is_missing(value) else value
                                           for value in _source_values(frame, slot[key])]
    for week, bucket in enumerate(NEWS_BUCKETS, 1):
        prefix = f"Digest {week}w"
        for target, source in ((f"News {week}w", bucket["title"]),
                               (f"News {week}w Date", bucket["date"]),
                               (f"News {week}w Days Old", bucket["days"]),
                               (prefix, prefix)):
            values = _source_values(frame, source)
            if target == prefix:
                # A legacy Daily Digest may have used a different lookback.
                # Only explicitly bucketed generated/extractive text belongs here.
                methods = _source_values(frame, prefix + " Method")
                providers = _source_values(frame, prefix + " Provider")
                valid = pd.Series([digest_provenance(method, provider)
                                   for method, provider in zip(methods, providers)],
                                  index=values.index, dtype=bool)
                values = values.where(valid, "")
                statuses = _source_values(frame, prefix + " AI Status")
                labels = {**DIGEST_WARNING_LABELS, **FALLBACK_LABELS}
                primary[target] = [
                    "" if _is_missing(value) else f"[{label}] {value}" if label else value
                    for value, label in zip(values, statuses.map(labels).fillna(""))
                ]
            else:
                primary[target] = ["" if _is_missing(value) else value for value in values]
    return pd.concat([primary, long_term_display(frame)], axis=1)


def details_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Every source column, unchanged in original units and full precision."""
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("frame must be a pandas DataFrame")
    if frame.columns.duplicated().any():
        raise ValueError("Input columns must be unique")
    return frame.copy(deep=True).reset_index(drop=True)


def write_finviz_exports(directory, frame: pd.DataFrame, *, immutable: bool = True,
                        input_format: str = "raw") -> tuple[Path, Path]:
    """Write the weekly-news `finviz.csv` and Ticker-keyed `screener_details.csv`.

    Immutable writes use the compact export's no-overwrite helper; mutable
    writes use a flushed temporary file followed by atomic replacement.
    Returns `(primary_path, details_path)`.
    """
    output = Path(directory)
    output.mkdir(parents=True, exist_ok=True)
    primary = finviz_frame(frame, input_format=input_format)
    extras = details_frame(frame)
    primary_path = output / "finviz.csv"
    details_path = output / "screener_details.csv"
    if immutable:
        from .compact import immutable_csv

        immutable_csv(primary_path, primary)
        immutable_csv(details_path, extras)
    else:
        _atomic_replace_csv(primary_path, primary)
        _atomic_replace_csv(details_path, extras)
    import hashlib
    from .compact import atomic_json
    atomic_json(output / "finviz_export_report.json", {
        "reference": "1030smuni.csv", "input_format": input_format,
        "primary_csv": primary_path.name, "details_csv": details_path.name,
        "rows": len(frame), "columns": len(primary.columns),
        "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in (primary_path, details_path)},
        "details_units": "Original source units and full precision",
        "coverage": {field: int(primary[field].astype(str).str.strip().ne("").sum())
                     for field in primary},
        "limits": ["Formatting does not certify Finviz provider values or formulas",
                   "Primary range fields use five year distances; source prices remain in details",
                   "Date-only evidence remains date-only; no time is invented"],
    })
    return primary_path, details_path


__all__ = [
    "FINVIZ_COLUMNS", "PERCENT_COLUMNS", "finviz_compatible_exports",
    "transaction_values_supported", "finviz_frame", "details_frame", "write_finviz_exports",
]
