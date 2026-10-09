"""Actual collector failures must identify their stage without inventing totals."""
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import Mock
import ast

import numpy as np

import pandas as pd
import pytest

from test_insider_budget import RAW_XML, insider_function


def assert_missing(result):
    for key in ('Insider Buy Count 180D', 'Insider Sell Count 180D',
                'Insider Net Shares 180D', 'Insider Net Value 180D',
                'Insider Transactions % Est', 'Insider Source'):
        assert pd.isna(result[key])


def test_missing_ticker_map_is_named_and_spends_no_request():
    fn, get = insider_function(lambda: 1., None)
    fn.__globals__['SEC_TICKER_MAP'] = {}
    result = fn('TEST', 10., 1000.)
    get.assert_not_called()
    assert_missing(result)
    assert 'ticker mapping unavailable' in result['Insider Activity Flag']


def test_invalid_mapping_is_named_and_spends_no_request():
    fn, get = insider_function(lambda: 1., None)
    fn.__globals__['SEC_TICKER_MAP'] = {'TEST': {'cik_str': 1}}
    result = fn('TEST', 10., 1000.)
    get.assert_not_called()
    assert_missing(result)
    assert 'invalid CIK mapping' in result['Insider Activity Flag']


@pytest.mark.parametrize('status', [403, 429, 503])
def test_submission_http_status_is_named_and_never_becomes_checked_zero(status):
    response = SimpleNamespace(ok=False, status_code=status)
    fn, get = insider_function(lambda: 1., response)
    result = fn('TEST', 10., 1000.)
    assert get.call_count == 1
    assert_missing(result)
    assert f'submission index HTTP {status}' in result['Insider Activity Flag']


def test_submission_request_timeout_is_named_without_raw_exception_text():
    fn, get = insider_function(lambda: 1., None)
    get.side_effect = TimeoutError('sensitive text must not appear in output')
    result = fn('TEST', 10., 1000.)
    assert_missing(result)
    assert 'submission index unavailable: TimeoutError' in result['Insider Activity Flag']
    assert 'sensitive text' not in result['Insider Activity Flag']


def test_submission_json_failure_is_named_without_claiming_history_checked():
    def invalid_json():
        raise ValueError('body content must not appear in output')
    response = SimpleNamespace(ok=True, json=invalid_json)
    fn, get = insider_function(lambda: 1., response)
    result = fn('TEST', 10., 1000.)
    assert_missing(result)
    assert 'submission index unavailable: ValueError' in result['Insider Activity Flag']
    assert 'body content' not in result['Insider Activity Flag']


def map_validator():
    tree = ast.parse(Path('collectors/smcolab_extended.py').read_text())
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name == 'sec_ticker_map_is_valid']
    assert functions, 'production map cache must validate identity data before reuse'
    ns = {'pd': pd, 'np': np}
    exec(compile(ast.Module(body=functions, type_ignores=[]), '<actual SEC map validator>', 'exec'), ns)
    return ns['sec_ticker_map_is_valid']


@pytest.mark.parametrize('cached_data', [None, {}, {'TEST': None}, {'TEST': {'cik_str': 1}}])
def test_fresh_but_empty_or_malformed_identity_cache_must_refresh(cached_data):
    source = Path('collectors/smcolab_extended.py').read_text()
    start = source.index('sec_ticker_map_cache = load_pickle_file(')
    end = source.index('import datetime as _sec_dt', start)
    refreshed = {'TEST': {'SEC CIK': 1, 'SEC Company': 'Synthetic test issuer'}}
    load_map = Mock(return_value=refreshed)
    ns = {'load_pickle_file': lambda *_: {'updated_at': 'fresh', 'data': cached_data},
          'SEC_TICKER_MAP_CACHE_FILE': None, 'USE_SEC_FALLBACK': True,
          'CACHE_SEC_DAYS': 7, 'cache_record_is_fresh': lambda *_: True,
          'load_sec_ticker_map': load_map, 'save_pickle_file': Mock(),
          'utc_now_iso': lambda: '2026-10-09T16:00:00Z',
          'sec_ticker_map_is_valid': map_validator()}
    exec(source[start:end], ns)
    load_map.assert_called_once_with()
    assert ns['SEC_TICKER_MAP'] == refreshed


def test_fresh_valid_identity_cache_reused_without_request_or_losing_extra_metadata():
    source = Path('collectors/smcolab_extended.py').read_text()
    start = source.index('sec_ticker_map_cache = load_pickle_file(')
    end = source.index('import datetime as _sec_dt', start)
    cached = {'TEST': {'SEC CIK': 1, 'SEC Company': 'Synthetic test issuer', 'extra': 'retained'}}
    load_map = Mock()
    ns = {'load_pickle_file': lambda *_: {'updated_at': 'fresh', 'data': cached},
          'SEC_TICKER_MAP_CACHE_FILE': None, 'USE_SEC_FALLBACK': True,
          'CACHE_SEC_DAYS': 7, 'cache_record_is_fresh': lambda *_: True,
          'load_sec_ticker_map': load_map, 'save_pickle_file': Mock(),
          'utc_now_iso': lambda: '2026-10-09T16:00:00Z',
          'sec_ticker_map_is_valid': map_validator()}
    exec(source[start:end], ns)
    load_map.assert_not_called()
    assert ns['SEC_TICKER_MAP'] is cached
    assert ns['SEC_TICKER_MAP']['TEST']['extra'] == 'retained'


