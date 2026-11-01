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
    assert len(result['items']) == 1  # Related ticker tags alone cannot prove company relevance.
    assert result['items'][0]['symbols'] == ['GRC']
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
        self.value = 0.0
        self.wall = datetime(2026, 10, 14, tzinfo=timezone.utc)
        self.waits = []

    def monotonic(self):
        return self.value

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.value += seconds
        self.wall += timedelta(seconds=seconds)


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


def test_marketaux_minute_spacing_is_shared_between_discovery_instances(tmp_path):
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    clock = FakeClock()
    path = tmp_path / 'usage.json'
    first = KeyedNewsDiscovery([], cutoff, Client({'data': []}), env={},
        budget_path=path, monotonic=clock.monotonic, sleep=clock.sleep)
    first.budget.clock = lambda: clock.wall
    second = KeyedNewsDiscovery([], cutoff, Client({'data': []}), env={},
        budget_path=path, monotonic=clock.monotonic, sleep=clock.sleep)
    second.budget.clock = lambda: clock.wall

    first._request('marketaux', 'https://api.marketaux.com/v1/news/all', params={})
    second._request('marketaux', 'https://api.marketaux.com/v1/news/all', params={})

    assert len(first.client.calls) == len(second.client.calls) == 1
    assert clock.waits == pytest.approx([2.1])


def test_newsdata_deadline_skip_does_not_reserve_daily_quota(tmp_path):
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    clock = FakeClock()
    path = tmp_path / 'usage.json'
    first = KeyedNewsDiscovery([], cutoff, Client({'status': 'success', 'results': []}),
        env={}, budget_path=path, monotonic=clock.monotonic, sleep=clock.sleep)
    first.budget.clock = lambda: clock.wall
    first._request('newsdata', 'https://newsdata.io/api/1/market', params={})
    assert first.budget.allowance('newsdata', day_limit=200) == 199

    class ShortDeadlineClient(Client):
        deadline = 40.0

    second = KeyedNewsDiscovery([], cutoff,
        ShortDeadlineClient({'status': 'success', 'results': []}), env={},
        budget_path=path, monotonic=clock.monotonic, sleep=clock.sleep)
    second.budget.clock = lambda: clock.wall
    assert second._request('newsdata', 'https://newsdata.io/api/1/market', params={}) is None
    assert second.report['providers']['newsdata']['status'] == 'time_budget'
    assert second.budget.allowance('newsdata', day_limit=200) == 199
    assert second.client.calls == []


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


def test_monthly_undated_fallback_is_archived_for_publisher_check(tmp_path):
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    client = PostClient({'results': [{'title': 'Gorman Rupp announces results',
                                    'url': 'https://publisher.example/results'}]})
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff, client,
        env={'PARALLEL_API_KEY': 'PRIVATE'}, budget_path=tmp_path / 'usage.json')
    items = provider.search('parallel', provider.rows[0])
    assert len(items) == 1
    assert items[0]['provenance'] == 'search_candidate_publisher_required'
    assert items[0]['content']['pubDate'] is None
    assert provider.partial['api_records'][0]['date_status'] == 'missing'
    assert provider.partial['api_records'][0]['eligibility_status'] == 'pending'
    assert client.calls[0][1]['json']['mode'] == 'fast'
    assert len(client.calls[0][1]['json']['search_queries']) == 1
    assert 'PRIVATE' not in (tmp_path / 'usage.json').read_text()


def test_api_supplied_news_fills_bucket_without_publisher_fetch_and_keeps_summary(tmp_path):
    from collectors.keyless_fields import merge_verified_news_fields
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    payload = {'news': [{'headline': 'Quarterly update from Gorman Rupp (GRC)',
                        'url': 'https://publisher.example/story?token=do-not-save',
                        'datetime': int(datetime(2026, 10, 12, 12, tzinfo=timezone.utc).timestamp()),
                        'summary': 'Provider source summary.' , 'symbol': 'GRC'}]}
    client = Client(payload)
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff, client,
        env={'FINNHUB_API_KEY': 'SECRET'})
    result = provider.load()
    assert len(result['items']) == 1
    assert result['items'][0]['provenance'] == 'api_supplied_publisher_not_checked'
    assert result['items'][0]['content']['summary'] == 'Provider source summary.'
    assert 'SECRET' not in json.dumps(result['api_records'])
    assert 'do-not-save' not in json.dumps(result['api_records'])
    source = RollingNewsSources(cache_dir=tmp_path, cutoff=cutoff, getter=lambda *a, **k: (_ for _ in ()).throw(AssertionError('publisher fetched')),
        feeds=(), discovery=lambda: result)
    observed = source.items_for('GRC', 'Gorman Rupp')
    fields = merge_verified_news_fields({}, observed, cutoff, {})
    assert fields['News Title'] == 'Quarterly update from Gorman Rupp (GRC)'
    assert fields['News Summary'] == 'Provider source summary.'
    assert fields['News Provenance'] == 'api_supplied_publisher_not_checked'
    assert fields['News Status'] in {'EXISTING_SOURCE_PARTIAL', 'EXISTING_SOURCE'}
    assert len(result['api_records']) == 1


