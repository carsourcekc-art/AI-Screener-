"""Dated balance-sheet ratios and retained-value provenance, without requests."""
from __future__ import annotations

import math
import pandas as pd

LT_FIELDS = ['LT Debt/Equity', 'LT Debt/Equity Source', 'LT Debt/Equity Basis',
             'LT Debt/Equity Status', 'LT Debt/Equity Period End', 'LT Debt/Equity Retrieved At']
TOTAL_FIELDS = ['Total Debt/Equity', 'Total Debt/Equity Source', 'Total Debt/Equity Basis',
                'Total Debt/Equity Status', 'Total Debt/Equity Period End', 'Total Debt/Equity Retrieved At']


def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def day(value):
    if value is None or isinstance(value, (int, float, bool)):
        return None
    try:
        value = pd.Timestamp(value)
        return None if pd.isna(value) else value.date()
    except (TypeError, ValueError, OverflowError):
        return None


def _component(table, column_index, aliases):
    names = [''.join(c for c in str(label).casefold() if c.isalnum()) for label in table.index]
    for alias in aliases:
        key = ''.join(c for c in alias.casefold() if c.isalnum())
        positions = [i for i, label in enumerate(names) if label == key]
        values = [(number(table.iloc[i, column_index]), str(table.index[i])) for i in positions]
        usable = [(value, label) for value, label in values if value is not None]
        if len({value for value, _ in usable}) > 1:
            return None, None, 'CONFLICTING_COMPONENT_ROWS'
        if usable:
            return usable[0][0], usable[0][1], None
    return None, None, 'MISSING_COMPONENT'


def long_term_debt_equity(table, asof, retrieved_at=None):
    result = {field: float('nan') for field in LT_FIELDS}
    result.update({'LT Debt/Equity Source': 'Yahoo quarterly balance sheet',
                   'LT Debt/Equity Status': 'SOURCE_UNAVAILABLE',
                   'LT Debt/Equity Retrieved At': retrieved_at,
                   'LT Debt/Equity Basis': 'Long-term debt / reported equity; lease and equity scope recorded; filing availability unknown, not historical reconstruction'})
    if not isinstance(table, pd.DataFrame) or table.empty:
        return result
    cutoff = day(asof)
    if cutoff is None:
        result['LT Debt/Equity Status'] = 'INVALID_ASOF_DATE'
        return result
    periods = [(day(label), i) for i, label in enumerate(table.columns)]
    periods = [(period, i) for period, i in periods if period is not None and period <= cutoff]
    if not periods:
        result['LT Debt/Equity Status'] = 'NO_ASOF_PERIOD'
        return result
    latest = max(period for period, _ in periods)
    result['LT Debt/Equity Period End'] = latest.isoformat()
    if (cutoff - latest).days > 200:
        result['LT Debt/Equity Status'] = 'STALE_PERIOD'
        return result
    indices = [i for period, i in periods if period == latest]
    if len(indices) != 1:
        result['LT Debt/Equity Status'] = 'CONFLICTING_PERIOD_COLUMNS'
        return result
    debt, debt_label, error = _component(table, indices[0],
        ['Long Term Debt', 'Long Term Debt And Capital Lease Obligation', 'Long Term Debt Noncurrent'])
    equity, equity_label, equity_error = _component(table, indices[0],
        ['Stockholders Equity', 'Total Stockholder Equity', 'Common Stock Equity', 'Total Equity Gross Minority Interest'])
    if error or equity_error:
        result['LT Debt/Equity Status'] = error or equity_error
        return result
    if debt < 0 or equity == 0:
        result['LT Debt/Equity Status'] = 'INVALID_COMPONENT'
        return result
    value = debt / equity
    if not math.isfinite(value):
        result['LT Debt/Equity Status'] = 'INVALID_COMPONENT'
        return result
    result.update({'LT Debt/Equity': value, 'LT Debt/Equity Status': 'OK',
                   'LT Debt/Equity Basis': debt_label + ' / ' + equity_label + '; same period; filing availability unknown, not historical reconstruction'})
    return result


