import copy
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'collectors'))
from balance_ratios import long_term_debt_equity, ratio_cached_result, annotate_ratio_sources
from sec_fields import sec_quick_ratio, sec_long_term_debt_equity, apply_sec_quick_ratios, apply_sec_long_term_debt_equity
from field_enrichment import TestedEnrichment as Client
from test_institutional_fields import load_actual_fetch, holder


def sheet():
    return pd.DataFrame({'2026-03-31': [10., 100.], '2026-12-31': [999., 100.],
                         '2026-06-30': [20., 100.]}, index=['Long Term Debt', 'Stockholders Equity'])


def test_latest_eligible_period_is_selected_independent_of_column_order():
    for table in (sheet(), sheet().iloc[:, ::-1]):
        result = long_term_debt_equity(table, '2026-10-07')
        assert result['LT Debt/Equity'] == .2
        assert result['LT Debt/Equity Period End'] == '2026-06-30'
        assert 'Stockholders Equity' in result['LT Debt/Equity Basis']


@pytest.mark.parametrize('debt,equity,status', [
    (None, 100, 'MISSING_COMPONENT'), (np.inf, 100, 'MISSING_COMPONENT'),
    (-1, 100, 'INVALID_COMPONENT'), (10, None, 'MISSING_COMPONENT'),
    (10, 0, 'INVALID_COMPONENT'), (10, np.inf, 'MISSING_COMPONENT')])
def test_invalid_latest_components_do_not_trigger_old_period_or_zero_fallback(debt, equity, status):
    table = sheet(); table['2026-06-30'] = [debt, equity]
    result = long_term_debt_equity(table, '2026-10-07')
    assert pd.isna(result['LT Debt/Equity'])
    assert result['LT Debt/Equity Status'] == status


def test_zero_debt_and_negative_equity_remain_real_ratios():
    table = sheet(); table['2026-06-30'] = [0, 100]
    assert long_term_debt_equity(table, '2026-10-07')['LT Debt/Equity'] == 0
    table['2026-06-30'] = [20, -100]
    assert long_term_debt_equity(table, '2026-10-07')['LT Debt/Equity'] == -.2


def test_missing_preferred_row_can_use_known_same_period_alias_with_scope_label():
    table = pd.DataFrame({'2026-06-30': [np.nan, 25., 100.]},
        index=['Long Term Debt', 'Long Term Debt And Capital Lease Obligation', 'Stockholders Equity'])
    result = long_term_debt_equity(table, '2026-10-07')
    assert result['LT Debt/Equity'] == .25
    assert 'Capital Lease' in result['LT Debt/Equity Basis']


def test_stale_future_and_duplicate_periods_are_not_validated():
    assert long_term_debt_equity(sheet(), '2026-01-01')['LT Debt/Equity Status'] == 'NO_ASOF_PERIOD'
    assert long_term_debt_equity(sheet(), '2028-01-01')['LT Debt/Equity Status'] == 'STALE_PERIOD'
    table = pd.concat([sheet()[['2026-06-30']]] * 2, axis=1)
    assert long_term_debt_equity(table, '2026-10-07')['LT Debt/Equity Status'] == 'CONFLICTING_PERIOD_COLUMNS'


def test_conflicting_duplicate_component_rows_are_not_arbitrarily_selected():
    table = pd.DataFrame({'2026-06-30': [20., 21., 100.]},
                         index=['Long Term Debt', 'Long Term Debt', 'Stockholders Equity'])
    assert long_term_debt_equity(table, '2026-10-07')['LT Debt/Equity Status'] == 'CONFLICTING_COMPONENT_ROWS'


def test_raw_ratio_cache_is_rechecked_without_altering_other_fields():
    data = {'Revenue Surprise %': 12., 'Institutional Transactions % Est': 4., 'LT Debt/Equity': 99.}
    record = {'data': data, 'ratio_schema_version': 1, 'ratio_balance_input': sheet().to_dict('split')}
    result = ratio_cached_result(record, '2026-10-07')
    assert result['LT Debt/Equity'] == .2
    assert result['Revenue Surprise %'] == 12
    assert result['Institutional Transactions % Est'] == 4
    assert data['LT Debt/Equity'] == 99
    assert ratio_cached_result({'data': data}, '2026-10-07') is None
    assert pd.isna(ratio_cached_result({**record, 'ratio_balance_input': None}, '2026-10-07')['LT Debt/Equity'])