def test_dated_company_quote_pages_are_not_accepted_as_news():
    cutoff = datetime(2026, 10, 30, 20, tzinfo=timezone.utc)
    rows = [
        {'Ticker': 'CMP', 'Company': 'Compass Minerals Intl Inc'},
        {'Ticker': 'QMCO', 'Company': 'Quantum Corporation'},
        {'Ticker': 'SB', 'Company': 'Safe Bulkers, Inc'},
        {'Ticker': 'BOW', 'Company': 'Bowhead Specialty Holdings Inc.'},
    ]
    items = [
        {'title': 'FinancialContent - Compass Minerals Intl Inc Common Stock (NYSE:CMP) Stock Quote',
         'url': 'https://example.test/cmp', 'published_at': '2026-10-30T12:00:00Z'},
        {'title': 'Quantum Corporation - Common Stock (Nasdaq:QMCO) Stock Quote',
         'url': 'https://example.test/qmco', 'published_at': '2026-10-30T12:00:00Z'},
        {'title': 'Safe Bulkers Inc. (SB) Stock Price, News, Earnings & Company Profile',
         'url': 'https://example.test/sb', 'published_at': '2026-10-30T12:00:00Z'},
        {'title': 'Bowhead Specialty Holdings Inc. Common Stock (NYSE:BOW) Stock Quote',
         'url': 'https://example.test/bow', 'published_at': '2026-10-30T12:00:00Z'},
    ]
    provider = KeyedNewsDiscovery(rows, cutoff, Client({}), env={})
    assert provider._items('parallel', {'results': items}, 'results') == []
    assert len(provider.partial['api_records']) == len(items)
    assert all(record['eligibility_status'] == 'rejected'
               and record['rejection_reason'] == 'generic_instrument_or_profile_page_title'
               for record in provider.partial['api_records'])


def test_raw_api_receipt_keeps_duplicate_undated_and_unmatched_rows():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    rows = [
        {'headline': 'Gorman Rupp results', 'url': 'https://publisher.example/a',
         'datetime': int(datetime(2026, 10, 12, 12, tzinfo=timezone.utc).timestamp()),
         'description': 'First supplied summary', 'symbol': 'GRC'},
        {'headline': 'Gorman Rupp results', 'url': 'https://publisher.example/a',
         'datetime': int(datetime(2026, 10, 12, 12, tzinfo=timezone.utc).timestamp()),
         'description': 'Duplicate receipt', 'symbol': 'GRC'},
        {'headline': 'Unrelated item', 'url': 'https://publisher.example/b',
         'description': 'Undated and unmatched', 'symbol': 'XYZ'},
    ]
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff,
        Client(rows), env={'FINNHUB_API_KEY': 'SECRET'})
    result = provider.load()
    assert len(result['api_records']) == 3
    assert result['api_records'][0]['metadata']['description'] == 'First supplied summary'
    assert result['api_records'][1]['metadata']['description'] == 'Duplicate receipt'
    assert result['api_records'][1]['duplicate_status'] == 'duplicate'
    assert result['api_records'][2]['date_status'] == 'missing'
    assert result['api_records'][2]['association_status'] == 'ambiguous_or_unmatched'
    assert len(result['items']) == 2  # Utility story dedup occurs in the ledger, raw receipts stay intact.
    assert 'SECRET' not in json.dumps(result['api_records'])


def test_transient_request_uses_bounded_initial_plus_two_retries(tmp_path):
    from datetime import timedelta
    class Clock:
        now = datetime(2026, 10, 14, tzinfo=timezone.utc)
        monotonic_now = 0.0
        def sleep(self, seconds):
            self.now += timedelta(seconds=seconds)
            self.monotonic_now += seconds
        def monotonic(self): return self.monotonic_now
    class Flaky(Client):
        def get(self, url, **kwargs):
            self.calls.append((url, kwargs))
            response = requests.Response()
            response.status_code = 500 if len(self.calls) < 3 else 200
            response._content = json.dumps({'news': []}).encode()
            return response
    clock = Clock()
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], clock.now,
        Flaky({}), env={'FINNHUB_API_KEY': 'SECRET'}, budget_path=tmp_path / 'usage.json',
        monotonic=clock.monotonic, sleep=clock.sleep)
    provider.budget.clock = lambda: clock.now
    result = provider.load()
    assert len(provider.client.calls) == 3, (provider._last_outcome, provider.report, result)
    assert result['pending'] > 0
    assert result['counts']['raw_records'] == 0


