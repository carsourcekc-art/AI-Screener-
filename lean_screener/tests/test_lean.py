import copy
import csv
import gzip
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from lean_screener.fields import (COLUMNS, filter_reasons, group_for, merge_missing,
                                  selected_rows)
from lean_screener.finviz import (bucket_news, dilution_page, dilution_values,
                                  quote_page, screen_page)
from lean_screener.run import ROOT, discover, fresh_dilution, main
from lean_screener.sources import Client, SourceUnavailable, TV_FIELDS, tradingview, tradingview_universe, yahoo_quotes

FIX = Path(__file__).parent / 'fixtures'
NOW = datetime(2026, 11, 19, 15, tzinfo=timezone.utc)


def config():
    return json.loads((ROOT / 'config.json').read_text())


class Parsers(unittest.TestCase):
    def test_tradingview_universe_paginates_without_inventing_completion(self):
        class Fake:
            def __init__(self): self.calls = 0
            def remaining(self): return 100
            def request(self, source, url, payload):
                self.calls += 1
                self.assertion = (source, payload['range'])
                names = ['name', 'exchange', 'country', 'type'] + list(TV_FIELDS)
                symbol = ('NASDAQ:AAA', 'NYSE:BBB')[self.calls - 1]
                values = {'name': symbol.split(':')[1], 'exchange': symbol.split(':')[0], 'country': 'US', 'type': 'stock', 'close': 5}
                return json.dumps({'totalCount': 2, 'data': [{'s': symbol, 'd': [values.get(n) for n in names]}]})
        client = Fake()
        rows, count = tradingview_universe(client)
        self.assertEqual((count, [r['Ticker'] for r in rows]), (2, ['AAA', 'BBB']))
        self.assertEqual(client.assertion, ('TradingViewUniverse', [1, 200]))

    def test_real_screen_units_and_accessible_columns(self):
        rows, total, first, size = screen_page((FIX / 'allcolumns.html').read_text())
        self.assertEqual((total, first, size), (2, 0, 20))
        aapl, actu = rows
        self.assertEqual(aapl['Ticker'], 'AAPL')
        self.assertAlmostEqual(aapl['Market Cap'], 5121867.6)
        self.assertAlmostEqual(aapl['Average Volume'], 42855.1692923)
        self.assertAlmostEqual(aapl['Shares Float'], 14514.8)
        self.assertEqual(actu['Dilution Risk Score'], 87)
        self.assertIn('Revenue Surprise', aapl)
        self.assertNotIn('Daily Digest', aapl)
        self.assertNotIn('Trades', aapl)

    def test_quote_units_news_and_ticker_identity(self):
        html = (FIX / 'quote.html').read_text()
        values, stories = quote_page(html, NOW, 'ACTU')
        self.assertAlmostEqual(values['Shares Float'], 10.23)
        self.assertAlmostEqual(values['Average Volume'], 425.82)
        self.assertAlmostEqual(values['52-Week High'], -96.89)
        self.assertEqual(stories[0]['published_at'], '2026-11-18T08:00:00-05:00')
        self.assertTrue(stories[0]['url'].startswith('https://finviz.com/news/'))
        with self.assertRaisesRegex(ValueError, 'ticker mismatch'):
            quote_page(html, NOW, 'OTHER')

    def test_dilution_cards_keep_capacity_separate_from_proceeds(self):
        data = dilution_page((FIX / 'dilution.html').read_text(), 'ACTU')
        fields = dilution_values(data)
        self.assertEqual(fields['Shelf Count'], 1)
        self.assertEqual(fields['Shelf Capacity'], 250000000)
        self.assertAlmostEqual(fields['ATM Remaining Capacity'], 4055365.241)
        self.assertEqual(fields['Offering Shares Offered'], 30985900)
        self.assertNotIn('Actual Shares Issued', fields)
        self.assertEqual(fields['Cash Period End'], '2026-09-30')
        self.assertTrue(fields['Share History JSON'].startswith('{'))
        self.assertIn('2026-09-30', fields['Share History Basis'])
        self.assertNotIn('2026-12-31', fields['Share History Basis'])
        self.assertIn('Shares Outstanding Change 3 Months', fields)
        with self.assertRaisesRegex(ValueError, 'mismatch'):
            dilution_page((FIX / 'dilution.html').read_text(), 'OTHER')

    def test_unknown_dilution_values_do_not_become_zero(self):
        fields = dilution_values({'ticker': 'X', 'company': {}, 'cards': {'shelf': [{'total_shelf_capacity': None}]}})
        self.assertNotIn('Shelf Capacity', fields)
        self.assertNotIn('ATM Count', fields)

    def test_blocked_pages_fail_explicitly(self):
        with self.assertRaises(ValueError):
            screen_page('<html>Access denied</html>')

    def test_week_boundaries_deduplication_and_no_future(self):
        stories = []
        for age in (0, 1, 2, 7, 8, 9, 14, 15, 16, 21, 22, 23, 28, 29, -1):
            stories.append({'title': f'Story {age}', 'url': f'https://example.com/{age}',
                            'published_at': (NOW - timedelta(days=age)).isoformat()})
        stories.append(dict(stories[0], url='https://example.com/duplicate'))
        buckets = bucket_news(stories, NOW)
        self.assertEqual(len(buckets), 24)
        self.assertEqual(buckets['News 2w 1 Title'], 'Story 8')
        self.assertEqual(buckets['News 4w 1 Title'], 'Story 22')
        self.assertEqual(len(bucket_news(stories, NOW, 1)), 6)
        self.assertNotIn('Story -1', buckets.values())
        self.assertNotIn('Story 29', buckets.values())

    def test_missing_news_date_is_not_assigned_current_date(self):
        stories = [{'title': 'X', 'url': 'https://example.com', 'published_at': ''}]
        self.assertEqual(bucket_news(stories, NOW), {})

    def test_news_7_8_14_15_21_22_28(self):
        for age, week in [(7, 1), (8, 2), (14, 2), (15, 3), (21, 3), (22, 4), (28, 4)]:
            story = {'title': 'X', 'url': 'https://example.com',
                     'published_at': (NOW - timedelta(days=age)).isoformat()}
            self.assertIn(f'News {week}w 1 Title', bucket_news([story], NOW))


