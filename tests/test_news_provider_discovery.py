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


class PostClient(Client):
    def post(self, url, **kwargs):
        return self.get(url, **kwargs)


def test_marketaux_and_gnews_are_actually_called_with_full_window():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    client = Client({'data': [], 'articles': []})
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff, client,
        env={'MARKETAUX_API_TOKEN': 'PRIVATE_M', 'GNEWS_API_KEY': 'PRIVATE_G'})
    provider.load()
    assert len(client.calls) == 2
    assert client.calls[0][1]['params']['published_after'] < '2026-09-17'
    assert client.calls[1][1]['params']['from'] < '2026-09-17'
    assert not any(k in json.dumps(provider.report) for k in ('PRIVATE_M', 'PRIVATE_G'))


def test_alpaca_reads_next_page_without_refetching_first():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    class Pages(Client):
        def get(self, url, **kwargs):
            self.payload = {'news': [], 'next_page_token': 'page-2' if not self.calls else None}
            return super().get(url, **kwargs)
    client = Pages({})
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff, client,
        env={'ALPACA_API_KEY': 'K', 'ALPACA_SECRET_KEY': 'S'})
    provider.load()
    assert len(client.calls) == 2
    assert 'page_token' not in client.calls[0][1]['params']
    assert client.calls[1][1]['params']['page_token'] == 'page-2'


def test_monthly_fallback_is_basic_and_not_publication_verified(tmp_path):
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    client = PostClient({'results': [{'title': 'Gorman Rupp announces results',
                                    'url': 'https://publisher.example/results'}]})
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff, client,
        env={'PARALLEL_API_KEY': 'PRIVATE'}, budget_path=tmp_path / 'usage.json')
    items = provider.search('parallel', provider.rows[0])
    assert len(items) == 1 and not items[0].get('publication_verified')
    assert client.calls[0][1]['json']['mode'] == 'fast'
    assert len(client.calls[0][1]['json']['search_queries']) == 1
    assert 'PRIVATE' not in (tmp_path / 'usage.json').read_text()


def test_http_failure_stops_retries_and_counts_the_attempt(tmp_path):
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    client = PostClient({}, status=429)
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff, client,
        env={'TAVILY_API_KEY': 'PRIVATE'}, budget_path=tmp_path / 'usage.json')
    assert provider.search('tavily', provider.rows[0]) == []
    assert provider.search('tavily', provider.rows[0]) == []
    assert len(client.calls) == 1
    assert provider.budget.allowance('tavily', month_limit=1000) == 999


def test_empty_search_counts_against_durable_budget(tmp_path):
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff, PostClient({'results': []}),
        env={'TAVILY_API_KEY': 'PRIVATE'}, budget_path=tmp_path / 'usage.json')
    assert provider.search('tavily', provider.rows[0]) == []
    assert provider.budget.allowance('tavily', month_limit=1000) == 999


def test_finnhub_alias_is_used_for_bounded_company_news():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    stamp = int(datetime(2026, 10, 13, 12, tzinfo=timezone.utc).timestamp())
    client = Client([{'headline': 'Gorman-Rupp reports results',
                      'url': 'https://publisher.example/story', 'datetime': stamp}])
    clock = type('Clock', (), {
        'value': 0.0,
        'monotonic': lambda self: self.value,
        'sleep': lambda self, seconds: setattr(self, 'value', self.value + seconds),
    })()
    provider = KeyedNewsDiscovery(
        [{'Ticker': 'GRC', 'Company': 'GORMAN RUPP CO'}], cutoff, client,
        env={'FINNHUB_API': 'TEST_KEY'}, monotonic=clock.monotonic, sleep=clock.sleep)
    result = provider.load()
    assert any('finnhub.io/api/v1/company-news' in url for url, _ in client.calls)
    call = next(kwargs for url, kwargs in client.calls if 'finnhub.io' in url)
    assert call['headers']['X-Finnhub-Token'] == 'TEST_KEY'
    assert result['items'][0]['discovery_provider'] == 'finnhub'
    assert result['items'][0]['content']['pubDate'].startswith('2026-10-13T12:00:00')


def test_tavily_published_date_is_parsed():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    provider = KeyedNewsDiscovery(
        [{'Ticker': 'GRC', 'Company': 'GORMAN RUPP CO'}], cutoff, Client({}),
        env={'TAVILY_API': 'TEST_KEY'})
    items = provider._items('tavily', {'results': [{
        'title': 'Gorman-Rupp reports results',
        'url': 'https://publisher.example/story',
        'published_date': '2026-10-13T12:00:00Z',
    }]}, 'results')
    assert len(items) == 1
    assert items[0]['content']['pubDate'].startswith('2026-10-13T12:00:00')


def test_gnews_requests_are_spaced():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    class Clock:
        value = 0.0
        waits = []
        def monotonic(self): return self.value
        def sleep(self, seconds):
            self.waits.append(seconds)
            self.value += seconds
    clock = Clock()
    provider = KeyedNewsDiscovery([], cutoff, Client({}),
        monotonic=clock.monotonic, sleep=clock.sleep)
    provider._request('gnews', 'https://gnews.io/api/v4/search')
    provider._request('gnews', 'https://gnews.io/api/v4/search')
    assert clock.waits == pytest.approx([1.05])


def test_malformed_provider_urls_are_skipped():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    provider = KeyedNewsDiscovery(
        [{'Ticker': 'GRC', 'Company': 'GORMAN RUPP CO'}], cutoff, Client({}), env={})
    items = provider._items('tavily', {'results': [
        {'title': 'Gorman-Rupp malformed link', 'url': {'unexpected': 'object'}},
        {'title': 'Gorman-Rupp invalid IPv6 URL', 'url': 'https://[::1'},
    ]}, 'results')
    assert items == []