@pytest.mark.parametrize('invalid', [True, False, 0, -1, 1.5, np.nan, np.inf,
                                   'invalid', '1.0', 10**10, None])
def test_identity_validator_rejects_bad_cik_without_truncation(invalid):
    assert map_validator()({'TEST': {'SEC CIK': invalid}}) is False


@pytest.mark.parametrize('valid', [1, 1., '1', 9999999999])
def test_identity_validator_accepts_exact_integer_convertible_cik(valid):
    assert map_validator()({'TEST': {'SEC CIK': valid}}) is True


@pytest.mark.parametrize('ticker', [None, '', '   ', 1])
def test_identity_validator_rejects_missing_ticker_keys(ticker):
    assert map_validator()({ticker: {'SEC CIK': 1}}) is False


def test_unexpected_processing_failure_is_named_and_not_a_partial_total():
    recent = {'form': ['4'], 'accessionNumber': ['1'],
              'primaryDocument': ['form4.xml'], 'filingDate': ['2026-09-25']}
    response = SimpleNamespace(ok=True, json=lambda: {'filings': {'recent': recent}})
    fn, get = insider_function(lambda: 1., response)
    get.side_effect = [response, SimpleNamespace(ok=True, text=RAW_XML)]
    fn.__globals__['_summarize_form4_transactions'] = Mock(side_effect=ValueError('private body'))
    result = fn('TEST', 10., 1000.)
    assert_missing(result)
    assert 'SEC processing unavailable: ValueError' in result['Insider Activity Flag']
    assert 'private body' not in result['Insider Activity Flag']


@pytest.mark.parametrize('flag', ['Insider Data Unavailable', '', np.nan, None])
def test_unknown_or_future_failed_aggregate_never_enters_verified_cache_path(flag):
    from collectors.ownership_fields import insider_input_basis
    tree = ast.parse(Path('collectors/smcolab_extended.py').read_text())
    loop = next(node for node in tree.body if isinstance(node, ast.For)
                and 'insider_input_basis' in ast.unparse(node))
    record = {'target_date': '2026-10-02', 'schema_version': 7,
              'input_basis': insider_input_basis(10., 1000.),
              'data': {'Yahoo Ticker': 'TEST', 'Insider Activity Flag': flag}}
    ns = {'pd': pd, 'np': np, 'TARGET_DATE_STR': '2026-10-02',
          'insider_input_basis': insider_input_basis, 'insider_rows': [], 'fetch_jobs': [],
          'insider_cache': {'TEST': record},
          'result_df': pd.DataFrame([{'Yahoo Ticker': 'TEST', 'Insider Ownership': 10.,
                                     'Shares Outstanding': 1000.}])}
    exec(compile(ast.Module(body=[loop], type_ignores=[]), '<actual aggregate cache loop>', 'exec'), ns)
    assert ns['insider_rows'] == []
    assert ns['fetch_jobs'] == [('TEST', 10., 1000.)]


def merge_insider_result(old_flag, new_flag, old_count=np.nan, new_count=np.nan):
    source = Path('collectors/smcolab_extended.py').read_text()
    start = source.index('if insider_rows:\n    insider_df =')
    end = source.index('print(\n    "Insider ownership coverage:', start)
    frame = pd.DataFrame([{'Yahoo Ticker': 'TEST', 'Insider Ownership': 10.,
                           'Insider Activity Flag': old_flag, 'Insider Source': np.nan,
                           'Insider Buy Count 180D': old_count}])
    fresh = {'Yahoo Ticker': 'TEST', 'Insider Activity Flag': new_flag,
             'Insider Source': np.nan, 'Insider Buy Count 180D': new_count}
    ns = {'pd': pd, 'np': np, 'result_df': frame, 'insider_rows': [fresh],
          'insider_columns': ['Insider Activity Flag', 'Insider Source', 'Insider Buy Count 180D']}
    exec(source[start:end], ns)
    return ns['result_df'].iloc[0]


@pytest.mark.parametrize('old_flag', ['Not Verified (SEC data unavailable or unparsed)',
                                    'Insider Data Unavailable'])
def test_generic_failure_placeholder_cannot_hide_new_specific_failure(old_flag):
    result = merge_insider_result(old_flag, 'Not Verified (submission index HTTP 403)')
    assert result['Insider Activity Flag'] == 'Not Verified (submission index HTTP 403)'
    assert pd.isna(result['Insider Buy Count 180D'])


def test_working_values_and_verified_flag_survive_new_unavailable_source():
    result = merge_insider_result('Net Insider Buying',
                                  'Not Verified (submission index HTTP 403)', 12., np.nan)
    assert result['Insider Activity Flag'] == 'Net Insider Buying'
    assert result['Insider Buy Count 180D'] == 12.


def test_old_unverified_flag_is_replaced_with_new_checked_empty_result():
    result = merge_insider_result('Not Verified (filing request failed)',
                                  'No Form 4 filings in lookback', np.nan, 0.)
    assert result['Insider Activity Flag'] == 'No Form 4 filings in lookback'
    assert result['Insider Buy Count 180D'] == 0.
