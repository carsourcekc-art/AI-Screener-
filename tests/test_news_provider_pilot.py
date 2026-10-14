import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
import unittest
from unittest.mock import patch
import subprocess

spec = importlib.util.spec_from_file_location('pilot', Path(__file__).resolve().parents[1] / 'scripts/verify_news_providers.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

class PilotTests(unittest.TestCase):
    def setUp(self):
        self.end = datetime(2026, 10, 14, tzinfo=timezone.utc)
        self.start = self.end - timedelta(days=4)
        self.rows = [{'Ticker': 'GRC', 'Company': 'GORMAN RUPP CO'}, {'Ticker': 'JOE', 'Company': 'ST JOE Co'}]

    def test_identity_and_time_required_even_with_ticker_tag(self):
        x = dict(title='Unrelated news', url='https://publisher.example/news', publishedAt=self.end.isoformat(), symbols=['GRC'])
        self.assertFalse(p.screen('gnews', x, self.rows, self.start, self.end)['eligible_discovery'])
        x['title'] = 'Gorman-Rupp announces new results'
        self.assertTrue(p.screen('gnews', x, self.rows, self.start, self.end)['eligible_discovery'])
        x['publishedAt'] = (self.end + timedelta(seconds=1)).isoformat()
        self.assertFalse(p.screen('gnews', x, self.rows, self.start, self.end)['eligible_discovery'])
        x['publishedAt'] = (self.start - timedelta(seconds=1)).isoformat()
        self.assertFalse(p.screen('gnews', x, self.rows, self.start, self.end)['eligible_discovery'])

    def test_uncertain_timezone_and_explicit_newsdata_utc(self):
        x = dict(title='Gorman Rupp releases news', link='https://publisher.example/news', pubDate='2026-10-13 12:00:00')
        self.assertFalse(p.screen('newsdata', x, self.rows, self.start, self.end)['eligible_discovery'])
        x['pubDateTZ'] = 'UTC'
        self.assertTrue(p.screen('newsdata', x, self.rows, self.start, self.end)['eligible_discovery'])

    def test_secret_redaction_recursive_and_credential_urls_rejected(self):
        result = p.redact({'nested': [{'url': 'https://x?apikey=SECRET'}], 'message': 'SECRET'}, ['SECRET'])
        self.assertNotIn('SECRET', str(result))
        for url in ['https://x?api_token=anything', 'https://user:pass@example.com/news', 'https://news.google.com/rss/news', 'file:///tmp/a']:
            self.assertIsNone(p.public_url(url))

    def test_request_hard_deadline(self):
        with patch.object(p.subprocess, 'run', side_effect=subprocess.TimeoutExpired('worker', 8)) as run:
            result = p.call(p.ENDPOINTS['gnews'], {'apikey': 'SECRET'})
        self.assertEqual(result['error'], 'wall_timeout')
        self.assertEqual(run.call_args.kwargs['timeout'], 8)
        self.assertNotIn('SECRET', str(result))

    def test_company_query_after_observed_symbol_rejection(self):
        groups = list(p.plans('newsdata', self.rows, self.start, self.end, 'SECRET'))
        self.assertEqual(groups[0][1]['q'], '"gorman rupp" OR "st joe"')
        self.assertNotIn('symbol', groups[0][1])
        self.assertNotIn('country', groups[0][1])
        self.assertEqual(groups[0][1]['removeduplicate'], 1)

    def test_missing_or_malformed_dates_never_verified(self):
        self.assertIsNone(p.utc('yesterday'))
        self.assertIsNone(p.utc(None))
        self.assertIsNone(p.utc('2026-10-13'))
        self.assertFalse(p.identity('ST JOE Co', 'JOE ticker rose', ''))
        self.assertTrue(p.identity('ST JOE Co', 'St. Joe announces new lease', ''))

    def test_newsdata_queries_obey_observed_100_character_limit(self):
        rows = [{'Ticker': str(i), 'Company': 'Long company name number ' + str(i) + ' research technology'} for i in range(9)]
        groups = list(p.plans('newsdata', rows, self.start, self.end, 'SECRET'))
        self.assertEqual([r['Ticker'] for group, params in groups for r in group], [r['Ticker'] for r in rows])
        self.assertTrue(all(len(params['q']) <= 100 for group, params in groups))

if __name__ == '__main__':
    unittest.main()
