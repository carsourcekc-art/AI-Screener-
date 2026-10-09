import ast
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
import pandas as pd


def insider_function(clock, response):
    tree = ast.parse(Path('collectors/smcolab_extended.py').read_text())
    names = {'fetch_insider_data', '_form4_raw_document', '_form4_xml_root',
             '_parse_form4_transactions', '_xml_value', '_filter_form4_transactions_by_date',
             '_summarize_form4_transactions'}
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    get = Mock(return_value=response)
    env = {'np':np, 'pd':pd, 're':re, 'ET':ET, 'time':SimpleNamespace(monotonic=clock, sleep=lambda _:None),
           'requests':SimpleNamespace(get=get), 'INSIDER_STAGE_DEADLINE':100.,
           'safe_number':lambda x: pd.to_numeric(x,errors='coerce'),
           'output_symbol':lambda x:x, 'SEC_TICKER_MAP':{'TEST':{'SEC CIK':1}},
           'SEC_HEADERS':{}, 'TARGET_DATE_STR':'2026-10-02', 'INSIDER_LOOKBACK_DAYS':180,
           'INSIDER_MAX_FORM4_FILINGS':20}
    exec(compile(ast.Module(body=functions,type_ignores=[]),'<actual insider functions>','exec'), env)
    return env['fetch_insider_data'], get


def test_expired_budget_returns_missing_without_requests():
    fn, get = insider_function(lambda:101., None)
    result = fn('TEST', 10., 1000.)
    get.assert_not_called()
    assert pd.isna(result['Insider Transactions % Est'])
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'budget' in result['Insider Activity Flag']


def test_too_large_history_is_unverified_not_partial_percentage():
    recent={'form':['4']*151,'accessionNumber':[str(i) for i in range(151)],'primaryDocument':['x.xml']*151,'filingDate':['2026-09-25']*151}
    response=SimpleNamespace(ok=True,json=lambda:{'filings':{'recent':recent}})
    fn, get=insider_function(lambda:1.,response)
    result=fn('TEST',10.,1000.)
    assert get.call_count == 1
    assert pd.isna(result['Insider Transactions % Est'])
    assert 'filing limit' in result['Insider Activity Flag']


def test_failed_filing_is_unverified_not_zero():
    recent={'form':['4'],'accessionNumber':['1'],'primaryDocument':['x.xml'],'filingDate':['2026-09-25']}
    response=SimpleNamespace(ok=True,json=lambda:{'filings':{'recent':recent}})
    fn,get=insider_function(lambda:1.,response)
    get.side_effect=[response,SimpleNamespace(ok=False)]
    result=fn('TEST',10.,1000.)
    assert pd.isna(result['Insider Transactions % Est'])
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'request failed' in result['Insider Activity Flag']


RAW_XML = '''<ownershipDocument>
<reportingOwner><reportingOwnerId><rptOwnerName>Example Owner</rptOwnerName></reportingOwnerId></reportingOwner>
<nonDerivativeTable><nonDerivativeTransaction>
<securityTitle><value>Common Stock</value></securityTitle>
<transactionCoding><transactionCode>P</transactionCode></transactionCoding>
<transactionDate><value>2026-09-25</value></transactionDate>
<transactionAmounts><transactionShares><value>10</value></transactionShares>
<transactionPricePerShare><value>5</value></transactionPricePerShare></transactionAmounts>
</nonDerivativeTransaction></nonDerivativeTable></ownershipDocument>'''


def test_stylesheet_primary_document_requests_raw_xml_and_populates_estimate():
    recent={'form':['4'],'accessionNumber':['0000000001-26-000001'],
            'primaryDocument':['xslF345X06/form4.xml'],'filingDate':['2026-09-25']}
    response=SimpleNamespace(ok=True,json=lambda:{'filings':{'recent':recent}})
    fn,get=insider_function(lambda:1.,response)
    get.side_effect=[response,SimpleNamespace(ok=True,text=RAW_XML)]
    result=fn('TEST',10.,1000.)
    assert get.call_args_list[1].args[0] == 'https://www.sec.gov/Archives/edgar/data/1/000000000126000001/form4.xml'
    assert result['Insider Buy Shares 180D'] == 10
    assert result['Insider Net Value 180D'] == 50
    assert abs(result['Insider Transactions % Est'] - 100/9) < 1e-9
    assert result['Latest Insider Transaction Date'] == '2026-09-25'


def test_one_invalid_document_rejects_partial_history():
    recent={'form':['4','4'],'accessionNumber':['1','2'],
            'primaryDocument':['form4.xml','form4.xml'],'filingDate':['2026-09-25']*2}
    response=SimpleNamespace(ok=True,json=lambda:{'filings':{'recent':recent}})
    fn,get=insider_function(lambda:1.,response)
    get.side_effect=[response,SimpleNamespace(ok=True,text=RAW_XML),
                     SimpleNamespace(ok=True,text='<html><body>SEC display</body></html>')]
    result=fn('TEST',10.,1000.)
    assert get.call_count == 3
    assert pd.isna(result['Insider Transactions % Est'])
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'invalid ownership XML' in result['Insider Activity Flag']


