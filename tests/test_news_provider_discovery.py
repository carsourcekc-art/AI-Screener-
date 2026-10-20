from datetime import datetime, timedelta, timezone
import json
import pytest
import requests

from collectors.news_provider_discovery import KeyedNewsDiscovery, company_groups, company_query
from collectors.news_ledger import RollingNewsSources


class Client:
    def __init__(self, payload, status=200):
        self.payload, self.status, self.calls = payload, status, []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        response = requests.Response()
        response.status_code = self.status
        response._content = json.dumps(self.payload).encode()
        return response


def test_query_batching_and_no_loss():
    rows = [{'Ticker': str(i), 'Company': 'Long technology issuer number ' + str(i) + ' Holdings'} for i in range(20)]
    groups = list(company_groups(rows))
    assert [r['Ticker'] for group in groups for r in group] == [r['Ticker'] for r in rows]
    assert all(len(company_query(group)) <= 100 and len(group) <= 5 for group in groups)


def test_vendor_date_future_and_unrelated_records_excluded():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    items = [{'title': 'Gorman-Rupp reports results', 'link': 'https://publisher.example/story', 'pubDate': '2026-10-13 12:00:00', 'pubDateTZ': 'UTC'},
             {'title': 'Gorman-Rupp future result', 'link': 'https://publisher.example/future', 'pubDate': (cutoff + timedelta(seconds=1)).isoformat()},
             {'title': 'Unrelated result', 'link': 'https://publisher.example/other', 'pubDate': cutoff.isoformat(), 'symbol': ['GRC']}]
    client = Client({'status': 'success', 'results': items})
    discovery = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'GORMAN RUPP CO'}], cutoff, client, env={'newsdataio': 'SECRET'})
    result = discovery.load()
    assert len(result['items']) == 1
    assert not result['items'][0].get('publication_verified')
    assert result['pending'] > 0
    assert 'SECRET' not in json.dumps(discovery.report)
    assert client.calls[0][1]['allow_redirects'] is False
    assert client.calls[0][1]['params']['apikey'] == 'SECRET'


def test_stop_provider_after_error_and_preserve_other_source():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    client = Client({}, status=403)
    discovery = KeyedNewsDiscovery([{'Ticker': str(i), 'Company': 'Issuer name ' + str(i)} for i in range(12)], cutoff, client,
        env={'NEWSDATA_API_KEY': 'SECRET', 'ALPACA_API_KEY': 'OTHER', 'ALPACA_SECRET_KEY': 'THIRD'})
    result = discovery.load()
    assert len(client.calls) == 2
    assert len(result['failures']) == 2
    assert all(key not in json.dumps(discovery.report) for key in ('SECRET', 'OTHER', 'THIRD'))


def test_request_cap_is_explicit():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    client = Client({'status': 'success', 'results': []})
    discovery = KeyedNewsDiscovery([{'Ticker': str(i), 'Company': 'Issuer name ' + str(i)} for i in range(20)], cutoff, client,
        env={'NEWSDATA_API_KEY': 'SECRET'}, request_caps={'newsdata': 1, 'alpaca': 1})
    result = discovery.load()
    assert len(client.calls) == 1
    assert discovery.report['providers']['newsdata']['status'] == 'request_budget'
    assert result['pending'] > 0


def test_discovered_url_requires_original_publisher_time(tmp_path):
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    discovery = lambda: {'items': [{'content': {'title': 'Gorman Rupp reports results', 'canonicalUrl': {'url': 'https://publisher.example/story'}, 'pubDate': cutoff.isoformat()}}], 'successes': ['newsdata bounded discovery'], 'pending': 1}
    def getter(url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response.url = url
        response._content = b'<html><h1>Gorman Rupp reports results</h1></html>'
        return response
    source = RollingNewsSources(cache_dir=tmp_path, cutoff=cutoff, getter=getter, feeds=(), discovery=discovery)
    result = source.items_for('GRC', 'GORMAN RUPP CO')
    assert result.items == ()
    assert result.status == 'partial'
    assert any('original publication time unavailable' in x for x in result.failures)



class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.waits = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds


def test_alpaca_runs_before_newsdata_and_newsdata_is_paced():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    rows = [{'Ticker': str(i), 'Company': 'Issuer ' + str(i)} for i in range(12)]
    client = Client({'status': 'success', 'results': [], 'news': []})
    clock = FakeClock()
    discovery = KeyedNewsDiscovery(rows, cutoff, client,
        env={'NEWSDATA_API_KEY': 'NEWS', 'ALPACA_API_KEY': 'ALPACA', 'ALPACA_SECRET_KEY': 'SECRET'},
        monotonic=clock.monotonic, sleep=clock.sleep)
    discovery.load()

    assert 'alpaca.markets' in client.calls[0][0]
    assert all('newsdata.io' in call[0] for call in client.calls[1:])
    assert clock.waits == pytest.approx([30.1, 30.1])
    assert discovery.report['providers']['newsdata']['requests'] == 3
    assert discovery.report['providers']['newsdata']['rate_limit_wait_seconds'] == pytest.approx(60.2)


def test_newsdata_spacing_cannot_be_lowered_below_free_tier_limit():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match='at least 30.1 seconds'):
        KeyedNewsDiscovery([], cutoff, Client({}), env={}, newsdata_interval_seconds=30.0)
