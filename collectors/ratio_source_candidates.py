"""Dated ratio candidates from the scanner payload already fetched by the collector.

The current snapshot is eligible only when its quote session matches the requested
session. Earnings release dates are availability proxies, not SEC filing dates.
No requests, cache refreshes, or Total Debt/Equity changes occur here.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math

import pandas as pd

from field_enrichment import iso_day, number, symbol


RATIO_TV_COLUMNS = ('quick_ratio_fq', 'long_term_debt_to_equity_fq',
                    'long_term_debt_fq', 'shrhldrs_equity_fq')
RATIO_FIELDS = {
    'Quick Ratio': ('quick_ratio_fq',
        '(Total current assets - inventories) / total current liabilities; '
        'TradingView reported FQ ratio; components unavailable from scanner',
        'tradingview_current_assets_less_inventory_over_current_liabilities_fq_v1'),
    'LT Debt/Equity': ('long_term_debt_to_equity_fq',
        'TradingView long_term_debt_fq / shrhldrs_equity_fq; reported FQ ratio; '
        'lease/equity scope follows provider',
        'tradingview_long_term_debt_over_equity_fq_v1'),
}


def _timestamp(value):
    try:
        stamp = pd.Timestamp(value)
        if pd.isna(stamp) or stamp.tzinfo is None:
            return None
        return stamp.tz_convert('UTC')
    except (TypeError, ValueError, OverflowError):
        return None


def tradingview_ratio_candidate(values, metadata, field, session_date, cutoff, *, industry=''):
    """Validate current scanner identity and dates before exposing a finite value."""
    result = {'status': 'MISSING_CANDIDATE'}
    if field not in RATIO_FIELDS or not isinstance(values, dict) or not isinstance(metadata, dict):
        return result
    column, basis, definition = RATIO_FIELDS[field]
    result.update(column=column, basis=basis, definition_version=definition)
    value = number(values.get(column))
    if value is None:
        return result
    if field == 'Quick Ratio' and ('bank' in str(industry).casefold() or value < 0):
        result['status'] = 'NOT_APPLICABLE_OR_INVALID_QUICK_RATIO'
        return result
    if field == 'LT Debt/Equity' and any(key in values for key in ('long_term_debt_fq', 'shrhldrs_equity_fq')):
        debt = number(values.get('long_term_debt_fq'))
        equity = number(values.get('shrhldrs_equity_fq'))
        if debt is None or debt < 0 or equity in (None, 0):
            result['status'] = 'INVALID_COMPONENT'
            return result
        calculated = debt / equity
        if not math.isfinite(calculated) or not math.isclose(calculated, value, rel_tol=1e-9, abs_tol=1e-9):
            result['status'] = 'PROVIDER_COMPONENT_MISMATCH'
            return result
        result['components'] = {'long_term_debt_fq': debt, 'shrhldrs_equity_fq': equity}
    if values.get('is_primary') is not True or metadata.get('http_status') != 200:
        result['status'] = 'UNVERIFIED_SOURCE_RESPONSE'
        return result
    source_symbol = metadata.get('source_symbol', '')
    if not isinstance(source_symbol, str) or ':' not in source_symbol or source_symbol.split(':', 1)[1] != values.get('name'):
        result['status'] = 'SOURCE_SYMBOL_MISMATCH'
        return result
    session = iso_day(session_date)
    cutoff_stamp = _timestamp(cutoff)
    fetched = _timestamp(metadata.get('fetched_at'))
    quote_day = iso_day(values.get('time'))
    if not session or cutoff_stamp is None or fetched is None:
        result['status'] = 'INVALID_CAPTURE_DATE'
        return result
    capture_day = cutoff_stamp.date()
    gap = (capture_day - pd.Timestamp(session).date()).days
    # A next-morning/weekend collection may describe the latest completed
    # session. A newer quote session may never backfill an older archive.
    if (fetched.date() != capture_day or quote_day != session or not 0 <= gap <= 4):
        result['status'] = 'SNAPSHOT_SESSION_MISMATCH'
        return result
    quote = number(values.get('time'))
    if quote is None or datetime.fromtimestamp(quote, timezone.utc) > cutoff_stamp:
        result['status'] = 'FUTURE_QUOTE_TIMESTAMP'
        return result
    period = iso_day(values.get('fiscal_period_end_fq'))
    report = iso_day(values.get('earnings_release_trading_date_fq'))
    result.update(period_end=period, report_date=report, quote_session=quote_day,
                  availability_basis='Provider earnings release trading date; SEC filing timestamp unverified')
    if not period or not report:
        result['status'] = 'MISSING_FINANCIAL_DATE'
        return result
    if not period <= report <= session:
        result['status'] = 'FINANCIAL_DATE_MISMATCH'
        return result
    if (pd.Timestamp(session) - pd.Timestamp(period)).days > 200:
        result['status'] = 'STALE_FINANCIAL_PERIOD'
        return result
    result.update(status='OK', value=value)
    return result


def apply_tradingview_ratio_candidates(frame, client, *, prefer_validated=True):
    """Prefer eligible Quick/LT candidates; optional missing-only mode; no I/O."""
    for index, row in frame.iterrows():
        ticker = symbol(row)
        values = client.tv.get(ticker, {})
        metadata = client.tv_meta.get(ticker, {})
        for field in RATIO_FIELDS:
            previous = number(row.get(field))
            if not prefer_validated and previous is not None:
                continue
            candidate = tradingview_ratio_candidate(values, metadata, field, client.target,
                client.cutoff, industry=row.get('Industry', ''))
            meta = {**metadata, 'source': 'TradingView dated financial scanner', 'unit': 'ratio',
                    'candidate_status': candidate['status'], 'report_date': candidate.get('report_date'),
                    'source_asof': candidate.get('period_end'),
                    'quote_session': candidate.get('quote_session'),
                    'components': candidate.get('components'),
                    'availability_basis': candidate.get('availability_basis')}
            retained = client.fields.get(ticker, {}).get(field)
            if 'value' not in candidate and isinstance(retained, dict):
                # Preserve the prior provider's selected value and provenance;
                # record the rejected alternative without relabeling it.
                retained['tradingview_alternative'] = {**meta,
                    'period_end': candidate.get('period_end'), 'used_candidate': False}
                continue
            record = client.replace(frame, index, ticker, field, candidate.get('value'), meta,
                RATIO_FIELDS[field][2], status='OK_TRADINGVIEW_DATED',
                period_end=candidate.get('period_end'))
            record['previous_source'] = row.get(field + ' Source', 'collector before tested enrichment')
            if not record['used_candidate']:
                record['value_source'] = record['previous_source']
            if record['used_candidate']:
                frame.loc[index, field + ' Source'] = meta['source']
                frame.loc[index, field + ' Basis'] = candidate['basis']
                frame.loc[index, field + ' Status'] = 'OK_TRADINGVIEW_DATED'
                frame.loc[index, field + ' Period End'] = candidate['period_end']
                frame.loc[index, field + ' Report Date'] = candidate['report_date']
                frame.loc[index, field + ' Retrieved At'] = metadata['fetched_at']
                # The provider release date cannot inherit an earlier SEC
                # candidate's accession availability date as its own filing.
                if field + ' Filed' in frame:
                    frame.loc[index, field + ' Filed'] = float('nan')
    return frame
