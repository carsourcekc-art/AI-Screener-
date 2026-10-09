"""Exercise actual production functions, without running the daily collector."""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from test_insider_budget import RAW_XML, insider_function


def summarize(rows, ownership=10., shares=1000.):
    fn, _ = insider_function(lambda: 1., None)
    return fn.__globals__['_summarize_form4_transactions'](
        rows, pd.Timestamp('2026-04-05').date(), '2026-10-02', ownership, shares)


def row(code='P', shares=10., price=5., date='2026-09-25', title='Common Stock', direction=None):
    return {'Transaction Code': code, 'Shares': shares, 'Price': price,
            'Transaction Date': date, 'Security Title': title, 'Acquired Disposed': direction,
            'Insider Name': 'Example Owner'}


def fetch(forms, xmls, accessions=None, docs=None):
    accessions = accessions or [str(i) for i in range(len(forms))]
    recent = {'form': forms, 'accessionNumber': accessions,
              'primaryDocument': docs or ['form4.xml'] * len(forms),
              'filingDate': ['2026-09-25'] * len(forms)}
    response = SimpleNamespace(ok=True, json=lambda: {'filings': {'recent': recent}})
    fn, get = insider_function(lambda: 1., response)
    get.side_effect = [response] + [SimpleNamespace(ok=True, text=x) for x in xmls]
    return fn('TEST', 10., 1000.), get


def test_verified_counts_net_shares_net_value_estimate_and_duplicate_lines():
    result = summarize([row(), row(), row('S', 4., 6.)])
    assert result['Insider Buy Count 180D'] == 2
    assert result['Insider Sell Count 180D'] == 1
    assert result['Insider Net Shares 180D'] == 16
    assert result['Insider Net Value 180D'] == 76
    assert result['Insider Transactions % Est'] == pytest.approx(16 / 84 * 100)
    assert 'not total ownership change' in result['Insider Transactions % Basis']
    assert 'Finviz-comparable' not in result['Insider Transactions % Basis']


@pytest.mark.parametrize('bad', [None, np.nan, np.inf, -1])
def test_missing_or_invalid_price_preserves_counts_and_shares(bad):
    result = summarize([row(price=bad), row('S', 4, 6)])
    assert result['Insider Buy Count 180D'] == 1
    assert result['Insider Sell Count 180D'] == 1
    assert result['Insider Net Shares 180D'] == 6
    assert pd.isna(result['Insider Buy Value 180D'])
    assert result['Insider Sell Value 180D'] == 24
    assert pd.isna(result['Insider Net Value 180D'])
    assert 'value unavailable' in result['Insider Activity Flag']
    assert 'Flat' not in result['Insider Activity Flag']


@pytest.mark.parametrize('bad', [None, np.nan, np.inf, -1])
def test_missing_or_invalid_shares_does_not_invent_zero(bad):
    result = summarize([row(shares=bad), row('S', 4, 6)])
    assert result['Insider Buy Count 180D'] == 1
    assert pd.isna(result['Insider Buy Shares 180D'])
    assert pd.isna(result['Insider Net Shares 180D'])
    assert pd.isna(result['Insider Net Value 180D'])
    assert 'Insider Transactions % Est' not in result
    assert result['Insider Sell Shares 180D'] == 4


@pytest.mark.parametrize('titles', [('Class A Common Stock', 'Class B Common Stock'), ('', 'Common Stock')])
def test_unverified_share_class_keeps_counts_and_dollars_but_not_shared_units(titles):
    result = summarize([row(title=titles[0]), row('S', 4, 6, title=titles[1])])
    assert result['Insider Buy Count 180D'] == 1
    assert result['Insider Sell Count 180D'] == 1
    assert result['Insider Net Value 180D'] == 26
    assert pd.isna(result['Insider Net Shares 180D'])
    assert 'Insider Transactions % Est' not in result
    assert 'class missing or mixed' in result['Insider Activity Flag']


def test_direction_conflict_does_not_invent_verified_share_amount():
    result = summarize([row(direction='D')])
    assert result['Insider Buy Count 180D'] == 1
    assert pd.isna(result['Insider Net Shares 180D'])
    assert pd.isna(result['Insider Net Value 180D'])


