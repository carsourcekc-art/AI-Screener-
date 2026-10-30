"""Institutional holder-sample estimates; no ticker policies or network calls.

These are explicitly sample-only and must never populate total institutional
ownership transaction fields.
"""
from __future__ import annotations

import math
import pandas as pd

INSTITUTIONAL_SCHEMA_VERSION = 1
INSTITUTIONAL_FIELDS = [
    'Institutional Holder Sample Transactions % Est',
    'Institutional Transactions % Est', 'Institutional Transactions Source',
    'Institutional Transactions Basis', 'Institutional Transactions Status',
    'Institutional Transactions Report Date', 'Institutional Transactions Holder Count',
    'Institutional Transactions Retrieved At',
]
BASIS = ('Yahoo listed institutional-holder sample, not total institutional ownership; '
         'same reported date; implied prior positions from reported changes; '
         'exited/unlisted holders and filing availability unavailable; not historical backtest data')


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def _date(value):
    # Avoid treating numeric epoch values as nanoseconds or None as today's date.
    if value is None or isinstance(value, (int, float, bool)):
        return None
    try:
        stamp = pd.Timestamp(value)
        return None if pd.isna(stamp) else stamp.date()
    except (TypeError, ValueError, OverflowError):
        return None


def _change(value, column):
    if isinstance(value, str) and value.strip().endswith('%'):
        number = _number(value.strip()[:-1])
        return None if number is None else number / 100
    # yfinance preserves Yahoo's raw pctChange value (formatted=false).
    # Only this known schema supports bare numeric fractions. Other numeric
    # aliases require explicit units; magnitude is never a unit detector.
    return _number(value) if column == 'pctChange' else None


def institutional_transactions(table, target_date, retrieved_at=None):
    result = {field: float('nan') for field in INSTITUTIONAL_FIELDS}
    result.update({'Institutional Transactions Source': 'Yahoo institutional holders',
                   'Institutional Transactions Basis': BASIS,
                   'Institutional Transactions Status': 'SOURCE_UNAVAILABLE',
                   'Institutional Transactions Retrieved At': retrieved_at})
    if table is None:
        return result
    table = table.copy() if isinstance(table, pd.DataFrame) else pd.DataFrame(table)
    if table.empty:
        result['Institutional Transactions Status'] = 'NO_LISTED_HOLDER_DATA'
        return result
    aliases = {
        'shares': ['Shares', 'Position', 'shares'],
        'change': ['pctChange', '% Change', 'Percent Change', 'Change %'],
        'date': ['Date Reported', 'Report Date'],
        'holder': ['Holder', 'organization'],
    }
    columns = {key: next((c for c in choices if c in table), None) for key, choices in aliases.items()}
    if any(value is None for value in columns.values()):
        result['Institutional Transactions Status'] = 'REQUIRED_HOLDER_COLUMNS_UNAVAILABLE'
        return result
    cutoff = _date(target_date)
    if cutoff is None:
        result['Institutional Transactions Status'] = 'INVALID_ASOF_DATE'
        return result
    records = []
    for _, row in table.iterrows():
        holder = row[columns['holder']]
        holder = str(holder).strip().casefold() if pd.notna(holder) else ''
        if not holder:
            result['Institutional Transactions Status'] = 'HOLDER_IDENTITY_UNAVAILABLE'
            return result
        report_date = _date(row[columns['date']])
        if report_date is None:
            result['Institutional Transactions Status'] = 'REPORT_DATE_UNAVAILABLE'
            return result
        if report_date > cutoff:
            result['Institutional Transactions Status'] = 'FUTURE_REPORT_DATE'
            return result
        if (cutoff - report_date).days > 200:
            result['Institutional Transactions Status'] = 'STALE_REPORT_DATE'
            return result
        shares = _number(row[columns['shares']])
        change = _change(row[columns['change']], columns['change'])
        if shares is None or shares < 0:
            result['Institutional Transactions Status'] = 'SHARE_AMOUNT_UNAVAILABLE_OR_INVALID'
            return result
        if change is None:
            result['Institutional Transactions Status'] = 'CHANGE_AMOUNT_OR_UNITS_UNAVAILABLE'
            return result
        if change <= -1:
            result['Institutional Transactions Status'] = 'PRIOR_POSITION_UNRECOVERABLE'
            return result
        prior = shares / (1 + change)
        if not math.isfinite(prior):
            result['Institutional Transactions Status'] = 'PRIOR_POSITION_UNRECOVERABLE'
            return result
        records.append((holder, report_date, shares, change, prior))
    dates = {row[1] for row in records}
    if len(dates) != 1:
        result['Institutional Transactions Status'] = 'MIXED_REPORT_DATES'
        return result
    holders = {}
    for row in records:
        if row[0] in holders and holders[row[0]] != row:
            result['Institutional Transactions Status'] = 'CONFLICTING_DUPLICATE_HOLDER'
            return result
        holders[row[0]] = row
    records = list(holders.values())
    result['Institutional Transactions Holder Count'] = len(records)
    result['Institutional Transactions Report Date'] = next(iter(dates)).isoformat()
    try:
        current = math.fsum(row[2] for row in records)
        prior = math.fsum(row[4] for row in records)
        estimate = (current / prior - 1) * 100 if prior > 0 else float('nan')
    except (OverflowError, ZeroDivisionError):
        estimate = float('nan')
    if not math.isfinite(estimate):
        result['Institutional Transactions Status'] = 'PRIOR_POSITION_UNRECOVERABLE'
        return result
    result['Institutional Transactions % Est'] = estimate
    result['Institutional Holder Sample Transactions % Est'] = estimate
    result['Institutional Transactions Status'] = 'OK_LISTED_HOLDER_SAMPLE'
    return result


def institutional_cached_result(record, target_date):
    """Re-evaluate saved raw inputs for this as-of date; preserve other facts.

    None means a field-only refresh is needed, not a full cache purge.
    """
    if not isinstance(record, dict) or record.get('institutional_schema_version') != INSTITUTIONAL_SCHEMA_VERSION:
        return None
    data = record.get('data')
    if not isinstance(data, dict) or 'institutional_holder_input' not in record:
        return None
    result = dict(data)
    raw = record['institutional_holder_input']
    if raw is not None:
        result.update(institutional_transactions(raw, target_date,
                      data.get('Institutional Transactions Retrieved At', record.get('updated_at'))))
    else:
        # Retain checked missing/error statuses; never resurrect cached numbers
        # without the raw source required to re-evaluate dates and units.
        result['Institutional Transactions % Est'] = float('nan')
        result['Institutional Holder Sample Transactions % Est'] = float('nan')
    return result