def test_actual_sec_sample_and_namespaced_variant_parse_same_transaction():
    fn,_=insider_function(lambda:1.,None)
    parse=fn.__globals__['_parse_form4_transactions']
    raw=Path('tests/fixtures/sec_form4_raw_2026-06-02.xml').read_text()
    rows=parse(raw,filing_date='2026-06-02',filing_accession='0001341439-26-000042')
    assert len(rows) == 1
    assert rows[0]['Insider Name'] == 'BERG JEFFREY'
    assert rows[0]['Transaction Code'] == 'M'
    assert rows[0]['Shares'] == 2114
    assert rows[0]['Transaction Date'] == '2026-05-31'
    namespaced=raw.replace('<ownershipDocument>','<ownershipDocument xmlns="urn:sec:ownership">')
    pd.testing.assert_frame_equal(
        pd.DataFrame(parse(namespaced,filing_date='2026-06-02',filing_accession='0001341439-26-000042')),
        pd.DataFrame(rows),
    )
    raw_document=fn.__globals__['_form4_raw_document']
    assert raw_document('xslF345X05/ownership.xml') == 'ownership.xml'
    assert raw_document('form4.xml') == 'form4.xml'


def test_actual_collector_resumes_sources_without_publishing_partial_counts(tmp_path):
    from collectors.insider_access import InsiderDocumentCache
    recent = {'form': ['4', '4'],
              'accessionNumber': ['0000000001-26-000001', '0000000001-26-000002'],
              'primaryDocument': ['form4.xml'] * 2, 'filingDate': ['2026-09-25'] * 2}
    index = SimpleNamespace(ok=True, json=lambda: {'filings': {'recent': recent}})
    valid = RAW_XML.replace('<ownershipDocument>',
        '<ownershipDocument><documentType>4</documentType><issuer><issuerCik>1</issuerCik></issuer>')
    fn, get = insider_function(lambda: 1., index)
    fn.__globals__['_insider_document_cache'] = InsiderDocumentCache(tmp_path, monotonic=lambda: 1.)
    get.side_effect = [index, SimpleNamespace(ok=True, text=valid), TimeoutError('slow second filing')]
    partial = fn('TEST', 10., 1000.)
    assert pd.isna(partial['Insider Buy Count 180D'])
    assert len(list((tmp_path / 'insider_form4_documents').glob('*.json'))) == 1
    get.reset_mock()
    get.side_effect = [index, SimpleNamespace(ok=True, text=valid)]
    fn.__globals__['_insider_document_cache'] = InsiderDocumentCache(tmp_path, monotonic=lambda: 1.)
    complete = fn('TEST', 10., 1000.)
    assert get.call_count == 2  # index plus only the previously unavailable document
    assert complete['Insider Buy Count 180D'] == 2
    assert complete['Insider Buy Shares 180D'] == 20


def test_same_session_failed_aggregate_retries_while_checked_zero_is_reused():
    from collectors.ownership_fields import insider_input_basis
    tree = ast.parse(Path('collectors/smcolab_extended.py').read_text())
    loop = next(node for node in tree.body if isinstance(node, ast.For)
                and 'insider_input_basis' in ast.unparse(node))
    basis = insider_input_basis(10., 1000.)
    def record(flag):
        return {'target_date': '2026-10-02', 'schema_version': 7,
                'input_basis': basis, 'data': {'Insider Activity Flag': flag}}
    env = {'pd': pd, 'np': np, 'TARGET_DATE_STR': '2026-10-02',
           'insider_input_basis': insider_input_basis, 'insider_rows': [], 'fetch_jobs': [],
           'insider_cache': {'FAILED': record('Not Verified (filing request failed)'),
                             'EMPTY': record('No Form 4 filings in lookback')},
           'result_df': pd.DataFrame([{'Yahoo Ticker': ticker, 'Insider Ownership': 10.,
                                      'Shares Outstanding': 1000.} for ticker in ['FAILED', 'EMPTY']])}
    exec(compile(ast.Module(body=[loop], type_ignores=[]), '<actual insider cache loop>', 'exec'), env)
    assert env['fetch_jobs'] == [('FAILED', 10., 1000.)]
    assert env['insider_rows'] == [{'Insider Activity Flag': 'No Form 4 filings in lookback'}]