class SelectionAndRecovery(unittest.TestCase):
    def row(self, ticker='AAA'):
        return {'Ticker': ticker, 'Country': 'USA', 'Exchange': 'NASD', 'Price': 10,
                'Market Cap': 150, 'Average Volume': 101, 'Shares Float': 10,
                'Relative Volume': .7, 'Performance (Week)': -2, 'Performance (Month)': 1}

    def test_filters_use_export_units(self):
        row = self.row()
        self.assertEqual(filter_reasons(row, config()['selection']), [])
        row['Average Volume'] = 100
        self.assertIn('min_average_volume', filter_reasons(row, config()['selection']))

    def test_missing_float_allowed_but_missing_required_price_excluded(self):
        row = self.row()
        row.pop('Shares Float')
        self.assertEqual(filter_reasons(row, config()['selection']), [])
        row.pop('Price')
        self.assertIn('min_price', filter_reasons(row, config()['selection']))

    def test_no_filling_to_500_and_sort_matches_legacy(self):
        a, b = self.row('AAA'), self.row('BBB')
        b['Performance (Week)'] = -4
        chosen = selected_rows([a, b], config()['selection'], 500)
        self.assertEqual([r['Ticker'] for r in chosen], ['BBB', 'AAA'])

    def test_source_priority_never_overwrites_present_values_or_zero(self):
        row = {'Price': 0, 'Sales': 0}
        merge_missing(row, {'Price': 10, 'Sales': 100, 'EPS Surprise': 1}, 'Yahoo', NOW.isoformat())
        self.assertEqual(row['Price'], 0)
        self.assertEqual(row['Sales'], 0)
        self.assertEqual(row['_sources']['EPS Surprise']['source'], 'Yahoo')

    def test_group_boundaries(self):
        groups = config()['market_cap_groups']
        for cap, group in [(299, 'micro'), (300, 'small'), (2000, 'mid'), (10000, 'mid'), (10001, 'other')]:
            self.assertEqual(group_for({'Market Cap': cap}, groups), group)

    def test_cache_keeps_original_observation_time(self):
        entry = {'dilution_fetched_at': NOW.isoformat(), 'dilution': {}}
        self.assertTrue(fresh_dilution(entry, NOW + timedelta(hours=23), 24))
        self.assertFalse(fresh_dilution(entry, NOW + timedelta(hours=25), 24))
        self.assertFalse(fresh_dilution(entry, NOW - timedelta(hours=1), 24))

    def test_repeated_pagination_is_partial(self):
        class Fake:
            def remaining(self): return 100
            def request(self, *args): return 'fake'
        with patch('lean_screener.run.screen_page', return_value=([self.row()], 3, 0, 1)):
            rows, receipt = discover(Fake(), config())
        self.assertEqual(len(rows), 1)
        self.assertFalse(receipt['complete'])
        self.assertTrue(receipt['errors'])

    def test_yahoo_and_tv_normalization(self):
        class Fake:
            def request(self, source, *args):
                if source == 'Yahoo':
                    return json.dumps({'quoteResponse': {'result': [{'symbol': 'AAA', 'marketCap': 150e6, 'averageDailyVolume3Month': 101000}]}})
                payload = args[1]
                cols = payload['columns']
                vals = {'name': 'AAA', 'is_primary': True, 'recommendation_mark': 2, 'float_shares_outstanding_current': 10e6}
                return json.dumps({'data': [{'s': 'NASDAQ:AAA', 'd': [vals.get(k) for k in cols]}]})
        self.assertEqual(yahoo_quotes(Fake(), ['AAA'])['AAA']['Market Cap'], 150)
        self.assertEqual(yahoo_quotes(Fake(), ['AAA'])['AAA']['Average Volume'], 101)
        self.assertEqual(tradingview(Fake(), [self.row()])['AAA']['Shares Float'], 10)
        self.assertEqual(tradingview(Fake(), [self.row()])['AAA']['Analyst Recom'], 3)

    def test_allowlist_and_request_budget(self):
        c = Client(config())
        with self.assertRaises(ValueError):
            c.request('Other', 'https://example.com/data')
        c.stats['requests'] = config()['max_requests']
        with self.assertRaises(SourceUnavailable):
            c.request('Finviz', 'https://finviz.com/stock?t=AAA')

    def test_entire_run_exports_despite_all_optional_sources_failing(self):
        source_rows = [self.row('AAA'), self.row('BBB')]
        class FakeClient:
            def __init__(self, _config):
                self.stats, self.errors, self.blocked = {}, [], set()
            def remaining(self): return 2000
            def request(self, *args, **kwargs): raise SourceUnavailable('simulated blocked provider')
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'outputs'
            with patch('lean_screener.run.Client', FakeClient), patch('lean_screener.run.discover',
                       return_value=(source_rows, {'complete': True, 'sample': False, 'reported_total': 2, 'collected': 2, 'errors': []})):
                code = main(['--run-id', 'offline_failure_test', '--output-root', str(out), '--cache', str(Path(tmp) / 'cache.json.gz')])
            self.assertEqual(code, 0)
            target = out / 'offline_failure_test'
            files = list(target.glob('*.csv'))
            self.assertEqual(len(files), 8)
            for p in files:
                with p.open(encoding='utf-8-sig') as f:
                    self.assertEqual(next(csv.reader(f)), COLUMNS)
            with (target / 'universe.csv').open(encoding='utf-8-sig') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]['Trades'], 'NA')
            manifest = json.loads((target / 'manifest.json').read_text())
            self.assertEqual(manifest['status'], 'COMPLETE_WITH_GAPS')
            self.assertEqual(manifest['universe_rows'], 2)
            self.assertEqual(manifest['selected_rows'], 2)
            with gzip.open(target / 'universe.csv.gz', 'rt', encoding='utf-8-sig') as f:
                self.assertEqual(len(list(csv.DictReader(f))), 2)

    def test_missing_universe_is_failed_and_manifest_is_saved(self):
        class FakeClient:
            def __init__(self, _config): self.stats, self.errors, self.blocked = {}, [], set()
            def remaining(self): return 2000
        with tempfile.TemporaryDirectory() as tmp:
            with patch('lean_screener.run.Client', FakeClient), patch('lean_screener.run.discover',
                       return_value=([], {'complete': False, 'sample': False, 'reported_total': None, 'collected': 0, 'errors': ['blocked']})):
                code = main(['--run-id', 'offline_empty_test', '--output-root', tmp,
                             '--cache', str(Path(tmp) / 'cache.json.gz')])
            self.assertEqual(code, 2)
            manifest = json.loads((Path(tmp) / 'offline_empty_test' / 'manifest.json').read_text())
            self.assertEqual(manifest['status'], 'FAILED_NO_UNIVERSE')

    def test_schema_contains_no_digest_and_retains_explicit_missing_issuance(self):
        self.assertNotIn('Daily Digest', COLUMNS)
        self.assertNotIn('Summary', COLUMNS)
        self.assertIn('Actual Shares Issued', COLUMNS)
        self.assertEqual(len(COLUMNS), len(set(COLUMNS)))


if __name__ == '__main__':
    unittest.main()