@pytest.mark.parametrize('raw', [
    {}, {'data': [], 'index': []},
    {'data': [[20., 100.]], 'index': ['Long Term Debt'], 'columns': ['2026-06-30']},
    {'data': 'not rows', 'index': [], 'columns': []}, 'not a split table'])
def test_damaged_ratio_cache_requests_targeted_refresh_instead_of_crashing(raw):
    record = {'data': {'Revenue Surprise %': 12.}, 'ratio_schema_version': 1,
              'ratio_balance_input': raw}
    assert ratio_cached_result(record, '2026-10-07') is None
    assert record['data']['Revenue Surprise %'] == 12.


def test_missing_cached_table_clears_stale_ratio_metadata_and_preserves_other_families():
    record = {'data': {'Revenue Surprise %': 12., 'LT Debt/Equity': .5,
                      'LT Debt/Equity Status': 'OK', 'LT Debt/Equity Period End': '2026-06-30',
                      'LT Debt/Equity Source': 'Old verified provider',
                      'LT Debt/Equity Basis': 'Old component pair'},
              'updated_at': 'retrieval', 'ratio_schema_version': 1, 'ratio_balance_input': None}
    result = ratio_cached_result(record, '2026-10-07')
    assert pd.isna(result['LT Debt/Equity'])
    assert pd.isna(result['LT Debt/Equity Period End'])
    assert result['LT Debt/Equity Status'] == 'SOURCE_UNAVAILABLE'
    assert result['LT Debt/Equity Source'] == 'Yahoo quarterly balance sheet'
    assert result['Revenue Surprise %'] == 12.
    assert record['data']['LT Debt/Equity Status'] == 'OK'


def test_retained_ratio_sources_require_matching_normalized_inputs_without_numeric_changes():
    frame = pd.DataFrame([
        {'Yahoo Ticker': 'PRIMARY', 'Quick Ratio': 2., 'Total Debt/Equity': .5},
        {'Yahoo Ticker': 'MIXED', 'Quick Ratio': 3., 'Total Debt/Equity': .6},
        {'Yahoo Ticker': 'UNKNOWN', 'Quick Ratio': 4., 'Total Debt/Equity': .7}])
    primary = {'PRIMARY': {'debt_equity_unit_version': 2, 'updated_at': 'retrieval',
                          'data': {'Quick Ratio': 2., 'Total Debt/Equity': .5}},
               'UNKNOWN': {'data': {'Total Debt/Equity': .7}}}
    selected = {'MIXED': {'debt_equity_unit_version': 2, 'updated_at': 'selected retrieval',
                         'data': {'Quick Ratio Enriched': 3., 'Debt Equity Enriched': .6}}}
    before = frame[['Quick Ratio','Total Debt/Equity']].copy()
    annotate_ratio_sources(frame, primary, selected)
    pd.testing.assert_frame_equal(before, frame[['Quick Ratio','Total Debt/Equity']])
    assert frame.loc[0, 'Total Debt/Equity Source'] == 'Yahoo fundamental'
    assert 'per-field provider unverified' in frame.loc[1, 'Total Debt/Equity Source']
    assert frame.loc[2, 'Total Debt/Equity Source'] == 'Retained provider unverified'
    assert 'total liabilities are a different numerator' in frame.loc[0, 'Total Debt/Equity Basis']


def quick_sample():
    return copy.deepcopy(json.loads((ROOT / 'tests/fixtures/sec_quick_samples.json').read_text())['WTTR']['payload'])


@pytest.mark.parametrize('change', [{'val': np.inf}, {'filed': 'bad'}, {'accn': None},
                                  {'end': '2026-09-01', 'filed': '2026-08-01'},
                                  {'val': -1}])
