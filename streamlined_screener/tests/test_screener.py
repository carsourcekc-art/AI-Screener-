import copy
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
import urllib.error
from zoneinfo import ZoneInfo

from streamlined_screener import sources
from streamlined_screener.http import Client, SourceError
from streamlined_screener.intraday import calculate
from streamlined_screener.model import CONFIG, FIELDS, TV_COLUMNS, cap_group, convert, finviz_values, select, selected_eligible
from streamlined_screener.output import save
from streamlined_screener.run import run

NY = ZoneInfo('America/New_York')


def raw(ticker='ACEL', week=-2):
    return {'name': ticker, 'description': 'Sample Company', 'type': 'stock', 'country': 'United States',
            'exchange': 'NYSE', 'market_cap_basic': 500e6, 'close': 10, 'average_volume_90d_calc': 200000,
            'float_shares_outstanding_current': 20e6, 'relative_volume_10d_calc': 1.2, 'Perf.W': week,
            'Perf.1M': 8, '_symbol': 'NYSE:' + ticker, '_observed_at': '2026-11-20T22:00:00+00:00'}


def chart(close_hour=16, after=True, zero_volume=False):
    start = datetime(2026, 11, 20, 9, 30, tzinfo=NY)
    end = start.replace(hour=close_hour, minute=0)
    stamps, closes, volumes = [], [], []
    stamp = start
    while stamp < end:
        stamps.append(int(stamp.timestamp()))
        closes.append(100 + len(stamps))
        volumes.append(100)
        stamp += timedelta(minutes=5)
    if after:
        stamps += [int(end.timestamp()), int(end.timestamp()) + 300]
        closes += [200, 202]
        volumes += [0, 0] if zero_volume else [30, 40]
    return {'chart': {'result': [{'meta': {'currentTradingPeriod': {'regular': {'start': int(start.timestamp()), 'end': int(end.timestamp())}}},
        'timestamp': stamps, 'indicators': {'quote': [{'close': closes, 'volume': volumes}]}}]}}


class ModelTests(unittest.TestCase):
    def test_cap_boundaries(self):
        self.assertEqual([cap_group(n) for n in (0, 299999999, 300e6, 1999999999, 2e9, 10e9, 10e9 + 1, None)],
                         ['micro', 'micro', 'small', 'small', 'mid', 'mid', None, None])

    def test_units_and_distance(self):
        value = {'close': 110, 'sma': 100}
        self.assertAlmostEqual(convert(value, {'field': 'sma', 'operation': 'distance'}), 10)
        self.assertIsNone(convert({'close': 110, 'sma': 0}, {'field': 'sma', 'operation': 'distance'}))
        self.assertEqual(convert({'x': 125000000}, {'field': 'x', 'operation': 'millions'}), 125)
        self.assertEqual(convert({'close': 110, 'x': 2}, {'field': 'x', 'operation': 'previous_close'}), 108)

    def test_strict_week_range_and_missing_float(self):
        self.assertTrue(selected_eligible(raw(), CONFIG))
        self.assertFalse(selected_eligible(raw(week=0), CONFIG))
        self.assertFalse(selected_eligible(raw(week=-6), CONFIG))
        r = raw(); r['float_shares_outstanding_current'] = None
        self.assertFalse(selected_eligible(r, CONFIG))

    def test_selected_has_only_unique_tv_extras(self):
        row = select([raw()], CONFIG)[0]
        self.assertNotIn('Price', row)
        self.assertNotIn('TV.Price', row)
        self.assertNotIn('TV.P/E', row)
        self.assertIn('TV.Cash and Equivalents', row)
        self.assertEqual(row['Finviz Status'], 'PENDING')

    def test_wrong_growth_period_not_labeled_this_year(self):
        names = {f['name'] for f in FIELDS}
        self.assertIn('EPS Growth Last Fiscal Year', names)
        self.assertNotIn('EPS Growth This Year', names)
        self.assertNotIn('Performance (4 Hours)', names)

    def test_finviz_values_preserved(self):
        r = finviz_values({'text': {'ticker': 'ACEL'}, 'numbers': {'price': 10.25, 'averageVolume': 400000, 'perf4h': 8, 'trades': 99}})
        self.assertEqual(r['Price'], 10.25)
        self.assertEqual(r['Average Volume'], 400)
        self.assertNotIn('Performance (4 Hours)', r)
        self.assertNotIn('Trades', r)


