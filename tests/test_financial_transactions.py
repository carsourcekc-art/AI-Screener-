import math

import pytest

from collectors.financial_transactions import (
    insider_total_ownership_change,
    institutional_total_ownership_change,
)


def snapshot(start, end, shares, **changes):
    row = dict(issuer_id='CIK0000123456', period_start=start, period_end=end,
               total_shares=shares, unit='shares', scope='total', complete=True,
               share_basis='common-equity-all-classes-v1', split_adjusted=True,
               source='saved complete ownership snapshot')
    row.update(changes)
    return row


@pytest.mark.parametrize('calculate,label', [
    (insider_total_ownership_change, 'Insider Transactions'),
    (institutional_total_ownership_change, 'Institutional Transactions'),
])
def test_calculates_exact_field_from_comparable_adjacent_periods(calculate, label):
    result = calculate([
        snapshot('2026-07-01', '2026-09-30', 100),
        snapshot('2026-10-01', '2026-12-31', 120),
    ], '2026-12-31', '2026-12-31T12:00:00Z')
    assert result[label] == pytest.approx(20)
    assert result[label + ' Window'] == '2026-10-01..2026-12-31 (92d)'
    assert result[label + ' Prior Window'] == '2026-07-01..2026-09-30 (92d)'
    assert result[label + ' Status'] == 'OK_EXPLICIT_TOTAL_POSITION_CHANGE'
    assert label + ' % Est' not in result


@pytest.mark.parametrize('rows,status', [
    ([snapshot('2026-07-01', '2026-09-30', 100),
      snapshot('2026-10-01', '2027-01-01', 120)], 'FUTURE_TOTAL_POSITION'),
    ([snapshot('2026-07-01', '2026-09-30', 100),
      snapshot('2026-10-02', '2026-12-31', 120)], 'COMPARABLE_ADJACENT_PRIOR_PERIOD_UNAVAILABLE'),
    ([snapshot('2026-07-01', '2026-09-30', 100),
      snapshot('2026-10-01', '2026-12-30', 120)], 'COMPARABLE_ADJACENT_PRIOR_PERIOD_UNAVAILABLE'),
    ([snapshot('2026-07-01', '2026-09-30', 100),
      snapshot('2026-10-01', '2026-12-31', 120, split_adjusted=False)],
     'TOTAL_POSITION_SPLIT_BASIS_UNVERIFIED'),
    ([snapshot('2026-07-01', '2026-09-30', 100),
      snapshot('2026-10-01', '2026-12-31', 120, share_basis='class-A-only')],
     'MIXED_SHARE_BASES'),
    ([snapshot('2026-07-01', '2026-09-30', 100),
      snapshot('2026-10-01', '2026-12-31', 120, issuer_id='CIK0000999999')],
     'MIXED_ISSUER_TOTAL_POSITIONS'),
    ([snapshot('2026-07-01', '2026-09-30', 100),
      snapshot('2026-10-01', '2026-12-31', 120),
      snapshot('2026-10-01', '2026-12-31', 121)],
     'CONFLICTING_DUPLICATE_TOTAL_POSITION'),
    ([snapshot('2026-07-01', '2026-09-30', 0),
      snapshot('2026-10-01', '2026-12-31', 120)], 'PRIOR_TOTAL_POSITION_ZERO_OR_INVALID'),
])
def test_rejects_unsafe_or_noncomparable_periods(rows, status):
    result = insider_total_ownership_change(rows, '2026-12-31')
    assert result['Insider Transactions Status'] == status
    assert math.isnan(result['Insider Transactions'])


def test_no_snapshots_returns_explicit_unsupported_field():
    result = institutional_total_ownership_change(None, '2026-12-31')
    assert result['Institutional Transactions Status'] == 'UNSUPPORTED_NO_TOTAL_OWNERSHIP_SNAPSHOTS'
    assert math.isnan(result['Institutional Transactions'])


def test_legacy_estimate_is_not_replaced_by_exact_field():
    result = insider_total_ownership_change([], '2026-12-31')
    assert 'Insider Transactions % Est' not in result
    assert math.isnan(result['Insider Transactions'])