def test_http_failure_stops_retries_and_counts_the_attempt(tmp_path):
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    client = PostClient({}, status=429)
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff, client,
        env={'TAVILY_API_KEY': 'PRIVATE'}, budget_path=tmp_path / 'usage.json')
    assert provider.search('tavily', provider.rows[0]) == []
    assert provider.search('tavily', provider.rows[0]) == []
    assert len(client.calls) == 1
    assert provider.budget.allowance('tavily', month_limit=1000) == 999


def test_rate_limit_http_date_retry_after_is_parsed(tmp_path):
    from email.utils import format_datetime
    class Date429(PostClient):
        def get(self, url, **kwargs):
            self.calls.append((url, kwargs))
            response = requests.Response()
            response.status_code = 429
            response.headers['Retry-After'] = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=25), usegmt=True)
            response._content = b'{"error":"rate limited"}'
            return response
    client = Date429({})
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}],
        datetime.now(timezone.utc), client, env={'TAVILY_API_KEY': 'PRIVATE'},
        budget_path=tmp_path / 'usage.json')
    assert provider.search('tavily', provider.rows[0]) == []
    state = provider.budget.provider_state('tavily')
    remaining = (datetime.fromisoformat(state['cooldown_until']) - datetime.now(timezone.utc)).total_seconds()
    assert 0 < remaining < 35


def test_rate_limit_reset_timestamp_is_persisted(tmp_path):
    class Reset429(PostClient):
        def get(self, url, **kwargs):
            self.calls.append((url, kwargs))
            response = requests.Response()
            response.status_code = 429
            response.headers['X-RateLimit-Reset'] = str(datetime.now(timezone.utc).timestamp() + 25)
            response._content = b'{"error":"rate limited"}'
            return response
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}],
        datetime.now(timezone.utc), Reset429({}), env={'TAVILY_API_KEY': 'PRIVATE'},
        budget_path=tmp_path / 'usage.json')
    assert provider.search('tavily', provider.rows[0]) == []
    state = provider.budget.provider_state('tavily')
    remaining = (datetime.fromisoformat(state['cooldown_until']) - datetime.now(timezone.utc)).total_seconds()
    assert 0 < remaining < 35


def test_daily_quota_does_not_use_short_rate_window_reset(tmp_path):
    class Daily429(PostClient):
        def get(self, url, **kwargs):
            self.calls.append((url, kwargs))
            response = requests.Response()
            response.status_code = 429
            response.headers['Retry-After'] = '17'
            response.headers['X-RateLimit-Reset'] = str(datetime.now(timezone.utc).timestamp() + 25)
            response._content = b'{"error":"daily quota exhausted"}'
            return response
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}],
        datetime.now(timezone.utc), Daily429({}), env={'TAVILY_API_KEY': 'PRIVATE'},
        budget_path=tmp_path / 'usage.json')
    assert provider.search('tavily', provider.rows[0]) == []
    state = provider.budget.provider_state('tavily')
    now = datetime.now(timezone.utc)
    remaining = (datetime.fromisoformat(state['cooldown_until']) - now).total_seconds()
    until_midnight = (now.replace(hour=0, minute=0, second=0, microsecond=0)
                      + timedelta(days=1) - now).total_seconds()
    assert abs(remaining - until_midnight) < 5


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


def test_tavily_iso_date_is_used_without_inventing_timestamp():
    cutoff = datetime(2026, 10, 30, 20, tzinfo=timezone.utc)
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff,
        Client({}), env={})
    items = provider._items('tavily', {'results': [{
        'title': 'Gorman Rupp date-only story', 'url': 'https://publisher.example/story?id=8',
        'published_date': '2026-10-25',
    }]}, 'results', [{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}])
    assert len(items) == 1
    assert items[0]['content']['pubDate'] == '2026-10-25'