class IntradayTests(unittest.TestCase):
    cutoff = datetime(2026, 11, 21, tzinfo=timezone.utc)

    def test_regular_four_hours_and_after_hours(self):
        r = calculate(chart(), self.cutoff)
        self.assertAlmostEqual(r['Performance (4 Hours)'], (178 / 130 - 1) * 100)
        self.assertEqual(r['After-Hours Close'], 202)
        self.assertAlmostEqual(r['After-Hours Change'], (202 / 178 - 1) * 100)
        self.assertEqual(r['After-Hours Volume'], 70)

    def test_partial_bars_ignored(self):
        r = calculate(chart(), datetime(2026, 11, 20, 16, 7, tzinfo=NY))
        self.assertEqual(r['After-Hours Close'], 200)
        self.assertEqual(r['After-Hours Volume'], 30)

    def test_zero_volume_is_not_verified(self):
        r = calculate(chart(zero_volume=True), self.cutoff)
        self.assertIsNone(r['After-Hours Volume'])
        self.assertEqual(r['After-Hours Close'], 202)

    def test_early_close_uses_metadata(self):
        r = calculate(chart(close_hour=13), self.cutoff)
        self.assertIsNone(r['Performance (4 Hours)'])
        self.assertEqual(r['After-Hours Close'], 202)
        self.assertEqual(r['After-Hours Volume'], 70)

    def test_no_session_metadata_no_invented_close(self):
        data = chart(); data['chart']['result'][0]['meta'] = {}
        self.assertEqual(calculate(data, self.cutoff)['Yahoo Status'], 'SESSION_METADATA_OR_BARS_UNAVAILABLE')

    def test_missing_regular_close_no_percent(self):
        data = chart(); r = data['chart']['result'][0]
        r['indicators']['quote'][0]['close'][-3] = None
        values = calculate(data, self.cutoff)
        self.assertIsNone(values['After-Hours Change'])


class SourceTests(unittest.TestCase):
    def test_http_block_opens_circuit_without_retry(self):
        with tempfile.TemporaryDirectory() as path:
            c = Client(Path(path), copy.deepcopy(CONFIG))
            with patch('urllib.request.urlopen', side_effect=urllib.error.HTTPError('https://example.com', 403, 'blocked', {}, None)) as call:
                with self.assertRaises(SourceError):
                    c.get('Finviz', 'https://example.com')
                with self.assertRaises(SourceError):
                    c.get('Finviz', 'https://example.com')
                self.assertEqual(call.call_count, 1)
                self.assertIn('Finviz', c.report()['source_stops'])

    def test_request_budget_does_not_make_a_request(self):
        with tempfile.TemporaryDirectory() as path:
            c = Client(Path(path), copy.deepcopy(CONFIG)); c.request_limit = 0
            with patch('urllib.request.urlopen') as call:
                with self.assertRaises(SourceError):
                    c.get('Yahoo', 'https://example.com')
                call.assert_not_called()
                self.assertTrue(c.report()['budget_exhausted'])

    def test_trade_count_is_n_not_volume(self):
        bars = [{'t': '2026-11-20T05:00:00Z', 'n': 1234, 'v': 2000000}]
        self.assertEqual(sources.trade_count(bars, '2026-11-20'), 1234)
        self.assertIsNone(sources.trade_count(bars, '2026-11-19'))

    def test_news_buckets_dedupe_and_no_future(self):
        cutoff = datetime(2026, 11, 21, tzinfo=timezone.utc)
        stories = [{'title': 'Headline', 'url': str(i), 'published_at': (cutoff - timedelta(days=age)).isoformat()}
                   for i, age in enumerate([0, 1, 2, 8, 15, 22, 29, -1])]
        result = sources.news_columns(stories + stories, cutoff)
        self.assertEqual(sum(k.endswith('Title') for k in result), 5)
        self.assertEqual(result['News Week 2 Item 1 URL'], '3')

    def test_finviz_only_one_page_per_twenty_and_json_parse(self):
        class C:
            def get(self, source, url):
                self.url = url
                return '<script type="application/json">{"screenerType":"x","data":{"rows":[]}}</script>', 'now'
        c = C(); rows, stamp = sources.finviz_page(c, ['A', 'B'], CONFIG)
        self.assertEqual(rows, [])
        self.assertIn('t=A%2CB', c.url)
        self.assertNotIn('/stock?', c.url)


