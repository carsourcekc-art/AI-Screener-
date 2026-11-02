"""Offline report bounds, source fidelity, provider protection and caller wiring."""
from datetime import datetime
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import pandas as pd
import pandas_market_calendars as mcal
import pytest
import requests
from screener.market_news import collect_market_news, report_window, window_stories
from screener.market_report import benchmark_changes, render_market_report, write_market_reports
from collectors.news_api_budget import NewsApiBudget
SESSION = '2026-10-30'
CUTOFF = datetime.fromisoformat('2026-10-30T20:00:00-04:00')


def story(title='Federal Reserve announces rate decision', published='2026-10-30T14:00:00-04:00', **extra):
    return dict(title=title, url='https://publisher.example/' + title.replace(' ', '_'),
                published_at=published, source='Source', **extra)


class OfflineHttp:
    def __init__(self, rows=None, failure=None):
        self.calls, self.rows, self.failure = [], rows, failure

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.failure:
            response = requests.Response(); response.status_code = self.failure; response._content = b'rate limited'
            raise requests.HTTPError(response=response)
        if 'finnhub' in url:
            return SimpleNamespace(status_code=200, headers={}, raise_for_status=lambda: None, json=lambda: self.rows)
        rss = b'<rss><channel><item><title>Global banks report earnings growth</title><link>https://publisher.example/banks</link><pubDate>Fri, 30 Oct 2026 15:00:00 GMT</pubDate></item></channel></rss>'
        return SimpleNamespace(status_code=200, headers={}, content=rss, raise_for_status=lambda: None)


def test_cumulative_calendar_windows_and_boundary_cutoff():
    rows = [story('Today market event released', '2026-10-30T12:00:00-04:00'),
            story('Week boundary market event', '2026-10-24T00:00:00-04:00'),
            story('Old week market event', '2026-10-23T23:59:59-04:00'),
            story('Month boundary market event', '2026-10-03T00:00:00-04:00'),
            story('Older event excluded', '2026-10-02T23:59:59-04:00'),
            story('Future event excluded', '2026-10-30T20:00:01-04:00')]
    assert [r['title'] for r in window_stories(rows, 'daily', SESSION, CUTOFF)] == ['Today market event released']
    assert len(window_stories(rows, 'weekly', SESSION, CUTOFF)) == 2
    assert len(window_stories(rows, 'monthly', SESSION, CUTOFF)) == 4
    low, high = report_window('daily', SESSION, datetime.fromisoformat('2026-11-01T12:00:00-05:00'))
    assert low.date().isoformat() == SESSION == high.date().isoformat()


def test_date_precision_future_unknown_and_duplicate_rejected():
    rows = [story('Date only earnings retained', '2026-10-29'), story('Today time unknown', '2026-10-30'),
            story('No date title', None), story('Naive time title', '2026-10-29T12:00:00'),
            story('Future day title', '2026-10-31'), story('Date only earnings retained', '2026-10-29')]
    accepted = window_stories(rows, 'monthly', SESSION, CUTOFF)
    assert len(accepted) == 1 and accepted[0]['published_at'] == '2026-10-29'
    assert accepted[0]['publication_precision'] == 'date'


def test_21_session_return_requires_all22_real_closes():
    sessions = mcal.get_calendar('NYSE').schedule(start_date='2026-09-01', end_date=SESSION).index[-22:]
    complete = pd.DataFrame({'Close': list(range(100, 122))}, index=sessions)
    future = pd.DataFrame({'Close': [999]}, index=pd.to_datetime(['2026-11-02']))
    data = benchmark_changes({'SPY': pd.concat([complete, future]), 'GAP': complete.drop(sessions[3]),
                              'SHORT': complete.iloc[-6:], 'BAD': complete.assign(Close=float('inf')),
                              'DUP': pd.concat([complete, complete.iloc[-1:]])}, SESSION)
    assert data['SPY']['month_pct'] == pytest.approx(21)
    assert data['SPY']['week_pct'] == pytest.approx((121 / 116 - 1) * 100)
    assert data['SPY']['month_start'] == sessions[0].date().isoformat()
    assert data['GAP']['month_pct'] is None and data['SHORT']['month_pct'] is None
    assert 'BAD' not in data and 'DUP' not in data


def test_one_broad_request_reuses_ledger_and_replays_receipt(tmp_path):
    http = OfflineHttp([{'headline': 'Outside company announces new product', 'url': 'https://publisher.example/outside',
                         'datetime': int(CUTOFF.timestamp()) - 60, 'source': 'API publisher', 'related': 'ZZZ'}])
    usage = tmp_path / 'durable_usage.json'; budget = NewsApiBudget(usage); budget.reserve('finnhub')
    before = budget.allowance('finnhub', day_limit=100)
    env = {'FINNHUB_API_KEY': 'offline-key', 'SCREENER_PROVIDER_USAGE_PATH': str(usage)}
    frame = pd.DataFrame({'Ticker': ['AAA']})
    args = dict(session=SESSION, cutoff=CUTOFF, destination=tmp_path / 'run', cache_dir=tmp_path / 'cache', client=http, env=env)
    rows, report = collect_market_news(frame, **args)
    assert len(http.calls) == report['provider_requests'] == 1
    assert report['public_feed_requests'] == 0 and report['status'] == 'PARTIAL'
    assert rows[0]['symbols'] == ['ZZZ'] and rows[0]['provenance'] == 'api_supplied_publisher_not_checked'
    assert budget.allowance('finnhub', day_limit=100) == before - 1
    rows, report = collect_market_news(frame, **args)
    assert report['replayed'] and len(http.calls) == 1
    assert 'offline-key' not in (tmp_path / 'run/market_news.json').read_text()


