import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'collectors'))
from institutional_fields import (INSTITUTIONAL_FIELDS, institutional_transactions,
                                  institutional_cached_result)


def holder(name='Fund A', shares=110, change=.1, date='2026-06-30'):
    return {'Holder': name, 'Shares': shares, 'pctChange': change, 'Date Reported': date}


def estimate(rows, **kwargs):
    return institutional_transactions(pd.DataFrame(rows), '2026-10-07',
                                       '2026-10-07T22:00:00Z', **kwargs)


def test_same_period_sample_uses_share_weighted_implied_prior_not_average_changes():
    result = estimate([holder(), holder('Fund B', 180, -.1)])
    assert result['Institutional Transactions % Est'] == pytest.approx((290 / 300 - 1) * 100)
    assert result['Institutional Transactions Report Date'] == '2026-06-30'
    assert result['Institutional Transactions Holder Count'] == 2
    assert result['Institutional Transactions Status'] == 'OK_LISTED_HOLDER_SAMPLE'
    assert 'not total institutional ownership' in result['Institutional Transactions Basis']
    assert 'not historical backtest data' in result['Institutional Transactions Basis']


@pytest.mark.parametrize('change', [.005, .05, 3., 5.])
def test_known_raw_fraction_never_changes_units_based_on_magnitude(change):
    result = estimate([holder(change=change)])
    assert result['Institutional Transactions % Est'] == pytest.approx(change * 100)


@pytest.mark.parametrize('label', ['% Change', 'Percent Change', 'Change %'])
def test_unknown_bare_numeric_units_are_missing_but_explicit_percent_strings_work(label):
    raw = pd.DataFrame([holder()]).rename(columns={'pctChange': label})
    result = institutional_transactions(raw, '2026-10-07')
    assert pd.isna(result['Institutional Transactions % Est'])
    assert result['Institutional Transactions Status'] == 'CHANGE_AMOUNT_OR_UNITS_UNAVAILABLE'
    raw[label] = '5%'
    assert institutional_transactions(raw, '2026-10-07')['Institutional Transactions % Est'] == pytest.approx(5)


@pytest.mark.parametrize('field,bad,status', [
    ('Shares', None, 'SHARE_AMOUNT_UNAVAILABLE_OR_INVALID'),
    ('Shares', np.inf, 'SHARE_AMOUNT_UNAVAILABLE_OR_INVALID'),
    ('Shares', -1, 'SHARE_AMOUNT_UNAVAILABLE_OR_INVALID'),
    ('pctChange', None, 'CHANGE_AMOUNT_OR_UNITS_UNAVAILABLE'),
    ('pctChange', np.inf, 'CHANGE_AMOUNT_OR_UNITS_UNAVAILABLE'),
    ('pctChange', -1, 'PRIOR_POSITION_UNRECOVERABLE'),
    ('pctChange', -2, 'PRIOR_POSITION_UNRECOVERABLE'),
    ('Date Reported', None, 'REPORT_DATE_UNAVAILABLE'),
    ('Date Reported', '2026-10-08', 'FUTURE_REPORT_DATE'),
    ('Date Reported', '2025-06-30', 'STALE_REPORT_DATE'),
    ('Holder', '', 'HOLDER_IDENTITY_UNAVAILABLE'),
])
def test_invalid_row_does_not_become_a_silent_partial_sample(field, bad, status):
    result = estimate([holder(), {**holder('Fund B'), field: bad}])
    assert pd.isna(result['Institutional Transactions % Est'])
    assert result['Institutional Transactions Status'] == status


def test_mixed_dates_cannot_be_combined_or_silently_reduced_to_latest_subset():
    result = estimate([holder(), holder('Fund B', date='2026-03-31')])
    assert pd.isna(result['Institutional Transactions % Est'])
    assert result['Institutional Transactions Status'] == 'MIXED_REPORT_DATES'


def test_duplicate_identical_holder_records_are_deduplicated_without_double_weighting():
    a = holder()
    result = estimate([a, {**a, 'Holder': ' FUND A '}, holder('Fund B', 180, -.1)])
    assert result['Institutional Transactions Holder Count'] == 2
    assert result['Institutional Transactions % Est'] == pytest.approx((290 / 300 - 1) * 100)
    result = estimate([a, {**a, 'Shares': 111}])
    assert pd.isna(result['Institutional Transactions % Est'])
    assert result['Institutional Transactions Status'] == 'CONFLICTING_DUPLICATE_HOLDER'


