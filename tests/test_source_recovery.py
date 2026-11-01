"""Exercise usable fallback evidence through the real merge and durable cache."""
from datetime import datetime, timezone
import json

from collectors.keyless_fields import merge_verified_news_fields
from collectors.news_ledger import RollingNewsSources
from collectors.news_provider_discovery import KeyedNewsDiscovery


CUTOFF = datetime(2026, 10, 30, 23, 59, 59, tzinfo=timezone.utc)
ROW = {'Ticker': 'GRC', 'Company': 'Gorman Rupp'}


def candidate():
    return {'content': {'title': 'Gorman Rupp reports results',
        'canonicalUrl': {'url': 'https://publisher.example/results'},
        'pubDate': '2026-10-29T12:00:00+00:00', 'summary': 'Quarterly results.'},
        'symbols': ['GRC'], 'publication_verified': False,
        'discovery_provider': 'parallel',
        'provenance': 'api_supplied_publisher_not_checked'}


def test_fallback_article_reaches_output_and_survives_cache_reload(tmp_path):
    def no_network(*a, **kw):
        raise AssertionError('Dated API evidence needs no publisher request')
    source = RollingNewsSources(cache_dir=tmp_path, cutoff=CUTOFF,
                               getter=no_network, feeds=())
    assert source.items_for('GRC', 'Gorman Rupp').items == ()
    source.add_candidates([candidate()], 'GRC', 'Gorman Rupp')
    observed = source.items_for('GRC', 'Gorman Rupp')
    merged = merge_verified_news_fields(ROW, observed, CUTOFF, {})
    assert merged['News Title'] == candidate()['content']['title']
    assert merged['News Summary'] == 'Quarterly results.'
    assert merged['News Provenance'] == 'api_supplied_publisher_not_checked'
    reloaded = RollingNewsSources(cache_dir=tmp_path, cutoff=CUTOFF,
                                 getter=no_network, feeds=())
    assert len(reloaded.items_for('GRC', 'Gorman Rupp').items) == 1


def test_undated_search_result_requires_real_publisher_date(tmp_path):
    discovery = KeyedNewsDiscovery([ROW], CUTOFF, object(), env={})
    items = discovery._items('tavily', {'results': [{
        'title': 'Gorman Rupp reports results',
        'url': 'https://publisher.example/results',
        'content': 'No publication timestamp supplied.'}]}, 'results', [ROW])
    assert len(items) == 1
    assert items[0]['provenance'] == 'search_candidate_publisher_required'
    assert discovery.report['providers']['tavily']['eligible_records'] == 0
    source = RollingNewsSources(cache_dir=tmp_path, cutoff=CUTOFF, feeds=(),
                               getter=lambda *a, **kw: Response())
    source.items_for('GRC', 'Gorman Rupp')
    source.add_candidates(items, 'GRC', 'Gorman Rupp')
    result = source.items_for('GRC', 'Gorman Rupp')
    assert len(result.items) == 1
    assert result.items[0]['publication_verified'] is True
    assert result.items[0]['content']['pubDate'].startswith('2026-10-29')


class Response:
    url = 'https://publisher.example/results'
    content = ('<html><h1>Gorman Rupp reports results</h1><script type="application/ld+json">' +
        json.dumps({'@type': 'NewsArticle', 'headline': 'Gorman Rupp reports results',
                    'datePublished': '2026-10-29T12:00:00Z'}) + '</script></html>').encode()
    def raise_for_status(self):
        pass


def test_undated_link_without_publisher_date_never_becomes_dated_news(tmp_path):
    item = candidate()
    item['content']['pubDate'] = None
    item['provenance'] = 'search_candidate_publisher_required'
    response = Response()
    response.content = b'<html><h1>Gorman Rupp reports results</h1></html>'
    source = RollingNewsSources(cache_dir=tmp_path, cutoff=CUTOFF, feeds=(),
                               getter=lambda *a, **kw: response)
    source.items_for('GRC', 'Gorman Rupp')
    source.add_candidates([item], 'GRC', 'Gorman Rupp')
    assert source.items_for('GRC', 'Gorman Rupp').items == ()


def test_adapter_request_report_survives_to_run_output(tmp_path, monkeypatch):
    from collectors.field_enrichment import TestedEnrichment
    class HTTP:
        def request(self, *a, **kw):
            class Reply:
                status_code = 200
                def raise_for_status(self): pass
                def json(self): return {'data': []}
            return Reply()
    output = tmp_path / 'output'
    monkeypatch.setenv('SCREENER_SOURCE_OUTPUT_DIR', str(output))
    client = TestedEnrichment('2026-10-30', CUTOFF, tmp_path / 'cache',
                             tmp_path / 'evidence', session=HTTP())
    client.load_tradingview(['GRC'])
    report = json.loads((output / 'tested_sources_report.json').read_text())
    assert report['providers']['TradingView scanner']['requests'] == 1
    assert report['requests'][0]['status'] == 'OK'
    assert report['requests'][0]['http_status'] == 200


def test_undated_repeat_does_not_erase_usable_cached_api_story(tmp_path):
    source = RollingNewsSources(cache_dir=tmp_path, cutoff=CUTOFF, feeds=())
    source.items_for('GRC', 'Gorman Rupp')
    source.add_candidates([candidate()], 'GRC', 'Gorman Rupp')
    undated = candidate()
    undated['provenance'] = 'search_candidate_publisher_required'
    undated['content']['pubDate'] = None
    source.add_candidates([undated], 'GRC', 'Gorman Rupp')
    assert len(source.items_for('GRC', 'Gorman Rupp').items) == 1
