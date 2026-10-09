"""Source identity, timezone provenance, and global network budgets."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collectors.news_sources import SharedNewsFeeds, direct_issuer_title, parse_feed, publication_time

FEED = b'''<rss><channel><item><title>Example Holdings announces results</title>
<link>https://publisher.example/release</link><pubDate>Wed, 07 Oct 2026 15:30:00 -0400</pubDate>
</item></channel></rss>'''


class Response:
    def __init__(self, content, url):
        self.content, self.url = content, url

    def raise_for_status(self):
        pass


def test_rfc_date_preserves_publisher_time_and_url():
    result = parse_feed(FEED, 'https://publisher.example/rss')
    assert result == [{'content': {'title': 'Example Holdings announces results',
        'canonicalUrl': {'url': 'https://publisher.example/release'}, 'pubDate': '2026-10-07T19:30:00+00:00'}}]


@pytest.mark.parametrize('value', ['2026-10-07', '2026-10-07T19:30:00', 'Wed, 07 Oct 2026 15:30:00', 'bad', ''])
def test_undated_or_timezone_naive_sources_rejected(value):
    assert publication_time(value) is None


def test_atom_uses_publication_not_update_time():
    payload = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Example Holdings launches product</title>
    <link rel="alternate" href="https://publisher.example/release"/><published>2026-10-07T19:30:00Z</published>
    <updated>2026-10-08T19:30:00Z</updated></entry></feed>'''
    assert parse_feed(payload, 'https://publisher.example/feed')[0]['content']['pubDate'] == '2026-10-07T19:30:00+00:00'
    assert parse_feed(payload.replace(b'<published>2026-10-07T19:30:00Z</published>', b''), 'https://publisher.example/feed') == []


@pytest.mark.parametrize('payload', [b'<html>blocked</html>', b'not xml', b'<!DOCTYPE rss [<!ENTITY a "test">]><rss/>', b'x'*2_000_001])
def test_failed_feed_not_an_empty_success(payload):
    def getter(url, **kwargs):
        return Response(payload, url)
    result = SharedNewsFeeds(getter=getter, feeds=[('test RSS', 'https://publisher.example/rss')]).load()
    assert result.successes == ()
    assert result.failures == ('test RSS',)


@pytest.mark.parametrize('title,company,match', [
    ('Example Holdings announces results', 'Example Holdings, In', True),
    ('Example Other Holdings announces results', 'Example Holdings, Inc.', False),
    ('Peer Company announces results', 'Example Holdings, Inc.', False),
    ('AI changes markets', 'AI, Inc.', False),
    ('X launches product', 'X Corp', False),
    ('Example Holdingsworth announces results', 'Example Holdings', False),
    ('Peer Company announces results (ZZZZ)', 'Example Holdings', True),
    ('NASDAQ: ZZZZ announces results', 'Example Holdings', True),
    ('ZZZZ appears among stocks to watch', 'Example Holdings', False),
])
def test_direct_identity(title, company, match):
    assert direct_issuer_title(title, 'ZZZZ', company) is match


def test_shared_load_is_once_across_workers_including_failures():
    calls = []
    def getter(url, **kwargs):
        calls.append(url)
        if 'failed' in url:
            raise requests.Timeout('failure')
        return Response(FEED, url)
    feeds = [('good', 'https://publisher.example/rss'), ('bad', 'https://failed.example/rss')]
    source = SharedNewsFeeds(getter=getter, feeds=feeds)
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(lambda i: source.items_for('ZZZZ', 'Example Holdings'), range(80)))
    assert len(calls) == 2
    assert all(len(r.items) == 1 and r.successes == ('good',) and r.failures == ('bad',) for r in rows)
    assert source.items_for('ZZZZ', 'Peer Holdings').items == ()
    assert len(calls) == 2


def test_issuer_discovery_advertised_links_and_global_budget():
    calls = []
    html = b'<html><a href="https://ir.issuer.example/">Investors</a></html>'
    ir_html = b'<html><link rel="alternate" type="application/rss+xml" href="/rss/news.xml"></html>'
    payloads = {'https://issuer.example/': html, 'https://ir.issuer.example/': ir_html,
                'https://ir.issuer.example/rss/news.xml': FEED}
    def getter(url, **kwargs):
        calls.append(url)
        return Response(payloads[url], url)
    source = SharedNewsFeeds(getter=getter, feeds=[], issuer_request_budget=3)
    result = source.issuer_items_for('ZZZZ', 'Example Holdings', 'https://issuer.example/')
    assert result.successes == ('Issuer RSS discovery',)
    assert len(result.items) == 1
    assert len(calls) == 3
    assert source.issuer_items_for('ZZZZ', 'Example Holdings', 'https://issuer.example/') == result
    assert source.issuer_items_for('OTHER', 'Other Issuer', 'https://issuer.example/').items == ()
    assert source.issuer_items_for('NEXT', 'Next Issuer', 'https://next.example/').successes == ()
    assert len(calls) == 3


def test_no_domain_guesses_and_no_requests_when_optional_budget_disabled():
    calls = []
    source = SharedNewsFeeds(getter=lambda url, **kw: calls.append(url), feeds=[])
    assert source.issuer_items_for('ZZZZ', 'Example Holdings', 'https://issuer.example/').items == ()
    assert calls == []


def test_issuer_without_advertised_feed_is_failed_discovery_not_empty_news():
    calls = []
    def getter(url, **kwargs):
        calls.append(url)
        return Response(b'<html>No feed advertised</html>', url)
    source = SharedNewsFeeds(getter=getter, feeds=[], issuer_request_budget=5)
    assert source.issuer_items_for('ZZZZ', 'Example Holdings', 'https://issuer.example/').failures == ('Issuer RSS discovery',)
    assert calls == ['https://issuer.example/']


def test_aggregator_urls_are_not_publisher_provenance():
    assert parse_feed(FEED.replace(b'https://publisher.example/release', b'https://www.bing.com/news/apiclick?id=1'), 'https://publisher.example/rss') == []


def test_generic_ir_platform_fallback_is_bounded_and_still_validates_feed():
    calls = []
    def getter(url, **kwargs):
        calls.append(url)
        return Response(FEED if url.endswith("/rss/news-releases.xml") else b'<html><a href="https://investor.issuer.example/">Home</a></html>', url)
    source = SharedNewsFeeds(getter=getter, feeds=[], issuer_request_budget=2)
    result = source.issuer_items_for("ZZZZ", "Example Holdings", "https://investor.issuer.example/")
    assert len(result.items) == 1
    assert calls == ["https://investor.issuer.example/", "https://investor.issuer.example/rss/news-releases.xml"]


def test_main_company_to_ir_rss_landing_fits_four_requests():
    calls = []
    pages = {"https://issuer.example/": b'<a href="https://ir.issuer.example/">Investors</a>',
             "https://ir.issuer.example/": b'<a href="/rss-news-feeds">RSS</a>',
             "https://ir.issuer.example/rss-news-feeds": b'<a href="/rss/news-releases.xml">RSS feed</a>',
             "https://ir.issuer.example/rss/news-releases.xml": FEED}
    def getter(url, **kwargs):
        calls.append(url)
        return Response(pages[url], url)
    source = SharedNewsFeeds(getter=getter, feeds=[], issuer_request_budget=4)
    assert len(source.issuer_items_for("ZZZZ", "Example Holdings", "https://issuer.example/").items) == 1
    assert len(calls) == 4


def test_corporate_blog_rss_does_not_preempt_advertised_investor_site():
    calls = []
    pages = {'https://issuer.example/': b'''<link rel="alternate" type="application/rss+xml" href="/feed/"/>
    <a href="https://investor.issuer.example/">Investors</a>''',
             'https://investor.issuer.example/': b'<html>No RSS link</html>',
             'https://investor.issuer.example/rss/news-releases.xml': FEED}
    def getter(url, **kwargs):
        calls.append(url)
        return Response(pages[url], url)
    source = SharedNewsFeeds(getter=getter, feeds=[], issuer_request_budget=3)
    result = source.issuer_items_for('ZZZZ', 'Example Holdings', 'https://issuer.example/')
    assert len(result.items) == 1
    assert 'https://issuer.example/feed/' not in calls


def test_corporate_investor_landing_skips_self_link_and_reaches_actual_ir():
    calls = []
    pages = {'https://issuer.example/': b'<a href="/investor-relations/">Investors</a>',
             'https://issuer.example/investor-relations/': b'''<a href="/investor-relations/">Current page</a>
             <link rel="alternate" type="application/rss+xml" href="/feed/"/>
             <a href="https://investor.issuer.example/">Investor resources</a>''',
             'https://investor.issuer.example/': b'<html>No RSS link</html>',
             'https://investor.issuer.example/rss/news-releases.xml': FEED}
    def getter(url, **kwargs):
        calls.append(url)
        return Response(pages[url], url)
    source = SharedNewsFeeds(getter=getter, feeds=[], issuer_request_budget=4)
    result = source.issuer_items_for('ZZZZ', 'Example Holdings', 'https://issuer.example/')
    assert len(result.items) == 1
    assert calls == list(pages)