def test_actual_collector_completes_25_filing_history_with_per_issuer_20_request_cap(tmp_path):
    from collectors.insider_access import InsiderDocumentCache, InsiderDocumentRequestLimit
    recent = {'form': ['4'] * 25,
              'accessionNumber': [f'0000000001-26-{i:06d}' for i in range(1, 26)],
              'primaryDocument': ['form4.xml'] * 25, 'filingDate': ['2026-09-25'] * 25}
    index = SimpleNamespace(ok=True, json=lambda: {'filings': {'recent': recent}})
    valid = RAW_XML.replace('<ownershipDocument>',
        '<ownershipDocument><documentType>4</documentType><issuer><issuerCik>1</issuerCik></issuer>')
    fn, get = insider_function(lambda: 1., index)
    fn.__globals__['InsiderDocumentRequestLimit'] = InsiderDocumentRequestLimit
    for expected_requests, expected_saved, complete in [(20, 20, False), (5, 25, True), (0, 25, True)]:
        get.reset_mock()
        get.side_effect = [index] + [SimpleNamespace(ok=True, text=valid)] * expected_requests
        fn.__globals__['_insider_document_cache'] = InsiderDocumentCache(tmp_path, monotonic=lambda: 1.)
        result = fn('TEST', 10., 10000.)
        assert get.call_count == expected_requests + 1  # submission index has a separate bound
        assert len(list((tmp_path / 'insider_form4_documents').glob('*.json'))) == expected_saved
        if complete:
            assert result['Insider Buy Count 180D'] == 25
            assert result['Insider Buy Shares 180D'] == 250
        else:
            assert pd.isna(result['Insider Buy Count 180D'])
            assert 'XML request limit' in result['Insider Activity Flag']


def _amendment_collector(tmp_path, *, partial=False, missing=False):
    """Synthetic complete index with three real SEC XMLs; not live issuer coverage."""
    from collectors.insider_access import InsiderDocumentCache
    from collectors.insider_amendments import reconcile_verified_history
    fixture = Path('tests/fixtures/amendments_oct9')
    accessions = ['0001610717-26-000328', '0001610717-26-000292', '0001610717-26-000291']
    recent = {'form': ['4/A', '4', '4'], 'accessionNumber': accessions,
              'primaryDocument': ['form4a.xml', 'form4.xml', 'form4.xml'],
              'filingDate': ['2026-07-08', '2026-06-24', '2026-06-24']}
    index = SimpleNamespace(ok=True, json=lambda: {'filings': {'files': [], 'recent': recent}})
    documents = [(fixture / (a + '.xml')).read_text() for a in accessions]
    if partial:
        documents[0] = documents[0].replace('restates in its entirety', 'corrects selected lines in')
    fn, get = insider_function(lambda: 1., index)
    fn.__globals__.update({'TARGET_DATE_STR': '2026-07-08',
                          'SEC_TICKER_MAP': {'TEST': {'SEC CIK': 1611115}},
                          '_insider_amendment_resolver': reconcile_verified_history,
                          '_insider_document_cache': InsiderDocumentCache(tmp_path, monotonic=lambda: 1.)})
    get.side_effect = ([index, SimpleNamespace(ok=False)] if missing else
                      [index] + [SimpleNamespace(ok=True, text=x) for x in documents])
    return fn, get, documents


def test_actual_collector_replaces_verified_full_restatement_once(tmp_path):
    fn, get, documents = _amendment_collector(tmp_path)
    result = fn('TEST', 10., 1000000.)
    # Expected totals come only from effective sources, including the unrelated owner.
    parse = fn.__globals__['_parse_form4_transactions']
    effective = parse(documents[0], filing_date='2026-07-08', filing_accession='328')
    effective += parse(documents[2], filing_date='2026-06-24', filing_accession='291')
    expected = fn.__globals__['_summarize_form4_transactions'](
        effective, pd.Timestamp('2026-07-08').date() - pd.Timedelta(days=180),
        '2026-07-08', 10., 1000000.)
    assert get.call_count == 4
    assert result['Insider Sell Count 180D'] == expected['Insider Sell Count 180D'] == 2
    assert result['Insider Sell Shares 180D'] == expected['Insider Sell Shares 180D']
    assert result['Insider Sell Shares 180D'] < expected['Insider Sell Shares 180D'] + 17950
    assert result['Insider Source'] == 'SEC Form 4; uniquely linked full restatements'
    # Warm repeat validates cached XMLs without spending more document requests.
    get.reset_mock()
    get.side_effect = [SimpleNamespace(ok=True, json=lambda: {'filings': {'files': [], 'recent': {
        'form': ['4/A', '4', '4'],
        'accessionNumber': ['0001610717-26-000328', '0001610717-26-000292', '0001610717-26-000291'],
        'primaryDocument': ['form4a.xml', 'form4.xml', 'form4.xml'],
        'filingDate': ['2026-07-08', '2026-06-24', '2026-06-24']}}})]
    again = fn('TEST', 10., 1000000.)
    assert get.call_count == 1
    assert again['Insider Sell Shares 180D'] == result['Insider Sell Shares 180D']


def test_actual_collector_partial_restatement_rejects_entire_aggregate(tmp_path):
    fn, get, _ = _amendment_collector(tmp_path, partial=True)
    result = fn('TEST', 10., 1000000.)
    assert get.call_count == 4
    assert pd.isna(result['Insider Sell Count 180D'])
    assert pd.isna(result['Insider Transactions % Est'])
    assert 'amendment reconciliation' in result['Insider Activity Flag']


def test_actual_collector_missing_amendment_rejects_entire_aggregate(tmp_path):
    fn, get, _ = _amendment_collector(tmp_path, missing=True)
    result = fn('TEST', 10., 1000000.)
    assert get.call_count == 2
    assert pd.isna(result['Insider Sell Count 180D'])
    assert pd.isna(result['Insider Transactions % Est'])
