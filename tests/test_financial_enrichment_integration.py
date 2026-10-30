"""Exercise the real financial stage and collector wiring without provider calls."""
import ast
from datetime import datetime, timezone
import json
from pathlib import Path

import pandas as pd
import pytest
import requests

from collectors import financial_enrichment as financial
from collectors.news_api_budget import NewsApiBudget
from collectors.priority_financials import PriorityFinancials
from screener.compact import export_frame


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError('Offline check attempted network access')
    monkeypatch.setattr(requests.sessions.Session, 'request', blocked)


def test_real_stage_preserves_values_and_exports_distinct_ownership_evidence(tmp_path):
    calls, checkpoints = [], []
    def yahoo(symbol, asof, cache, fields, **kwargs):
        calls.append((symbol, fields))
        return {'EPS Growth This Year': 50, 'EPS Growth This Year Status': 'OK',
                'EPS Growth This Year Source': 'saved Yahoo table',
                'Total Debt/Equity': .4, 'Total Debt/Equity Status': 'OK',
                'Financial Detail Status': 'OK'}
    class APIs:
        def __init__(self, *args, **kwargs):
            pass
        def apply(self, frame, asof):
            frame['Analyst Recom'] = 2
            return frame, {'fills': [{'field': 'Analyst Recom'}]}
    initial = pd.DataFrame([{'Ticker': 'ABC', 'Yahoo Ticker': float('nan'),
        'LT Debt/Equity': .2, 'LT Debt/Equity Source': 'keep original',
        'EPS Growth This Year Status': 'DEFERRED', 'Institutional Transactions % Est': 8,
        'Institutional Transactions Status': 'OK_LISTED_HOLDER_SAMPLE',
        'Institutional Transactions Source': 'Yahoo listed holder sample'}])
    result, report = financial.enrich_financial_fields(initial, '2026-10-30', tmp_path,
        yahoo_fetcher=yahoo, priority_factory=APIs, on_checkpoint=lambda f: checkpoints.append(f.copy()))
    assert calls == [('ABC', ['EPS Growth This Year', 'Total Debt/Equity'])]
    assert result.at[0, 'LT Debt/Equity'] == .2
    assert result.at[0, 'LT Debt/Equity Source'] == 'keep original'
    assert result.at[0, 'EPS Growth This Year Status'] == 'OK'
    assert result.at[0, 'Institutional Transactions Status'] == 'UNSUPPORTED_NO_TOTAL_OWNERSHIP_SNAPSHOTS'
    assert result.at[0, 'Institutional Holder Sample Transactions Status'] == 'OK_LISTED_HOLDER_SAMPLE'
    assert report['pending_fields']['Institutional Transactions'] == 1
    assert checkpoints[-1].equals(result)
    exported = export_frame(result, {'columns': ['Institutional Transactions', 'EPS Growth This Year'],
                                     'percent_columns': ['Institutional Transactions', 'EPS Growth This Year']})
    assert exported.at[0, 'Institutional Transactions'] == ''
    assert exported.at[0, 'Institutional Holder Sample Transactions % Est'] == '8.00%'
    assert exported.at[0, 'EPS Growth This Year'] == '50.00%'
    assert json.loads((tmp_path / 'financial_enrichment_report.json').read_text())['status'] == 'COMPLETE_WITH_GAPS'


def test_api_failure_recovers_saved_fill_without_losing_yahoo(tmp_path):
    class APIs:
        def __init__(self, *args, **kwargs):
            pass
        def apply(self, frame, asof):
            frame['EPS Surprise'] = 7
            frame.to_csv(tmp_path / 'priority_checkpoint.csv', index=False)
            raise ValueError('simulated later failure')
    def yahoo(*args, **kwargs):
        return {'EPS Growth This Year': 25, 'Financial Detail Status': 'PARTIAL'}
    result, report = financial.enrich_financial_fields(pd.DataFrame([{'Ticker': 'ABC'}]),
        '2026-10-30', tmp_path, yahoo_fetcher=yahoo, priority_factory=APIs)
    assert result.at[0, 'EPS Growth This Year'] == 25
    assert result.at[0, 'EPS Surprise'] == 7
    assert report['provider_stage_error'] == 'ValueError'