@pytest.mark.parametrize('date', [None, 'invalid'])
def test_unknown_transaction_date_rejects_unverifiable_window(date):
    result = summarize([row(), row(date=date)])
    assert 'Insider Buy Count 180D' not in result
    assert 'date missing or invalid' in result['Insider Activity Flag']


def test_window_uses_transaction_date_and_only_table_i_ps():
    result = summarize([row(date='2026-04-04'), row(date='2026-10-03'),
                        row(code='M'), row(code='G'), row(code='A')])
    assert result['Insider Buy Count 180D'] == 0
    assert result['Insider Sell Count 180D'] == 0
    assert result['Insider Net Shares 180D'] == 0
    assert result['Insider Net Value 180D'] == 0
    assert 'Insider Transactions % Est' not in result


@pytest.mark.parametrize('ownership,shares', [(101, 1000), (np.inf, 1000), (10, np.inf), (0, 1000), (10, -1), (1, 100)])
def test_invalid_or_nonpositive_estimated_baseline_stays_missing(ownership, shares):
    result = summarize([row()], ownership, shares)
    assert 'Insider Transactions % Est' not in result
    assert result['Insider Buy Count 180D'] == 1


def test_duplicate_accession_is_fetched_once_but_two_identical_rows_are_retained():
    line = RAW_XML.split('<nonDerivativeTransaction>')[1].split('</nonDerivativeTransaction>')[0]
    xml = RAW_XML.replace('</nonDerivativeTable>',
                          '<nonDerivativeTransaction>' + line + '</nonDerivativeTransaction></nonDerivativeTable>')
    result, get = fetch(['4', '4'], [xml], accessions=['1', '1'])
    assert get.call_count == 2
    assert result['Insider Buy Count 180D'] == 2
    assert result['Insider Net Shares 180D'] == 20


def test_conflicting_same_accession_rejects_whole_history():
    result, get = fetch(['4', '4'], [], accessions=['1', '1'], docs=['form4.xml', 'other.xml'])
    assert get.call_count == 1
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'conflicting duplicate' in result['Insider Activity Flag']


def test_amended_history_is_parked_without_summing_or_replacing_entire_filings():
    result, get = fetch(['4/A', '4'], [])
    assert get.call_count == 1
    for field in ('Insider Buy Count 180D', 'Insider Sell Count 180D', 'Insider Net Shares 180D',
                  'Insider Net Value 180D', 'Insider Transactions % Est'):
        assert pd.isna(result[field])
    assert 'original-line reconciliation' in result['Insider Activity Flag']


def test_actual_sec_non_ps_fixture_has_verified_zero_counts_not_unparsed_status():
    from pathlib import Path
    result, _ = fetch(['4'], [Path('tests/fixtures/sec_form4_raw_2026-06-02.xml').read_text()])
    assert result['Insider Buy Count 180D'] == 0
    assert result['Insider Sell Count 180D'] == 0
    assert result['Insider Net Value 180D'] == 0
    assert pd.isna(result['Insider Transactions % Est'])
    assert 'No non-derivative P/S' in result['Insider Activity Flag']


def test_derivative_only_filing_not_confused_with_unparsed_history():
    xml = '<ownershipDocument><derivativeTable><derivativeTransaction>' \
          '<transactionCoding><transactionCode>P</transactionCode></transactionCoding>' \
          '</derivativeTransaction></derivativeTable></ownershipDocument>'
    result, _ = fetch(['4'], [xml])
    assert result['Insider Buy Count 180D'] == 0
    assert result['Insider Net Shares 180D'] == 0
    assert pd.isna(result['Insider Transactions % Est'])


def test_missing_table_or_transaction_code_does_not_create_verified_zero():
    result, _ = fetch(['4'], ['<ownershipDocument/>'])
    assert pd.isna(result['Insider Buy Count 180D'])
    result = summarize([row(code=None)])
    assert 'Insider Buy Count 180D' not in result


def test_submission_index_truncation_is_not_silently_ignored():
    recent = {'form': ['4', '4'], 'accessionNumber': ['1'],
              'primaryDocument': ['form4.xml'] * 2, 'filingDate': ['2026-09-25'] * 2}
    response = SimpleNamespace(ok=True, json=lambda: {'filings': {'recent': recent}})
    fn, get = insider_function(lambda: 1., response)
    result = fn('TEST', 10., 1000.)
    assert get.call_count == 1
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'submission index' in result['Insider Activity Flag']


