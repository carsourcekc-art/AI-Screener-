"""Ownership source diagnostics, kept separate from accepted production values.

No float complement or truncated holder sum is an ownership measurement.
"""
from __future__ import annotations

import math


def percentage(value, *, unit, basis):
    """Normalize an explicitly declared share percentage, never guess its units."""
    if basis != 'shares_outstanding' or isinstance(value, bool):
        return None
    if unit == 'percent_string':
        if not isinstance(value, str) or not value.strip().endswith('%'):
            return None
        value = value.strip()[:-1]
    elif unit not in {'fraction', 'percentage_points'}:
        return None
    try:
        result = float(value) * (100 if unit == 'fraction' else 1)
    except (TypeError, ValueError):
        return None
    # Institutional reported ownership may exceed 100 due to reporting scope.
    return result if math.isfinite(result) and result >= 0 else None


def yahoo_major_ownership(table):
    """Use Yahoo's explicit major-holder share basis, excluding its float metric."""
    if hasattr(table, 'to_dict'):
        table = table.to_dict().get('Value', {})
    table = table or {}
    return {
        'Insider Ownership': percentage(table.get('insidersPercentHeld'),
                                       unit='fraction', basis='shares_outstanding'),
        'Institutional Ownership': percentage(table.get('institutionsPercentHeld'),
                                             unit='fraction', basis='shares_outstanding'),
        'source': 'Yahoo majorHoldersBreakdown',
        'report_date': None,
        'status': 'CANDIDATE_REQUIRES_PROVIDER_COMPARISON',
    }


def nasdaq_ownership_candidate(payload):
    """Preserve the published aggregate and observed dates without claiming equivalence."""
    data = payload.get('data') or {}
    summary = data.get('ownershipSummary') or {}
    entry = summary.get('SharesOutstandingPCT') or {}
    rows = ((data.get('holdingsTransactions') or {}).get('table') or {}).get('rows') or []
    dates = sorted({row.get('date') for row in rows if row.get('date')})
    return {
        'Institutional Ownership': percentage(entry.get('value'),
            unit='percent_string', basis='shares_outstanding'),
        'Institutional Transactions': None,
        'source': 'Nasdaq published ownershipSummary.SharesOutstandingPCT',
        'observed_holder_dates': dates,
        'report_date': (data.get('activePositions') or {}).get('asOf'),
        'status': ('MIXED_OBSERVED_REPORT_DATES' if len(dates) > 1
                   else 'AGGREGATE_REPORT_PERIOD_UNAVAILABLE'),
        'transactions_status': 'TOTAL_PRIOR_INSTITUTIONAL_OWNERSHIP_UNAVAILABLE',
    }