def total_debt_equity(table, asof, retrieved_at=None):
    """Calculate total debt/equity from one balance-sheet period only.

    Uses an explicit total-debt row, or adds current and noncurrent debt rows
    when both are explicitly present in the same period. It will not substitute
    total liabilities or combine a partial set of debt components.
    """
    result = {field: float('nan') for field in TOTAL_FIELDS}
    result.update({'Total Debt/Equity Source': 'Yahoo quarterly balance sheet',
                   'Total Debt/Equity Status': 'SOURCE_UNAVAILABLE',
                   'Total Debt/Equity Retrieved At': retrieved_at,
                   'Total Debt/Equity Basis': 'Explicit total debt / reported equity; same period; total liabilities excluded'})
    if not isinstance(table, pd.DataFrame) or table.empty:
        return result
    cutoff = day(asof)
    if cutoff is None:
        result['Total Debt/Equity Status'] = 'INVALID_ASOF_DATE'
        return result
    periods = [(day(label), i) for i, label in enumerate(table.columns)]
    periods = [(period, i) for period, i in periods if period is not None and period <= cutoff]
    if not periods:
        result['Total Debt/Equity Status'] = 'NO_ASOF_PERIOD'
        return result
    latest = max(period for period, _ in periods)
    result['Total Debt/Equity Period End'] = latest.isoformat()
    if (cutoff-latest).days > 200:
        result['Total Debt/Equity Status'] = 'STALE_PERIOD'
        return result
    indices = [i for period, i in periods if period == latest]
    if len(indices) != 1:
        result['Total Debt/Equity Status'] = 'CONFLICTING_PERIOD_COLUMNS'
        return result
    debt, debt_label, error = _component(table, indices[0], ['Total Debt', 'Total Debt And Capital Lease Obligation'])
    if error == 'MISSING_COMPONENT':
        current, current_label, current_error = _component(table, indices[0],
            ['Current Debt', 'Short Term Debt', 'Current Debt And Capital Lease Obligation'])
        noncurrent, noncurrent_label, noncurrent_error = _component(table, indices[0],
            ['Long Term Debt', 'Long Term Debt And Capital Lease Obligation', 'Long Term Debt Noncurrent'])
        if not current_error and not noncurrent_error:
            debt = current + noncurrent
            debt_label = current_label + ' + ' + noncurrent_label
            error = None
    equity, equity_label, equity_error = _component(table, indices[0],
        ['Stockholders Equity', 'Total Stockholder Equity', 'Common Stock Equity', 'Total Equity Gross Minority Interest'])
    if error or equity_error:
        result['Total Debt/Equity Status'] = error or equity_error
        return result
    if debt < 0 or equity <= 0:
        result['Total Debt/Equity Status'] = 'INVALID_COMPONENT'
        return result
    value = debt/equity
    if not math.isfinite(value):
        result['Total Debt/Equity Status'] = 'INVALID_COMPONENT'
        return result
    result.update({'Total Debt/Equity': value, 'Total Debt/Equity Status': 'OK',
                   'Total Debt/Equity Basis': debt_label+' / '+equity_label+'; same period; total liabilities excluded'})
    return result


def ratio_cached_result(record, asof, data=None):
    if (not isinstance(record, dict) or record.get('ratio_schema_version') != 1
            or 'ratio_balance_input' not in record or not isinstance(record.get('data'), dict)):
        return None
    result = dict(record['data'] if data is None else data)
    raw = record['ratio_balance_input']
    if isinstance(raw, dict):
        # Damaged/legacy serialized tables need the existing ratio-only refresh,
        # rather than aborting every issuer's advanced-field cache stage.
        if not all(isinstance(raw.get(key), list) for key in ('data', 'index', 'columns')):
            return None
        try:
            table = pd.DataFrame(data=raw['data'], index=raw['index'], columns=raw['columns'])
        except (TypeError, ValueError):
            return None
        result.update(long_term_debt_equity(table, asof,
                      record['data'].get('LT Debt/Equity Retrieved At', record.get('updated_at'))))
        total = total_debt_equity(table, asof,
                      record['data'].get('Total Debt/Equity Retrieved At', record.get('updated_at')))
        if total['Total Debt/Equity Status'] == 'OK' or number(result.get('Total Debt/Equity')) is None:
            result.update(total)
    elif raw is None:
        # A recorded request failure/unavailable table is an explicit missing
        # result. Rebuild the entire field family so an old OK status or reporting
        # period cannot survive alongside the cleared numeric ratio.
        result.update(long_term_debt_equity(None, asof,
                      record['data'].get('LT Debt/Equity Retrieved At', record.get('updated_at'))))
        total = total_debt_equity(None, asof,
                      record['data'].get('Total Debt/Equity Retrieved At', record.get('updated_at')))
        if number(result.get('Total Debt/Equity')) is None:
            result.update(total)
    else:
        return None
    return result


def annotate_ratio_sources(frame, primary_cache, selected_cache):
    """Preserve numeric values; attribute matching retained inputs only."""
    for index, row in frame.iterrows():
        symbol = row.get('Yahoo Ticker', row.get('Ticker'))
        for field, selected_field, basis in [
            ('Quick Ratio', 'Quick Ratio Enriched', 'Provider quick ratio; component definition/report date unavailable'),
            ('Total Debt/Equity', 'Debt Equity Enriched', 'Provider total debt / equity; normalized ratio, not percent; total liabilities are a different numerator')]:
            value = number(row.get(field))
            source = row.get(field + ' Source')
            if isinstance(source, str) and source.strip():
                continue
            record = primary_cache.get(symbol, {})
            record = record if isinstance(record, dict) else {}
            primary = record.get('data', {})
            normalized = field != 'Total Debt/Equity' or record.get('debt_equity_unit_version') == 2
            if value is not None and normalized and number(primary.get(field)) == value:
                source = 'Yahoo fundamental'
            else:
                record = selected_cache.get(symbol, {})
                record = record if isinstance(record, dict) else {}
                data = record.get('data', {})
                normalized = field != 'Total Debt/Equity' or record.get('debt_equity_unit_version') == 2
                if value is not None and normalized and number(data.get(selected_field)) == value:
                    source = 'Selected Yahoo/FMP enrichment; per-field provider unverified'
                else:
                    source, record = ('Missing' if value is None else 'Retained provider unverified'), {}
            frame.loc[index, field + ' Source'] = source
            frame.loc[index, field + ' Basis'] = basis
            frame.loc[index, field + ' Retrieved At'] = record.get('updated_at', float('nan'))
    return frame