def test_shared_cooldown_blocks_api_and_public_feeds_are_bounded(tmp_path):
    usage = tmp_path / 'usage.json'; budget = NewsApiBudget(usage)
    budget.record_provider_outcome('finnhub', 'rate_limited', cooldown_seconds=100)
    http = OfflineHttp([])
    rows, report = collect_market_news(pd.DataFrame(), session=SESSION, cutoff=CUTOFF, destination=tmp_path / 'run',
        cache_dir=tmp_path / 'cache', client=http, env={'FINNHUB_API_KEY': 'fake', 'SCREENER_PROVIDER_USAGE_PATH': str(usage)})
    assert report['provider_requests'] == 0 and report['public_feed_requests'] == 2
    assert len(http.calls) == 2 and len(rows) == 1
    assert budget.provider_state('finnhub')['cooldown_active']


def test_missing_all_sources_preserves_saved_ticker_and_partial_report(tmp_path):
    frame = pd.DataFrame({'Ticker': ['AAA'], 'Sector': ['Technology'], 'Industry': ['Software'],
        'News Title': ['Alpha reports quarterly earnings'], 'News URL': ['https://issuer.example/earnings'],
        'News Published At': ['2026-10-29T12:00:00Z'], 'News Summary': ['Quarterly revenue increased.'],
        'News Source': ['Saved API'], 'News Provenance': ['api_supplied_publisher_not_checked']})
    http = OfflineHttp(failure=503)
    rows, report = collect_market_news(frame, session=SESSION, cutoff=CUTOFF, destination=tmp_path / 'run',
                                     cache_dir=tmp_path / 'cache', client=http, env={})
    assert len(rows) == 1 and report['broad_stories'] == 0 and report['status'] == 'PARTIAL' and len(http.calls) == 2
    monthly = render_market_report(frame, {}, SESSION, rows, period='monthly', cutoff=CUTOFF, news_report=report)
    assert 'Alpha reports quarterly earnings' in monthly and 'Quarterly revenue increased.' in monthly
    assert '21 trading sessions' in monthly and 'unavailable' in monthly and 'PARTIAL' in monthly
    assert 'screener: AAA' in monthly and 'not Gemini digests' in monthly


def test_distinct_reports_and_missing_news_do_not_invent_events(tmp_path):
    rows = [story(), story('Banks announce industry expansion', '2026-10-25T12:00:00Z'),
            story('Outside company releases earnings', '2026-10-08T12:00:00Z', symbols=['ZZZ'])]
    changes = {'SPY': {'day_pct': 1, 'week_pct': 2, 'month_pct': 3}}
    write_market_reports(pd.DataFrame({'Ticker': ['AAA']}), changes, SESSION, cutoff=CUTOFF, destination=tmp_path, headlines=rows)
    daily, weekly, monthly = [(tmp_path / f'market_report_{period}.md').read_text() for period in ('daily', 'weekly', 'monthly')]
    assert 'Banks announce' not in daily and 'Banks announce' in weekly
    assert 'Outside company' not in weekly and 'Outside company' in monthly
    assert '+1.00%' in daily and '+2.00%' in weekly and '+3.00%' in monthly
    assert (tmp_path / 'market_report.md').read_text() == daily
    assert 'No qualifying sourced item' in daily and 'no event occurred' in daily


def test_production_extras_collector_called_once_and_evidence_saved(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location('market_extras_test', root / 'scripts/enrich_research.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    calls = []
    def collect(frame, **kwargs):
        calls.append(kwargs)
        return [story()], {'status': 'PARTIAL', 'stories': [story()], 'coverage': 'Offline fixture'}
    monkeypatch.setenv('SCREENER_GPT_RESEARCH_ENABLED', '0'); monkeypatch.setenv('SCREENER_SKIP_GEMINI', '1')
    frame, report = module.enrich(pd.DataFrame({'Ticker': ['AAA']}), session=SESSION, cutoff=CUTOFF,
        destination=tmp_path, cache_dir=tmp_path / 'cache', settings={},
        benchmark_fetcher=lambda *_: ({}, {'status': 'PARTIAL'}), market_news_collector=collect)
    assert len(calls) == 1 and report['stages']['market_news'] == 'PARTIAL'
    assert json.loads((tmp_path / 'market_news.json').read_text())['coverage'] == 'Offline fixture'
    assert all((tmp_path / name).exists() for name in ['market_report.md', 'market_report_daily.md', 'market_report_weekly.md', 'market_report_monthly.md'])


def test_generic_profiles_and_unrelated_lifestyle_titles_are_not_market_news():
    rows = [story('Travel tips for a sunny weekend'), story('Alpha stock quote and company profile'), story()]
    accepted = window_stories(rows, 'daily', SESSION, CUTOFF)
    assert [row['title'] for row in accepted] == ['Federal Reserve announces rate decision']