def test_sec_quick_invalid_components_do_not_produce_a_candidate(change):
    payload = quick_sample()
    payload['facts']['us-gaap']['InventoryNet']['units']['USD'][0].update(change)
    assert 'value' not in sec_quick_ratio(payload, '2026-10-07')


def test_conflicting_sec_facts_and_inventory_larger_than_assets_are_rejected():
    payload = quick_sample(); entries = payload['facts']['us-gaap']['InventoryNet']['units']['USD']
    entries.append({**entries[0], 'val': entries[0]['val'] + 1})
    assert 'value' not in sec_quick_ratio(payload, '2026-10-07')
    payload = quick_sample(); payload['facts']['us-gaap']['InventoryNet']['units']['USD'][0]['val'] = 1e20
    assert sec_quick_ratio(payload, '2026-10-07')['status'] == 'INVALID_NUMERATOR'


def test_bad_cached_sec_quick_value_cannot_override_retained_ratio():
    payload = quick_sample(); candidate = sec_quick_ratio(payload, '2026-10-07')
    candidate['components']['InventoryNet']['val'] = np.inf
    frame = pd.DataFrame([{'Ticker': 'EXAMPLE', 'Quick Ratio': 2.,
                           'SEC Quick Ratio Evidence': {'candidate': candidate}}])
    with tempfile.TemporaryDirectory() as folder:
        c = Client('2026-10-07', '2026-10-07T22:00:00Z', folder, folder)
        apply_sec_quick_ratios(frame, c)
    assert frame.loc[0, 'Quick Ratio'] == 2.


def debt_payload(debt=20., equity=100.):
    fact = {'end': '2026-06-30', 'filed': '2026-08-01', 'form': '10-Q', 'accn': 'example'}
    return {'facts': {'us-gaap': {tag: {'units': {'USD': [{**fact, 'val': value}]}}
        for tag, value in [('LongTermDebtNoncurrent', debt), ('StockholdersEquity', equity)]}}}


def test_sec_long_term_pair_is_finite_and_same_period_and_filing():
    result = sec_long_term_debt_equity(debt_payload(), '2026-10-07')
    assert result['value'] == .2
    assert sec_long_term_debt_equity(debt_payload(0), '2026-10-07')['value'] == 0
    assert sec_long_term_debt_equity(debt_payload(20, -100), '2026-10-07')['value'] == -.2
    for payload in [debt_payload(np.inf), debt_payload(-1), debt_payload(20, 0), {}]:
        assert 'value' not in sec_long_term_debt_equity(payload, '2026-10-07')
    payload = debt_payload(); payload['facts']['us-gaap']['StockholdersEquity']['units']['USD'][0]['accn'] = 'other'
    assert sec_long_term_debt_equity(payload, '2026-10-07')['status'] == 'PERIOD_OR_FILING_MISMATCH'


def test_sec_long_term_fallback_fills_missing_only_and_uses_recorded_source():
    candidate = sec_long_term_debt_equity(debt_payload(), '2026-10-07')
    evidence = {'candidate': candidate, 'metadata': {'fetched_at': 'retrieval', 'filed': '2026-08-01'}}
    frame = pd.DataFrame([{'Ticker': 'EMPTY', 'LT Debt/Equity': np.nan, 'SEC LT Debt/Equity Evidence': evidence},
                          {'Ticker': 'RETAINED', 'LT Debt/Equity': .8, 'SEC LT Debt/Equity Evidence': evidence}])
    with tempfile.TemporaryDirectory() as folder:
        client = Client('2026-10-07', '2026-10-07T22:00:00Z', folder, folder)
        apply_sec_long_term_debt_equity(frame, client)
    assert frame['LT Debt/Equity'].tolist() == [.2, .8]
    assert frame.loc[0, 'LT Debt/Equity Status'] == 'OK_SEC_FALLBACK'


def test_actual_ratio_only_refresh_preserves_other_facts_without_other_provider_calls():
    ticker = Mock(); ticker.get_balance_sheet.return_value = sheet()
    fetch, _ = load_actual_fetch(ticker)
    cached = {'Revenue Surprise %': 12., 'Institutional Transactions % Est': 4.}
    result = fetch('EXAMPLE', cached, False, True, True)
    assert result['LT Debt/Equity'] == .2
    assert result['Revenue Surprise %'] == 12
    assert result['Institutional Transactions % Est'] == 4
    assert '_institutional_holder_input' not in result
    ticker.get_balance_sheet.assert_called_once_with(freq='quarterly')
    ticker.get_earnings_dates.assert_not_called()
    ticker.get_institutional_holders.assert_not_called()


