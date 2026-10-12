"""Regressions for failures observed in fresh full run 38103394129."""
import ast
import gzip
import json
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from collectors.field_enrichment import TestedEnrichment


ROOT = Path(__file__).resolve().parents[1]


def collector_tree():
    return ast.parse((ROOT / 'collectors/smcolab_extended.py').read_text())


def test_form4_parser_uses_actual_runtime_timezone_and_real_xml():
    tree = collector_tree()
    names = {'_form4_xml_root', '_parse_form4_transactions', '_xml_value', 'safe_number'}
    body = [node for node in tree.body if
            isinstance(node, ast.FunctionDef) and node.name in names or
            isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'ET'
                                                 for t in node.targets)]
    ns = dict(ZoneInfo=ZoneInfo, pd=pd, np=np)
    exec(compile(ast.Module(body=body, type_ignores=[]), '<runtime Form 4>', 'exec'), ns)
    assert isinstance(ns['ET'], ZoneInfo)
    xml = (ROOT / 'tests/fixtures/sec_form4_raw_2026-06-02.xml').read_text()
    assert ns['_form4_xml_root'](xml).tag == 'ownershipDocument'
    rows = ns['_parse_form4_transactions'](xml, filing_date='2026-06-02')
    assert rows and rows[0]['Transaction Code'] == 'M'
    assert rows[0]['Insider Name'] == 'BERG JEFFREY'
    assert ns['_form4_xml_root']('<html>Service unavailable</html>') is None
    assert ns['_form4_xml_root']('broken XML') is None


def test_actual_insider_fetch_populates_with_timezone_in_runtime():
    from test_insider_budget import insider_function, RAW_XML
    recent = {'form': ['4'], 'accessionNumber': ['0000000001-26-000001'],
              'primaryDocument': ['xslF345X06/form4.xml'], 'filingDate': ['2026-09-25']}
    index = SimpleNamespace(ok=True, json=lambda: {'filings': {'recent': recent}})
    fetch, get = insider_function(lambda: 1., index)
    fetch.__globals__['ET'] = ZoneInfo('America/New_York')
    get.side_effect = [index, SimpleNamespace(ok=True, text=RAW_XML)]
    row = fetch('TEST', 10., 1000.)
    assert row['Insider Buy Count 180D'] == 1
    assert row['Insider Buy Shares 180D'] == 10
    assert row['Insider Net Value 180D'] == 50
    assert row['Latest Insider Transaction Date'] == '2026-09-25'


def test_missing_price_metadata_saves_strict_provenance_without_changing_values(tmp_path):
    client = TestedEnrichment('2026-10-09', '2026-10-11T03:11:30Z', tmp_path, tmp_path)
    frame = pd.DataFrame([{'Ticker': 'TEST', 'Price': np.nan}])
    meta = {'source': 'Alpaca historical SIP trades', 'regular_close': np.nan,
            'components': [np.float64(np.inf), -np.inf, pd.NA, pd.NaT, np.int64(12), True]}
    client.replace(frame, 0, 'TEST', 'After-Hours Volume', 20., meta, 'sip_postclose_volume_including_auction_v1')
    out = client.finalize(frame)
    text = (client.out / 'field_provenance.json').read_text()
    record = json.loads(text, parse_constant=lambda item: (_ for _ in ()).throw(ValueError(item)))
    saved = record['fields']['TEST']['After-Hours Volume']
    assert saved['regular_close'] is None
    assert saved['components'] == [None, None, None, None, 12, True]
    assert out.loc[0, 'After-Hours Volume'] == 20.
    assert pd.isna(out.loc[0, 'Price'])
    assert out.loc[0, 'Enrichment Source Status'] == 'SOURCES_RETRIEVED'
    assert np.isnan(client.fields['TEST']['After-Hours Volume']['regular_close'])
    path = client.save('missing_metadata.json.gz', meta)
    with gzip.open(path, 'rt') as stream:
        assert json.load(stream)['regular_close'] is None


def test_news_retry_uses_only_current_missing_names_in_archive_mode():
    node = next(n for n in collector_tree().body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == 'missing_news_symbols' for t in n.targets))
    frame = pd.DataFrame({'Yahoo Ticker': ['ARCHIVE', 'CURRENT', 'KNOWN', 'UNKNOWN'],
                          'News Title': [np.nan, np.nan, 'Existing', np.nan],
                          'Current Filter Match': [False, True, True, None]})
    ns = dict(result_df=frame, ARCHIVE_CAPTURE=True)
    exec(compile(ast.Module(body=[node], type_ignores=[]), '<actual news retry selection>', 'exec'), ns)
    assert ns['missing_news_symbols'] == ['CURRENT']
    ns['ARCHIVE_CAPTURE'] = False
    exec(compile(ast.Module(body=[node], type_ignores=[]), '<standalone news retry selection>', 'exec'), ns)
    assert ns['missing_news_symbols'] == ['ARCHIVE', 'CURRENT', 'UNKNOWN']


def test_initial_news_priority_retains_archive_requests():
    stage = next(n for n in collector_tree().body if isinstance(n, ast.If)
                 and isinstance(n.test, ast.Name) and n.test.id == 'news_fetch_requests')
    priority = stage.body[0]
    frame = pd.DataFrame({'Yahoo Ticker': ['ARCHIVE', 'CURRENT', 'SECOND'],
                          'Current Price Filter Match': [False, True, True]})
    ns = dict(result_df=frame, ARCHIVE_CAPTURE=True,
              news_fetch_requests=[('ARCHIVE', 'A'), ('CURRENT', 'C'), ('SECOND', 'S')])
    exec(compile(ast.Module(body=[priority], type_ignores=[]), '<actual initial news priority>', 'exec'), ns)
    assert ns['news_fetch_requests'] == [('CURRENT', 'C'), ('SECOND', 'S'), ('ARCHIVE', 'A')]


def test_five_year_batch_uses_outer_worker_limit_without_nested_threads():
    tree = collector_tree()
    fetch = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                 and n.name == 'fetch_all_time_batch')
    calls = []
    ns = dict(yf=SimpleNamespace(download=lambda **kw: calls.append(kw) or pd.DataFrame()),
              pd=pd, TARGET_DATE=pd.Timestamp('2026-10-09'),
              five_year_history_request=lambda target: ('2021-10-09', '2026-10-10'))
    exec(compile(ast.Module(body=[fetch], type_ignores=[]), '<actual history batch>', 'exec'), ns)
    ns['fetch_all_time_batch'](['CURRENT'])
    assert calls[0]['threads'] is False
    assert calls[0]['start'] == '2021-10-09'
    assert calls[0]['end'] == '2026-10-10'