class FakeClient:
    def __init__(self, fail_finviz=False):
        self.fail_finviz = fail_finviz
        self.errors = []
    def report(self):
        return {'requests': {}, 'source_stops': {}, 'errors': self.errors}
    def fail(self, source, reason):
        self.errors.append({'source': source, 'reason': reason})


class IntegrationTests(unittest.TestCase):
    def execute(self, directory, fail=False, count=1, page_size=500):
        config = copy.deepcopy(CONFIG)
        config.update(universe_limit=count, selection_limit=min(count, 500), page_size=page_size)
        def tv(client, config, offset, size):
            items = []
            for i in range(offset, min(offset + size, count)):
                data = raw('STOCK' + str(i))
                items.append({'s': data['_symbol'], 'd': [data.get(k) for k in TV_COLUMNS]})
            return {'totalCount': count, 'data': items}, '2026-11-20T22:00:00+00:00'
        batches = []
        def fv(client, tickers, config):
            batches.append(tickers)
            if fail:
                raise SourceError('HTTP 403')
            return [{'text': {'ticker': t}, 'numbers': {'price': 11}} for t in tickers], 'now'
        with patch.dict(os.environ, {'ALPACA_API_KEY': '', 'ALPACA_SECRET_KEY': ''}), \
             patch('streamlined_screener.sources.tradingview_page', side_effect=tv), \
             patch('streamlined_screener.sources.finviz_page', side_effect=fv), \
             patch('streamlined_screener.sources.yahoo_chart', return_value=(chart(), 'now')), \
             patch('streamlined_screener.sources.yahoo_news', return_value=([], 'now')):
            status = run(Path(directory), config, FakeClient(fail))
        return status, batches

    def test_complete_layout_and_actual_finviz_value(self):
        with tempfile.TemporaryDirectory() as path:
            s, batches = self.execute(path)
            self.assertEqual(s['counts']['small'], 1)
            self.assertEqual(s['finviz_rows_returned'], 1)
            from openpyxl import load_workbook
            book = load_workbook(Path(path) / 'screener.xlsx', read_only=True)
            self.assertEqual(book.sheetnames, ['Micro', 'Small', 'Mid', 'Finviz'])
            rows = list(book['Finviz'].values)
            self.assertEqual(rows[1][rows[0].index('Price')], 11)
            book.close()
            self.assertEqual(len(list(Path(path).glob('*.csv'))), 4)
            self.assertTrue((Path(path) / 'state.json.gz').exists())

    def test_finviz_block_preserves_tv_and_yahoo(self):
        with tempfile.TemporaryDirectory() as path:
            s, batches = self.execute(path, fail=True, count=21)
            self.assertEqual(s['status'], 'PARTIAL')
            self.assertEqual(s['counts']['finviz'], 21)
            self.assertEqual(len(batches), 1)
            import csv
            with open(Path(path) / 'finviz.csv', encoding='utf-8-sig') as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]['Price'], 'NA')
            self.assertNotEqual(rows[0]['Performance (4 Hours)'], 'NA')
            self.assertEqual(rows[-1]['Finviz Status'], 'NOT_ATTEMPTED_SOURCE_STOPPED')

    def test_pagination_and_batches(self):
        with tempfile.TemporaryDirectory() as path:
            s, batches = self.execute(path, count=41, page_size=17)
            self.assertEqual(s['tradingview_rows_scanned'], 41)
            self.assertEqual(list(map(len, batches)), [20, 20, 1])

    def test_tv_failure_initial_files_survive(self):
        with tempfile.TemporaryDirectory() as path, patch('streamlined_screener.sources.tradingview_page', side_effect=SourceError('blocked')):
            s = run(Path(path), copy.deepcopy(CONFIG), FakeClient())
            self.assertEqual(s['status'], 'FAILED')
            self.assertTrue((Path(path) / 'micro.csv').exists())
            self.assertTrue((Path(path) / 'screener.xlsx').exists())


if __name__ == '__main__':
    unittest.main()