def test_actual_combined_field_refresh_skips_revenue_and_checks_both_target_sources():
    ticker = Mock(); ticker.get_balance_sheet.return_value = sheet()
    ticker.get_institutional_holders.return_value = pd.DataFrame([holder()])
    fetch, _ = load_actual_fetch(ticker)
    result = fetch('EXAMPLE', {'Revenue Surprise %': 12.}, True, False, True)
    assert result['Revenue Surprise %'] == 12
    assert result['LT Debt/Equity'] == .2
    assert result['Institutional Transactions % Est'] == pytest.approx(10)
    ticker.get_earnings_dates.assert_not_called()


def test_actual_ratio_failure_keeps_other_facts_and_withholds_unsupported_old_ratio():
    ticker = Mock(); ticker.get_balance_sheet.side_effect = RuntimeError('unavailable')
    fetch, _ = load_actual_fetch(ticker)
    result = fetch('EXAMPLE', {'Revenue Surprise %': 12., 'LT Debt/Equity': 99.}, False, True, True)
    assert result['Revenue Surprise %'] == 12
    assert pd.isna(result['LT Debt/Equity'])
    assert result['LT Debt/Equity Status'] == 'SOURCE_REQUEST_FAILED'


@pytest.mark.parametrize('institutional_verified,ratio_verified,corrupt_ratio_input', [
    (False, False, False), (True, False, False), (False, True, False), (True, True, False),
    (True, True, True)])
def test_actual_cache_stage_refreshes_only_needed_sources_and_preserves_saved_inputs(institutional_verified, ratio_verified, corrupt_ratio_input):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    ticker = Mock(); ticker.get_balance_sheet.return_value = sheet()
    ticker.get_institutional_holders.return_value = pd.DataFrame([holder()])
    _, ns = load_actual_fetch(ticker)
    record = {'data': {'Yahoo Ticker': 'EXAMPLE', 'Revenue Surprise %': 12.,
                       'Institutional Transactions % Est': 99., 'LT Debt/Equity': 99.},
              'institutional_schema_version': 1 if institutional_verified else 0,
              'institutional_holder_input': [holder()],
              'ratio_schema_version': 1 if ratio_verified else 0,
              'ratio_balance_input': {} if corrupt_ratio_input else sheet().to_dict('split')}
    ns.update({'result_df': pd.DataFrame({'Yahoo Ticker': ['EXAMPLE']}),
               'load_pickle_file': lambda *args: {'EXAMPLE': copy.deepcopy(record)},
               'save_pickle_file': Mock(), 'ADVANCED_FINVIZ_CACHE_FILE': None,
               'cache_record_is_fresh': lambda *args: True,
               'ThreadPoolExecutor': ThreadPoolExecutor, 'as_completed': as_completed,
               'tqdm': lambda x, **kwargs: x})
    source = (ROOT / 'collectors/smcolab_extended.py').read_text()
    start = source.index('# Retry/cache the slower fundamental additions.')
    end = source.index('if advanced_rows:', start)
    exec(source[start:end], ns)
    assert ticker.get_institutional_holders.call_count == int(not institutional_verified)
    assert ticker.get_balance_sheet.call_count == int(not ratio_verified or corrupt_ratio_input)
    ticker.get_earnings_dates.assert_not_called()
    result = ns['advanced_rows'][0]
    assert result['Revenue Surprise %'] == 12
    assert result['LT Debt/Equity'] == .2
    assert result['Institutional Transactions % Est'] == pytest.approx(10)
    assert not any(key.startswith('_') for key in result)
    saved = ns['advanced_cache']['EXAMPLE']
    assert saved['institutional_holder_input'] == [holder()]
    assert saved['ratio_balance_input'] == sheet().to_dict('split')