def test_preferred_security_cannot_use_common_insider_ownership_denominator():
    result = summarize([row(title='Preferred Stock')])
    assert result['Insider Net Shares 180D'] == 10
    assert 'Insider Transactions % Est' not in result


def test_missing_filing_date_rejects_unverifiable_asof_index():
    recent = {'form': ['4'], 'accessionNumber': ['1'],
              'primaryDocument': ['form4.xml'], 'filingDate': [None]}
    response = SimpleNamespace(ok=True, json=lambda: {'filings': {'recent': recent}})
    fn, get = insider_function(lambda: 1., response)
    result = fn('TEST', 10., 1000.)
    assert get.call_count == 1
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'filing date unavailable' in result['Insider Activity Flag']


@pytest.mark.parametrize('period,verified', [('2026-09-01', False), ('2025-01-01', True)])
def test_older_submission_page_overlap_is_not_mistaken_for_complete_zero_history(period, verified):
    response = SimpleNamespace(ok=True, json=lambda: {'filings': {
        'recent': {'form': [], 'accessionNumber': [], 'primaryDocument': [], 'filingDate': []},
        'files': [{'filingFrom': period, 'filingTo': period}]}})
    fn, get = insider_function(lambda: 1., response)
    result = fn('TEST', 10., 1000.)
    assert get.call_count == 1
    if verified:
        assert result['Insider Buy Count 180D'] == 0
    else:
        assert pd.isna(result['Insider Buy Count 180D'])
        assert 'older SEC submission page name unavailable or invalid' in result['Insider Activity Flag']


def continuation_setup(page_index, recent=None, clock=None):
    """Load actual production fetch with a same-CIK continuation fixture."""
    response = SimpleNamespace(ok=True, json=lambda: {'filings': {
        'recent': recent if recent is not None else {
            'form': [], 'accessionNumber': [], 'primaryDocument': [], 'filingDate': []}, 'files': [{
            'name': 'CIK0000000001-submissions-001.json',
            'filingFrom': '2026-09-25', 'filingTo': '2026-09-25',
            'filingCount': len(page_index.get('form', [])),
        }]}})
    fn, get = insider_function(clock or (lambda: 1.), response)
    return fn, get, response, SimpleNamespace(ok=True, json=lambda: page_index)


def test_actual_fetch_checks_empty_continuation_before_returning_real_zero():
    page_index = {'form': [], 'accessionNumber': [], 'primaryDocument': [], 'filingDate': []}
    fn, get, response, page_response = continuation_setup(page_index)
    get.side_effect = [response, page_response]
    result = fn('TEST', 10., 1000.)
    assert get.call_count == 2
    assert get.call_args_list[1].args[0] == 'https://data.sec.gov/submissions/CIK0000000001-submissions-001.json'
    assert result['Insider Buy Count 180D'] == 0
    assert result['Insider Net Shares 180D'] == 0
    assert pd.isna(result['Insider Transactions % Est'])


def test_actual_fetch_recovered_page_document_populates_existing_shared_fields():
    page_index = {'form': ['4'], 'accessionNumber': ['1'],
                  'primaryDocument': ['form4.xml'], 'filingDate': ['2026-09-25']}
    fn, get, response, page_response = continuation_setup(page_index)
    get.side_effect = [response, page_response, SimpleNamespace(ok=True, text=RAW_XML)]
    result = fn('TEST', 10., 1000.)
    assert get.call_count == 3
    assert result['Insider Buy Count 180D'] == 1
    assert result['Insider Sell Count 180D'] == 0
    assert result['Insider Net Shares 180D'] == 10
    assert result['Insider Net Value 180D'] == 50
    assert result['Insider Transactions % Est'] == pytest.approx(10 / 90 * 100)


def test_actual_fetch_duplicate_recent_and_page_accession_requests_xml_once():
    index = {'form': ['4'], 'accessionNumber': ['1'],
             'primaryDocument': ['form4.xml'], 'filingDate': ['2026-09-25']}
    fn, get, response, page_response = continuation_setup(index, recent=index)
    get.side_effect = [response, page_response, SimpleNamespace(ok=True, text=RAW_XML)]
    result = fn('TEST', 10., 1000.)
    assert get.call_count == 3
    assert result['Insider Buy Count 180D'] == 1