@pytest.mark.parametrize('rows,status', [(None, 'SOURCE_UNAVAILABLE'), ([], 'NO_LISTED_HOLDER_DATA')])
def test_no_source_or_no_sample_is_not_zero_ownership_change(rows, status):
    result = institutional_transactions(rows, '2026-10-07')
    assert pd.isna(result['Institutional Transactions % Est'])
    assert result['Institutional Transactions Status'] == status


def test_zero_reported_change_is_valid_but_zero_prior_position_is_not():
    assert estimate([holder(change=0)])['Institutional Transactions % Est'] == 0
    assert pd.isna(estimate([holder(shares=0, change=0)])['Institutional Transactions % Est'])


def test_cached_raw_inputs_are_rechecked_for_asof_while_other_values_are_preserved():
    data = {'Revenue Surprise %': 12., 'LT Debt/Equity': .2,
            'Institutional Transactions % Est': 99.,
            'Institutional Transactions Retrieved At': '2026-10-07T22:00:00Z'}
    record = {'institutional_schema_version': 1, 'data': data,
              'institutional_holder_input': [holder()]}
    result = institutional_cached_result(record, '2026-10-07')
    assert result['Institutional Transactions % Est'] == pytest.approx(10)
    assert result['Revenue Surprise %'] == 12
    assert result['LT Debt/Equity'] == .2
    assert data['Institutional Transactions % Est'] == 99
    assert pd.isna(institutional_cached_result(record, '2026-06-29')['Institutional Transactions % Est'])
    assert pd.isna(institutional_cached_result(record, '2027-10-07')['Institutional Transactions % Est'])
    for old in ({'data': data}, {**record, 'institutional_schema_version': 0}):
        assert institutional_cached_result(old, '2026-10-07') is None


def load_actual_fetch(ticker):
    tree = ast.parse((ROOT / 'collectors/smcolab_extended.py').read_text())
    names = {'fetch_advanced_fundamental_fields', '_find_col', '_find_index_label', 'submit_detail_jobs'}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    namespace = {'np': np, 'pd': pd, 'yf': SimpleNamespace(Ticker=Mock(return_value=ticker)),
                 're': __import__('re'), 'TARGET_DATE_STR': '2026-10-07',
                 'utc_now_iso': lambda: '2026-10-07T22:00:00Z',
                 'safe_number': lambda x: pd.to_numeric(x, errors='coerce'),
                 'FUNDAMENTAL_WORKERS': 2}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), '<actual collector>', 'exec'), namespace)
    return namespace['fetch_advanced_fundamental_fields'], namespace


def test_actual_field_only_refresh_does_not_refetch_or_alter_revenue_and_debt():
    ticker = Mock()
    ticker.get_institutional_holders.return_value = pd.DataFrame([holder()])
    fetch, _ = load_actual_fetch(ticker)
    result = fetch('EXAMPLE', {'Revenue Surprise %': 12., 'LT Debt/Equity': .2}, True)
    assert result['Revenue Surprise %'] == 12
    assert result['LT Debt/Equity'] == .2
    assert result['Institutional Transactions % Est'] == pytest.approx(10)
    assert result['_institutional_holder_input'] == [holder()]
    ticker.get_institutional_holders.assert_called_once()
    ticker.get_earnings_dates.assert_not_called()
    ticker.get_balance_sheet.assert_not_called()


def test_actual_request_failure_keeps_other_facts_but_never_cached_bad_estimate():
    ticker = Mock()
    ticker.get_institutional_holders.side_effect = RuntimeError('rate limited')
    fetch, _ = load_actual_fetch(ticker)
    result = fetch('EXAMPLE', {'Revenue Surprise %': 12., 'Institutional Transactions % Est': 99}, True)
    assert result['Revenue Surprise %'] == 12
    assert pd.isna(result['Institutional Transactions % Est'])
    assert result['Institutional Transactions Status'] == 'SOURCE_REQUEST_FAILED'


