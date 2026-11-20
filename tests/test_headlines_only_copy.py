"""Offline safeguards for the copy: publisher/model calls must stay absent."""
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from collectors.news_ledger import RollingNewsSources
from screener.headlines_only import headlines_frame
from screener.news_history import bucket_fields


class HeadlinesOnlyCopy(unittest.TestCase):
    def test_feed_keeps_title_url_date_without_article_requests(self):
        feed = b'''<rss><channel><item><title>Acme Corporation (ACME) announces earnings</title>
        <link>https://publisher.example/acme-earnings</link>
        <pubDate>Thu, 19 Nov 2026 12:00:00 GMT</pubDate></item></channel></rss>'''
        calls = []
        class Response:
            url = 'https://feed.example/rss'
            content = feed
            def raise_for_status(self):
                pass
        def getter(url, **kwargs):
            calls.append(url)
            self.assertEqual(url, 'https://feed.example/rss')
            return Response()
        cutoff = datetime(2026, 11, 19, 18, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {'SCREENER_NEWS_LEDGER_PATH': ''}):
            source = RollingNewsSources(cache_dir=directory, cutoff=cutoff,
                getter=getter, feeds=(('Sample feed', 'https://feed.example/rss'),))
            result = source.items_for('ACME', 'Acme Corporation', 'https://issuer.example')
        self.assertEqual(calls, ['https://feed.example/rss'])
        self.assertEqual(len(result.items), 1)
        story = result.items[0]
        self.assertFalse(story['publication_verified'])
        fields = bucket_fields(result.items, cutoff, require_verified=False)
        self.assertEqual(fields['News URL'], 'https://publisher.example/acme-earnings')
        self.assertEqual(fields['News Status'], 'DATED_SOURCE_HEADLINE')
        self.assertEqual(fields['News Date'], '11/19/26')

    def test_undated_search_candidates_do_not_become_confirmed_headlines(self):
        cutoff = datetime(2026, 11, 19, 18, tzinfo=timezone.utc)
        row = {'content': {'title': 'Acme Corporation (ACME) announces earnings',
               'canonicalUrl': {'url': 'https://publisher.example/candidate'},
               'pubDate': '2026-11-19T12:00:00+00:00'},
               'symbols': ['ACME'], 'provenance': 'search_candidate_publisher_required'}
        def forbidden(*args, **kwargs):
            self.fail('Publisher request attempted')
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {'SCREENER_NEWS_LEDGER_PATH': ''}):
            source = RollingNewsSources(cache_dir=directory, cutoff=cutoff,
                getter=forbidden, feeds=(), discovery=lambda: {'items': [row]})
            result = source.items_for('ACME', 'Acme Corporation')
        self.assertEqual(result.items, ())
        self.assertGreater(result.pending, 0)

    def test_cached_digest_and_nested_summaries_cannot_leak_into_delivery(self):
        frame = pd.DataFrame([{'Ticker': 'ACME', 'Price': 7.125, 'Market Cap': 123456789,
            'Revenue Surprise %': 3.25, 'News Title': 'Acme earnings',
            'News URL': 'https://publisher.example/story', 'News Date': '11/19/26',
            'Daily Digest': 'old cached digest', 'Digest 4w': 'old weekly digest',
            'News Summary': 'source summary', 'News 2w Summary 3': 'source summary',
            'News Evidence JSON': json.dumps([{'title': 'Acme earnings', 'url': 'https://publisher.example/story',
                'summary': 'source summary', 'content': {'title': 'Acme earnings', 'description': 'body'}}])}])
        clean = headlines_frame(frame)
        for column in ['Ticker', 'Price', 'Market Cap', 'Revenue Surprise %', 'News Title', 'News URL', 'News Date']:
            pd.testing.assert_series_equal(frame[column], clean[column])
        self.assertFalse(any('digest' in name.lower() or 'summary' in name.lower() for name in clean))
        self.assertNotIn('summary', clean['News Evidence JSON'][0])
        self.assertNotIn('description', clean['News Evidence JSON'][0])


if __name__ == '__main__':
    unittest.main()