def test_actual_fetch_failed_continuation_keeps_recent_partial_aggregate_missing():
    index = {'form': ['4'], 'accessionNumber': ['1'],
             'primaryDocument': ['form4.xml'], 'filingDate': ['2026-09-25']}
    fn, get, response, _ = continuation_setup(index, recent=index)
    get.side_effect = [response, SimpleNamespace(ok=False)]
    result = fn('TEST', 10., 1000.)
    assert get.call_count == 2
    assert pd.isna(result['Insider Buy Count 180D'])
    assert pd.isna(result['Insider Net Value 180D'])
    assert 'page request failed' in result['Insider Activity Flag']


@pytest.mark.parametrize('clock_values,expected_requests', [
    ([1., 1., 1., 22.], 1),  # Budget expired before continuation HTTP.
    ([1., 1., 1., 1., 1., 22.], 2),  # HTTP/JSON consumed remaining budget.
])
def test_actual_fetch_page_deadline_never_turns_incomplete_history_into_zero(clock_values, expected_requests):
    index = {'form': [], 'accessionNumber': [], 'primaryDocument': [], 'filingDate': []}
    values = iter(clock_values)
    fn, get, response, page_response = continuation_setup(index, clock=lambda: next(values))
    get.side_effect = [response, page_response]
    result = fn('TEST', 10., 1000.)
    assert get.call_count == expected_requests
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'time budget' in result['Insider Activity Flag']


def test_actual_fetch_budget_expiring_during_index_plan_does_not_create_verified_zero():
    response = SimpleNamespace(ok=True, json=lambda: {'filings': {'recent': {
        'form': [], 'accessionNumber': [], 'primaryDocument': [], 'filingDate': []}}})
    values = iter([1., 1., 1., 22.])
    fn, get = insider_function(lambda: next(values), response)
    result = fn('TEST', 10., 1000.)
    assert get.call_count == 1
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'time budget' in result['Insider Activity Flag']


def block_insider_history_imports(monkeypatch):
    """Simulate the documented single-cell Colab without repository modules."""
    import builtins
    real_import = builtins.__import__

    def standalone_import(name, *args, **kwargs):
        if name in {'insider_history', 'collectors.insider_history'}:
            raise ImportError('No sibling collector modules in single-cell Colab')
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, '__import__', standalone_import)


@pytest.mark.parametrize('standalone', [False, True])
def test_malformed_empty_recent_is_unknown_in_repository_and_standalone(monkeypatch, standalone):
    if standalone:
        block_insider_history_imports(monkeypatch)
    response = SimpleNamespace(ok=True, json=lambda: {'filings': {'recent': {}}})
    fn, get = insider_function(lambda: 1., response)
    result = fn('TEST', 10., 1000.)
    assert get.call_count == 1
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'incomplete SEC submission index' in result['Insider Activity Flag']


def test_standalone_colab_preserves_verified_recent_purchase_fields(monkeypatch):
    block_insider_history_imports(monkeypatch)
    result, get = fetch(['4'], [RAW_XML])
    assert get.call_count == 2
    assert result['Insider Buy Count 180D'] == 1
    assert result['Insider Net Shares 180D'] == 10
    assert result['Insider Net Value 180D'] == 50


def test_standalone_colab_preserves_checked_empty_recent_history(monkeypatch):
    block_insider_history_imports(monkeypatch)
    result, get = fetch([], [])
    assert get.call_count == 1
    assert result['Insider Buy Count 180D'] == 0
    assert result['Insider Net Shares 180D'] == 0


def test_standalone_colab_rejects_overlapping_page_without_new_requests(monkeypatch):
    block_insider_history_imports(monkeypatch)
    index = {'form': ['4'], 'accessionNumber': ['1'],
             'primaryDocument': ['form4.xml'], 'filingDate': ['2026-09-25']}
    fn, get, response, _ = continuation_setup(index, recent=index)
    get.side_effect = [response]
    result = fn('TEST', 10., 1000.)
    assert get.call_count == 1
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'older SEC submission page required' in result['Insider Activity Flag']


def test_standalone_colab_does_not_guess_ambiguous_amendments(monkeypatch):
    block_insider_history_imports(monkeypatch)
    result, get = fetch(['4', '4/A'], [])
    assert get.call_count == 1
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'original-line reconciliation' in result['Insider Activity Flag']
