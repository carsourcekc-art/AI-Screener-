"""Exact transaction percentages from comparable total-ownership periods.

Pure parsers only: this module makes no provider requests. A snapshot represents
the complete total shares held by the named population at the end of a stated
period. Flows and samples are not accepted as total positions.
"""
from __future__ import annotations

from datetime import timedelta
import math

import pandas as pd


def _date(value):
    if value is None or isinstance(value, (int, float, bool)):
        return None
    try:
        stamp = pd.Timestamp(value)
        return None if pd.isna(stamp) else stamp.date()
    except (TypeError, ValueError, OverflowError):
        return None


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def total_position_change(snapshots, target_date, *, label, source_name,
                          retrieved_at=None, max_age_days=200):
    """Return the exact percentage change between comparable adjacent periods.

    Required snapshot keys: ``issuer_id``, ``period_start``, ``period_end``,
    ``total_shares``, ``unit='shares'``, ``scope='total'``, ``complete=True``,
    ``share_basis`` (stable comparable class/basis label),
    ``split_adjusted=True``, and ``source``. Periods are inclusive and the
    selected current and prior periods must be adjacent and equal in duration.
    The output exact field is named ``<label>``; legacy ``% Est`` columns are
    deliberately not written here.
    """
    fields = [label, f'{label} Source', f'{label} Basis', f'{label} Status',
              f'{label} Window', f'{label} Prior Window', f'{label} As Of',
              f'{label} Prior As Of', f'{label} Retrieved At']
    result = {field: float('nan') for field in fields}
    result.update({f'{label} Source': source_name,
                   f'{label} Basis': 'Percentage change in complete total shares held; '
                                     'adjacent equal-length periods; split-adjusted shares',
                   f'{label} Status': 'UNSUPPORTED_NO_TOTAL_OWNERSHIP_SNAPSHOTS',
                   f'{label} Retrieved At': retrieved_at})
    cutoff = _date(target_date)
    if cutoff is None:
        result[f'{label} Status'] = 'INVALID_ASOF_DATE'
        return result
    if not isinstance(snapshots, (list, tuple)) or not snapshots:
        return result
    parsed = []
    issuer_ids, bases = set(), set()
    for row in snapshots:
        if not isinstance(row, dict) or row.get('complete') is not True:
            result[f'{label} Status'] = 'TOTAL_POSITION_NOT_EXPLICITLY_COMPLETE'
            return result
        if row.get('unit') != 'shares' or row.get('scope') != 'total':
            result[f'{label} Status'] = 'TOTAL_POSITION_SCOPE_OR_UNIT_UNSUPPORTED'
            return result
        if row.get('split_adjusted') is not True:
            result[f'{label} Status'] = 'TOTAL_POSITION_SPLIT_BASIS_UNVERIFIED'
            return result
        issuer = row.get('issuer_id')
        basis = row.get('share_basis')
        source = row.get('source')
        if not isinstance(issuer, str) or not issuer.strip():
            result[f'{label} Status'] = 'ISSUER_ID_UNAVAILABLE'
            return result
        if not isinstance(basis, str) or not basis.strip():
            result[f'{label} Status'] = 'SHARE_BASIS_UNAVAILABLE'
            return result
        if not isinstance(source, str) or not source.strip():
            result[f'{label} Status'] = 'TOTAL_POSITION_SOURCE_UNAVAILABLE'
            return result
        start, end = _date(row.get('period_start')), _date(row.get('period_end'))
        amount = _number(row.get('total_shares'))
        if start is None or end is None:
            result[f'{label} Status'] = 'TOTAL_POSITION_PERIOD_UNAVAILABLE'
            return result
        if start > end:
            result[f'{label} Status'] = 'INVALID_TOTAL_POSITION_PERIOD'
            return result
        if end > cutoff:
            result[f'{label} Status'] = 'FUTURE_TOTAL_POSITION'
            return result
        if amount is None or amount < 0:
            result[f'{label} Status'] = 'TOTAL_POSITION_AMOUNT_INVALID'
            return result
        issuer_ids.add(issuer.strip())
        bases.add(basis.strip())
        parsed.append((start, end, amount, issuer.strip(), basis.strip(), source.strip()))
    if len(issuer_ids) != 1:
        result[f'{label} Status'] = 'MIXED_ISSUER_TOTAL_POSITIONS'
        return result
    if len(bases) != 1:
        result[f'{label} Status'] = 'MIXED_SHARE_BASES'
        return result
    by_period = {}
    for item in parsed:
        key = (item[0], item[1])
        prior = by_period.get(key)
        if prior is not None and prior != item:
            result[f'{label} Status'] = 'CONFLICTING_DUPLICATE_TOTAL_POSITION'
            return result
        by_period[key] = item
    periods = sorted(by_period.values(), key=lambda item: item[1])
    current = periods[-1]
    age = (cutoff - current[1]).days
    if age > max_age_days:
        result[f'{label} Status'] = 'STALE_CURRENT_TOTAL_POSITION'
        return result
    duration = (current[1] - current[0]).days + 1
    adjacent_end = current[0] - timedelta(days=1)
    eligible_prior = [item for item in periods[:-1]
                      if item[1] == adjacent_end
                      and (item[1] - item[0]).days + 1 == duration]
    if not eligible_prior:
        result[f'{label} Status'] = 'COMPARABLE_ADJACENT_PRIOR_PERIOD_UNAVAILABLE'
        return result
    previous = eligible_prior[-1]
    if previous[2] <= 0:
        result[f'{label} Status'] = 'PRIOR_TOTAL_POSITION_ZERO_OR_INVALID'
        return result
    change = (current[2] / previous[2] - 1) * 100
    if not math.isfinite(change):
        result[f'{label} Status'] = 'TOTAL_POSITION_CHANGE_INVALID'
        return result
    result[label] = change
    result[f'{label} Source'] = '; '.join(sorted({current[5], previous[5]}))
    result[f'{label} Window'] = f'{current[0].isoformat()}..{current[1].isoformat()} ({duration}d)'
    result[f'{label} Prior Window'] = f'{previous[0].isoformat()}..{previous[1].isoformat()} ({duration}d)'
    result[f'{label} As Of'] = current[1].isoformat()
    result[f'{label} Prior As Of'] = previous[1].isoformat()
    result[f'{label} Status'] = 'OK_EXPLICIT_TOTAL_POSITION_CHANGE'
    return result


def insider_total_ownership_change(snapshots, target_date, retrieved_at=None):
    return total_position_change(snapshots, target_date, label='Insider Transactions',
                                 source_name='Dated total insider ownership snapshots',
                                 retrieved_at=retrieved_at)


def institutional_total_ownership_change(snapshots, target_date, retrieved_at=None):
    return total_position_change(snapshots, target_date, label='Institutional Transactions',
                                 source_name='Dated total institutional ownership snapshots',
                                 retrieved_at=retrieved_at)