def test_new_api_fill_replaces_stale_metadata_but_preserves_accepted_values(tmp_path):
    collector = PriorityFinancials(tmp_path, env={})
    frame = pd.DataFrame([{'Ticker': 'ABC', 'Analyst Recom': None,
        'Analyst Recom Status': 'DEFERRED', 'Analyst Recom Source': 'old source',
        'Analyst Recom Period': 'old period'}])
    collector.put(frame, 0, 'Analyst Recom', 2.5, 'Finnhub', 'counts', period='2026-10-01')
    assert frame.at[0, 'Analyst Recom Status'] == 'FILLED_API'
    assert frame.at[0, 'Analyst Recom Source'] == 'Finnhub:counts'
    assert frame.at[0, 'Analyst Recom Period'] == '2026-10-01'
    collector.put(frame, 0, 'Analyst Recom', 1, 'other', 'other')
    assert frame.at[0, 'Analyst Recom'] == 2.5
    assert frame.at[0, 'Analyst Recom Source'] == 'Finnhub:counts'


def test_news_and_financial_callers_share_finnhub_request_slots(tmp_path):
    now = datetime(2026, 10, 30, tzinfo=timezone.utc)
    news = NewsApiBudget(tmp_path / 'usage.json', lambda: now)
    financials = NewsApiBudget(tmp_path / 'usage.json', lambda: now)
    assert news.claim_interval('finnhub', min_interval_seconds=1.25) == 0
    assert financials.claim_interval('finnhub', min_interval_seconds=1.25) == 1.25
    assert news.claim_interval('finnhub', min_interval_seconds=1.25) == 2.5


def test_actual_collector_financial_block_invokes_stage_and_resets_export_alarm(tmp_path, monkeypatch):
    tree = ast.parse(Path('collectors/smcolab_extended.py').read_text())
    block = next(node for node in tree.body if isinstance(node, ast.If)
                 and any(isinstance(item, ast.ImportFrom) and item.module == 'collectors.financial_enrichment'
                         for item in ast.walk(node)))
    calls, alarms, checkpoints = [], [], []
    def stage(frame, asof, destination, **kwargs):
        calls.append((asof, destination, kwargs))
        output = frame.copy()
        output['Total Debt/Equity'] = .4
        return output, {}
    monkeypatch.setattr(financial, 'enrich_financial_fields', stage)
    scope = {'RESEARCH_MODE': True, 'os': __import__('os'), '_BootstrapPath': Path,
        'CACHE_DIR': tmp_path, 'TARGET_DATE_STR': '2026-10-30', 'advanced_cache': {},
        'result_df': pd.DataFrame([{'Ticker': 'ABC'}]),
        '_research_checkpoint': lambda f: checkpoints.append(f.copy()),
        '_compact_mark_stage': lambda *args: alarms.append(args)}
    monkeypatch.setenv('SCREENER_SOURCE_OUTPUT_DIR', str(tmp_path))
    exec(compile(ast.Module(body=[block], type_ignores=[]), 'collector-financial-block', 'exec'), scope)
    assert calls[0][1] == tmp_path / 'financial_apis'
    assert calls[0][2]['on_checkpoint'] is scope['_research_checkpoint']
    assert checkpoints[-1].at[0, 'Total Debt/Equity'] == .4
    assert alarms[-1][0] == 'final_fields_and_exports'


def test_runner_recovery_uses_final_collector_metadata(tmp_path):
    tree = ast.parse(Path('scripts/run_research.py').read_text())
    loop = next(node for node in ast.walk(tree) if isinstance(node, ast.For)
                and isinstance(node.target, ast.Name) and node.target.id == 'path'
                and 'priority_checkpoint.csv' in ast.unparse(node.iter))
    output = tmp_path
    early = output / 'financial_apis/priority_checkpoint.csv'
    early.parent.mkdir()
    checkpoint, extended = output / 'checkpoint.csv', output / 'extended.csv'
    pd.DataFrame([{'Ticker': 'ABC', 'Institutional Transactions Status': 'OK_LISTED_HOLDER_SAMPLE',
                   'EPS Surprise': 5}]).to_csv(early, index=False)
    pd.DataFrame([{'Ticker': 'ABC', 'Institutional Transactions Status': 'UNSUPPORTED_NO_TOTAL_OWNERSHIP_SNAPSHOTS'}]).to_csv(checkpoint, index=False)
    pd.DataFrame([{'Ticker': 'ABC', 'Price': 20}]).to_csv(extended, index=False)
    scope = {'output': output, 'checkpoint': checkpoint, 'extended': extended,
             'collected': pd.DataFrame(), 'pd': pd}
    exec(compile(ast.Module(body=[loop], type_ignores=[]), 'runner-recovery', 'exec'), scope)
    assert scope['collected'].at[0, 'Institutional Transactions Status'] == 'UNSUPPORTED_NO_TOTAL_OWNERSHIP_SNAPSHOTS'
    assert scope['collected'].at[0, 'EPS Surprise'] == 5
    assert scope['collected'].at[0, 'Price'] == 20