def test_same_day_date_only_and_nonstring_title_stay_archived_not_usable():
    cutoff = datetime(2026, 10, 30, 12, tzinfo=timezone.utc)
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff,
        Client({}), env={})
    items = provider._items('tavily', {'results': [
        {'title': 'Gorman Rupp today', 'url': 'https://publisher.example/today', 'published_date': '2026-10-30'},
        {'title': {'unsafe': 'Gorman Rupp'}, 'url': 'https://publisher.example/invalid-title',
         'published_date': '2026-10-25', 'symbol': 'GRC'},
    ]}, 'results', [{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}])
    assert items == []
    assert len(provider.partial['api_records']) == 2
    assert provider.partial['api_records'][0]['date_status'] == 'valid'
    assert provider.partial['api_records'][1]['metadata']['title'] == {'unsafe': 'Gorman Rupp'}


def test_explicit_multiticker_association_is_usable_but_generic_query_alone_is_not():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    rows = [{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}, {'Ticker': 'ABC', 'Company': 'Acme Brands'}]
    provider = KeyedNewsDiscovery(rows, cutoff, Client({}), env={})
    stamp = '2026-10-13T12:00:00Z'
    multi = provider._items('alpaca', {'news': [{
        'headline': 'Gorman Rupp (GRC) and Acme Brands (ABC) report results', 'url': 'https://publisher.example/multi?id=1',
        'created_at': stamp, 'symbols': ['GRC', 'ABC'],
    }]}, 'news')
    assert len(multi) == 1
    assert multi[0]['symbols'] == ['GRC', 'ABC']
    assert provider.partial['api_records'][0]['association_status'] == 'matched_explicit_multiple'

    one_row = [{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}]
    unrelated = provider._items('gnews', {'articles': [{
        'title': 'Generic market wrap', 'url': 'https://publisher.example/generic?id=2',
        'publishedAt': stamp, 'description': 'Nothing about the requested company.',
    }]}, 'articles', one_row)
    associated_snippet = provider._items('gnews', {'articles': [{
        'title': 'Generic market wrap', 'url': 'https://publisher.example/generic?id=3',
        'publishedAt': stamp, 'description': 'Gorman Rupp announced an operating update.',
    }]}, 'articles', one_row)
    assert unrelated == []
    assert associated_snippet == []  # A summary-only mention cannot establish headline relevance.
    assert provider.partial['api_records'][-2]['association_status'] == 'ambiguous_or_unmatched'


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
    assert len(clock.waits) == 1
    assert clock.waits[0] >= 1.05


def test_malformed_provider_urls_are_skipped():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    provider = KeyedNewsDiscovery(
        [{'Ticker': 'GRC', 'Company': 'GORMAN RUPP CO'}], cutoff, Client({}), env={})
    items = provider._items('tavily', {'results': [
        {'title': 'Gorman-Rupp malformed link', 'url': {'unexpected': 'object'}},
        {'title': 'Gorman-Rupp invalid IPv6 URL', 'url': 'https://[::1'},
    ]}, 'results')
    assert items == []


def test_article_identity_query_is_kept_while_credentials_and_tracking_are_removed():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff,
        Client({}), env={'GNEWS_API_KEY': 'API_SECRET'})
    items = provider._items('gnews', {'articles': [
        {'title': 'Gorman Rupp results article one', 'url': 'https://publisher.example/story?id=1&token=API_SECRET&utm_source=x',
         'publishedAt': '2026-10-13T12:00:00Z'},
        {'title': 'Gorman Rupp results article two', 'url': 'https://publisher.example/story?id=2&token=API_SECRET&utm_source=x',
         'publishedAt': '2026-10-13T12:00:00Z'},
    ]}, 'articles', [{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}])
    assert [item['content']['canonicalUrl']['url'] for item in items] == [
        'https://publisher.example/story?id=1', 'https://publisher.example/story?id=2']
    archived = [row['metadata']['url'] for row in provider.partial['api_records']]
    assert archived == [item['content']['canonicalUrl']['url'] for item in items]
    assert 'API_SECRET' not in json.dumps(provider.partial['api_records'])


def test_extreme_finnhub_unix_date_is_archived_as_malformed():
    cutoff = datetime(2026, 10, 14, tzinfo=timezone.utc)
    provider = KeyedNewsDiscovery([{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}], cutoff,
        Client({}), env={})
    provider._items('finnhub', {'news': [{'headline': 'Gorman Rupp result',
        'url': 'https://publisher.example/story?id=1', 'datetime': 10**100}]}, 'news',
        [{'Ticker': 'GRC', 'Company': 'Gorman Rupp'}])
    assert provider.partial['api_records'][0]['date_status'] == 'malformed'
    assert provider.partial['api_records'][0]['original_date'] == str(10**100)