@pytest.mark.parametrize('constructor_failure', [False, True])
@pytest.mark.parametrize('research_mode', [False, True])
def test_actual_cache_stage_refreshes_only_legacy_institutional_and_saves_raw_inputs(constructor_failure, research_mode):
    ticker = Mock()
    ticker.get_institutional_holders.return_value = pd.DataFrame([holder()])
    fetch, ns = load_actual_fetch(ticker)
    if constructor_failure:
        ns['yf'].Ticker.side_effect = RuntimeError('provider initialization failed')
    source = (ROOT / 'collectors/smcolab_extended.py').read_text()
    start = source.index('# Retry/cache the slower fundamental additions.')
    end = source.index('if advanced_rows:', start)
    legacy = {'updated_at': '2026-10-07T22:00:00Z',
              'data': {'Yahoo Ticker': 'LEGACY', 'Revenue Surprise %': 12.},
              'ratio_schema_version': 1, 'ratio_balance_input': None}
    verified = {'institutional_schema_version': 1, 'institutional_holder_input': [holder()],
                'data': {'Yahoo Ticker': 'VERIFIED', 'Revenue Surprise %': 8.},
                'ratio_schema_version': 1, 'ratio_balance_input': None}
    saved = Mock()
    ns.update({'RESEARCH_MODE': research_mode,
               'result_df': pd.DataFrame({'Yahoo Ticker': ['LEGACY', 'VERIFIED']}),
               'load_pickle_file': lambda *args: {'LEGACY': legacy, 'VERIFIED': verified},
               'save_pickle_file': saved, 'ADVANCED_FINVIZ_CACHE_FILE': None,
               'cache_record_is_fresh': lambda *args: True,
               'ThreadPoolExecutor': ThreadPoolExecutor, 'as_completed': as_completed,
               'tqdm': lambda x, **kwargs: x})
    exec(source[start:end], ns)
    if research_mode:
        assert ns['advanced_fetch'] == []
        ns['yf'].Ticker.assert_not_called()
        rows = {r['Yahoo Ticker']: r for r in ns['advanced_rows']}
        assert rows['LEGACY']['Revenue Surprise %'] == 12
        assert rows['VERIFIED']['Revenue Surprise %'] == 8
        assert pd.isna(rows['LEGACY'].get('Institutional Transactions % Est', np.nan))
        assert rows['LEGACY']['Institutional Transactions Status'] == 'DEFERRED_RESEARCH_OPTIONAL_REQUEST'
        assert 'Institutional Transactions Retrieved At' not in rows['LEGACY']
        saved.assert_not_called()
        assert ns['advanced_cache']['LEGACY']['updated_at'] == legacy['updated_at']
        return
    assert len(ns['advanced_fetch']) == 1
    assert ns['advanced_fetch'][0][0] == 'LEGACY'
    assert ns['advanced_fetch'][0][2:] == (True, False, False)
    if constructor_failure:
        ticker.get_institutional_holders.assert_not_called()
    else:
        ticker.get_institutional_holders.assert_called_once()
    ticker.get_earnings_dates.assert_not_called()
    ticker.get_balance_sheet.assert_not_called()
    rows = {r['Yahoo Ticker']: r for r in ns['advanced_rows']}
    assert rows['LEGACY']['Revenue Surprise %'] == 12
    assert rows['VERIFIED']['Revenue Surprise %'] == 8
    assert all('_institutional_holder_input' not in r for r in rows.values())
    if constructor_failure:
        assert ns['advanced_cache']['LEGACY']['institutional_holder_input'] is None
        assert pd.isna(rows['LEGACY']['Institutional Transactions % Est'])
        assert rows['LEGACY']['Institutional Transactions Status'] == 'SOURCE_REQUEST_FAILED'
    else:
        assert ns['advanced_cache']['LEGACY']['institutional_holder_input'] == [holder()]
    assert ns['advanced_cache']['LEGACY']['institutional_schema_version'] == 1
    saved.assert_called_once()


def test_new_metadata_is_merged_and_retained_in_final_csv_headers():
    source = (ROOT / 'collectors/smcolab_extended.py').read_text()
    tree = ast.parse(source)
    lists = [n for n in ast.walk(tree) if isinstance(n, ast.List)
             and any(isinstance(x, ast.Constant) and x.value == 'Institutional Transactions Source'
                     for x in n.elts)]
    assert len(lists) >= 3
    for node in lists:
        values = {x.value for x in node.elts if isinstance(x, ast.Constant)}
        assert set(INSTITUTIONAL_FIELDS) <= values

