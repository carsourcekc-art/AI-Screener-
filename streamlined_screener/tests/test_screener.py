import copy
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
import urllib.error
import io
import gzip
from zoneinfo import ZoneInfo

from streamlined_screener import sources
from streamlined_screener.http import Client, SourceError
from streamlined_screener.intraday import calculate, calculate_sip, session_context
from streamlined_screener.model import CONFIG, FIELDS, TV_COLUMNS, attach_tv, cap_group, convert, finviz_values, parse_selection_limit, selected_row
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
    def test_uncapped_finviz_default_and_larger_discovery(self):
        self.assertIsNone(CONFIG['selection_limit'])
        self.assertEqual(CONFIG['universe_limit'], 3000)
        for value in (None, 'all', 'ALL', 0, '0'):
            self.assertEqual(parse_selection_limit(value), 0)
        self.assertEqual(parse_selection_limit('1500'), 1500)
        with self.assertRaises(ValueError):
            parse_selection_limit(-1)

    def test_cap_boundaries(self):
        self.assertEqual([cap_group(n) for n in (0, 299999999, 300e6, 1999999999, 2e9, 10e9, 10e9 + 1, None)],
                         ['micro', 'micro', 'small', 'small', 'mid', 'mid', None, None])

    def test_units_and_distance(self):
        value = {'close': 110, 'sma': 100}
        self.assertAlmostEqual(convert(value, {'field': 'sma', 'operation': 'distance'}), 10)
        self.assertIsNone(convert({'close': 110, 'sma': 0}, {'field': 'sma', 'operation': 'distance'}))
        self.assertEqual(convert({'x': 125000000}, {'field': 'x', 'operation': 'millions'}), 125)
        self.assertEqual(convert({'close': 110, 'x': 2}, {'field': 'x', 'operation': 'previous_close'}), 108)

    def test_finviz_membership_does_not_apply_tv_week_gate(self):
        row = selected_row({'text': {'ticker': 'ACEL'}, 'numbers': {'perf1w': 40.78}}, 'now')
        self.assertEqual(row['Ticker'], 'ACEL')
        self.assertEqual(row['Performance (Week)'], 40.78)
        self.assertEqual(row['Selection Source'], 'Finviz server filters')

    def test_selected_has_only_unique_tv_extras(self):
        row = {'Ticker': 'ACEL'}
        attach_tv(row, raw())
        self.assertNotIn('Price', row)
        self.assertNotIn('TV.Price', row)
        self.assertNotIn('TV.P/E', row)
        self.assertIn('TV.Cash and Equivalents', row)
        self.assertEqual(row['TradingView Coverage'], 'RETURNED')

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
        r = calculate(chart(), self.cutoff, official_close=178)
        self.assertAlmostEqual(r['Performance (4 Hours)'], (178 / 130 - 1) * 100)
        self.assertEqual(r['After-Hours Close'], 202)
        self.assertAlmostEqual(r['After-Hours Change'], (202 / 178 - 1) * 100)
        self.assertIsNone(r['After-Hours Volume'])

    def test_partial_bars_ignored(self):
        r = calculate(chart(), datetime(2026, 11, 20, 16, 7, tzinfo=NY))
        self.assertIsNone(r['After-Hours Close'])
        self.assertIsNone(r['After-Hours Volume'])

    def test_zero_volume_is_not_verified(self):
        r = calculate(chart(zero_volume=True), self.cutoff)
        self.assertIsNone(r['After-Hours Volume'])
        self.assertIsNone(r['After-Hours Close'])

    def test_early_close_uses_metadata(self):
        r = calculate(chart(close_hour=13), self.cutoff)
        self.assertIsNone(r['Performance (4 Hours)'])
        self.assertEqual(r['Performance (4 Hours) Status'], 'SESSION_SHORTER_THAN_FOUR_HOURS')
        self.assertEqual(r['After-Hours Close'], 202)
        self.assertIsNone(r['After-Hours Volume'])

    def test_no_session_metadata_no_invented_close(self):
        data = chart(); data['chart']['result'][0]['meta'] = {}
        self.assertEqual(calculate(data, self.cutoff)['Yahoo Status'], 'SESSION_METADATA_OR_BARS_UNAVAILABLE')

    def test_missing_regular_close_no_percent(self):
        data = chart(); r = data['chart']['result'][0]
        r['indicators']['quote'][0]['close'][-3] = None
        values = calculate(data, self.cutoff)
        self.assertIsNone(values['After-Hours Change'])

    def test_saved_yahoo_closing_quotes_are_not_extended_trades(self):
        fixtures = json.loads((Path(__file__).parent / 'fixtures/yahoo_saved_20261120.json').read_text())
        for ticker in ('ACEL', 'AN', 'ALRM'):
            with self.subTest(ticker=ticker):
                result = calculate(fixtures[ticker], self.cutoff)
                self.assertIsNone(result['After-Hours Close'])
                self.assertIsNone(result['After-Hours Volume'])

    def test_saved_yahoo_regular_session_context(self):
        fixtures = json.loads((Path(__file__).parent / 'fixtures/yahoo_saved_20261120.json').read_text())
        context = session_context(fixtures['ACEL'], self.cutoff)
        self.assertEqual(context['day'], '2026-11-20')
        self.assertEqual(datetime.fromtimestamp(context['end'], NY).hour, 16)

    def test_sip_official_close_fixes_algt_change(self):
        context = session_context(chart(), self.cutoff)
        end = datetime.fromtimestamp(context['end'], timezone.utc)
        bars = [{'t': (end - timedelta(minutes=5)).isoformat(), 'c': 91.39, 'v': 100},
                {'t': end.isoformat(), 'c': 91.21, 'v': 10000},
                {'t': (end + timedelta(minutes=5)).isoformat(), 'c': 91.04, 'v': 200}]
        result = calculate_sip(bars, context, self.cutoff, official_close=91.21)
        self.assertEqual(result['After-Hours Close'], 91.04)
        self.assertAlmostEqual(result['After-Hours Change'], -0.1863830715930317)
        self.assertIn('NOT_FINVIZ_VALIDATED', result['After-Hours Volume Status'])

    def test_sip_boundary_alone_cannot_prove_extended_trading(self):
        context = session_context(chart(), self.cutoff)
        stamp = datetime.fromtimestamp(context['end'], timezone.utc)
        result = calculate_sip([{'t': stamp.isoformat(), 'c': 10, 'v': 100000}], context, self.cutoff, 10)
        self.assertIsNone(result['After-Hours Close'])
        self.assertIsNone(result['After-Hours Volume'])
        self.assertEqual(result['After-Hours Status'], 'CLOSE_BOUNDARY_ONLY_UNVERIFIED')

    def test_sip_completed_window_excludes_future_and_off_grid_rows(self):
        context = session_context(chart(), self.cutoff)
        end = datetime.fromtimestamp(context['end'], timezone.utc)
        bars = [{'t': (end + timedelta(minutes=5)).isoformat(), 'c': 11, 'v': 20},
                {'t': (end + timedelta(minutes=10)).isoformat(), 'c': 99, 'v': 100},
                {'t': (end + timedelta(minutes=5, seconds=30)).isoformat(), 'c': 80, 'v': 100}]
        result = calculate_sip(bars, context, end + timedelta(minutes=12), 10)
        self.assertEqual(result['After-Hours Close'], 11)
        self.assertEqual(result['After-Hours Volume'], 20)

    def test_sip_regular_four_hour_window_and_stale_baseline(self):
        context = session_context(chart(), self.cutoff)
        start = datetime.fromtimestamp(context['start'], timezone.utc)
        bars = [{'t': (start + timedelta(minutes=5 * i)).isoformat(), 'c': 100 + i, 'v': 10} for i in range(78)]
        result = calculate_sip(bars, context, self.cutoff, 178)
        self.assertAlmostEqual(result['Performance (4 Hours)'], (178 / 129 - 1) * 100)
        # A gap around the exact noon baseline cannot be silently filled from much earlier data.
        bars = [b for i, b in enumerate(bars) if i not in (27, 28, 29)]
        result = calculate_sip(bars, context, self.cutoff, 178)
        self.assertIsNone(result['Performance (4 Hours)'])


class SourceTests(unittest.TestCase):
    def test_alpaca_symbol_conversion_preserves_original_output_key(self):
        class C:
            def get(self, source, url, headers):
                from urllib.parse import urlparse, parse_qs
                params = parse_qs(urlparse(url).query)
                assert params['symbols'] == ['HEI.A,AAPL']
                return json.dumps({'bars': {'HEI.A': [{'c': 239.62}], 'AAPL': [{'c': 250}]}}), 'now'
        rows, _ = sources.alpaca_pages(C(), ['HEI-A', 'AAPL'], 'key', 'secret', datetime(2026, 11, 21, tzinfo=timezone.utc))
        self.assertEqual(rows['HEI-A'][0]['c'], 239.62)
        self.assertNotIn('HEI.A', rows)

    def test_alpaca_rejects_one_symbol_and_collects_remaining(self):
        with tempfile.TemporaryDirectory() as path:
            config = copy.deepcopy(CONFIG); config['request_spacing_seconds']['Alpaca'] = 0
            client = Client(Path(path), config)
            response = unittest.mock.MagicMock()
            response.__enter__.return_value.read.return_value = b'{"bars":{"AAPL":[{"c":250}]}}'
            bad = urllib.error.HTTPError('https://data.alpaca.markets/v2/stocks/bars', 400, 'bad request', {},
                                         io.BytesIO(b'{"message":"invalid symbol: BAD-XX"}'))
            with patch('urllib.request.urlopen', side_effect=[bad, response]) as call:
                rows, _ = sources.alpaca_pages(client, ['AAPL', 'BAD-XX'], 'key', 'secret', datetime(2026, 11, 21, tzinfo=timezone.utc))
            self.assertEqual(list(rows), ['AAPL'])
            self.assertEqual(call.call_count, 2)
            self.assertEqual(client.report()['rejected_symbols'][0]['ticker'], 'BAD-XX')
            self.assertEqual(client.report()['source_stops'], {})
            self.assertTrue(list((Path(path) / 'raw').glob('alpaca_error_*.json.gz')))

    def test_repeated_symbol_rejections_do_not_disable_provider(self):
        with tempfile.TemporaryDirectory() as path:
            config = copy.deepcopy(CONFIG); config['request_spacing_seconds']['Alpaca'] = 0
            client = Client(Path(path), config)
            bad = [urllib.error.HTTPError('https://example.com', 400, 'bad request', {},
                   io.BytesIO(json.dumps({'message': 'invalid symbol: ' + s}).encode())) for s in ['BAD-AA', 'BAD-BB', 'BAD-CC']]
            response = unittest.mock.MagicMock()
            response.__enter__.return_value.read.return_value = b'{"bars":{"GOOD":[{"c":5}]}}'
            with patch('urllib.request.urlopen', side_effect=bad + [response]):
                rows, _ = sources.alpaca_pages(client, ['BAD-AA', 'BAD-BB', 'BAD-CC', 'GOOD'], 'key', 'secret', datetime(2026, 11, 21, tzinfo=timezone.utc))
            self.assertEqual(list(rows), ['GOOD'])
            self.assertEqual(len(client.report()['rejected_symbols']), 3)
            self.assertNotIn('Alpaca', client.report()['source_stops'])

    def test_http_error_message_saved_without_credentials(self):
        with tempfile.TemporaryDirectory() as path:
            client = Client(Path(path), copy.deepcopy(CONFIG))
            bad = urllib.error.HTTPError('https://example.com', 400, 'bad request', {},
                 io.BytesIO(b'{"message":"bad start example-key example-secret"}'))
            with patch('urllib.request.urlopen', side_effect=bad):
                with self.assertRaises(SourceError) as caught:
                    client.get('Alpaca', 'https://example.com', headers={'APCA-API-KEY-ID': 'example-key', 'APCA-API-SECRET-KEY': 'example-secret'})
            self.assertEqual(caught.exception.status_code, 400)
            saved = list((Path(path) / 'raw').glob('alpaca_error_*.json.gz'))[0]
            content = gzip.decompress(saved.read_bytes()).decode()
            self.assertIn('bad start', content)
            self.assertNotIn('example-key', content)
            self.assertNotIn('example-secret', content)

    def test_invalid_symbol_retry_restarts_pagination_without_duplicate_bars(self):
        class C:
            def __init__(self): self.calls = 0; self.rejected = []
            def record_rejected(self, *args): self.rejected.append(args)
            def get(self, source, url, headers):
                self.calls += 1
                if self.calls == 1:
                    return '{"bars":{"GOOD":[{"c":5}]},"next_page_token":"page2"}', 'now'
                if self.calls == 2:
                    raise SourceError('bad symbol', status_code=400, provider_message='invalid symbol: BAD-XX')
                self.assert_restart(url)
                return '{"bars":{"GOOD":[{"c":5}]}}', 'now'
            def assert_restart(self, url):
                assert 'page_token' not in url and 'BAD-XX' not in url
        client = C()
        rows, _ = sources.alpaca_pages(client, ['GOOD', 'BAD-XX'], 'key', 'secret', datetime(2026, 11, 21, tzinfo=timezone.utc))
        self.assertEqual(len(rows['GOOD']), 1)
        self.assertEqual(len(client.rejected), 1)
    def test_broad_query_has_no_price_volume_performance_gate(self):
        class C:
            def get(self, source, url, payload):
                self.payload = payload
                return '{"totalCount":0,"data":[]}', 'now'
        c = C(); sources.tradingview_page(c, CONFIG, 0, 100)
        fields = {f['left'] for f in c.payload['filter']}
        self.assertEqual(fields, {'exchange', 'type', 'country', 'market_cap_basic'})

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

    def test_bulk_sip_five_minute_paginates_all_symbols(self):
        class C:
            def __init__(self):
                self.calls = []
            def get(self, source, url, headers):
                self.calls.append(url)
                return (json.dumps({'bars': {'A': [{'t': '2026-11-20T15:00:00Z', 'c': 10, 'v': 1}]}, 'next_page_token': 'next'})
                        if len(self.calls) == 1 else json.dumps({'bars': {'B': [{'t': '2026-11-20T15:00:00Z', 'c': 20, 'v': 2}]}})), 'now'
        c = C()
        rows, observed = sources.alpaca_pages(c, ['A', 'B'], 'key', 'secret', datetime(2026, 11, 21, tzinfo=timezone.utc),
                                             timeframe='5Min', start=datetime(2026, 11, 20, 14, 30, tzinfo=timezone.utc))
        self.assertEqual(set(rows), {'A', 'B'})
        self.assertIn('timeframe=5Min', c.calls[0])
        self.assertIn('feed=sip', c.calls[0])
        self.assertIn('page_token=next', c.calls[1])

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
                return '<script type="application/json">{"screenerType":"x","data":{"rows":[],"totalCount":0}}</script>', 'now'
        c = C(); data, stamp = sources.finviz_page(c, CONFIG, 20)
        self.assertEqual(data['rows'], [])
        from urllib.parse import parse_qs, urlparse
        params = parse_qs(urlparse(c.url).query)
        self.assertEqual(params['f'], [CONFIG['finviz_filters']])
        self.assertEqual(params['r'], ['21'])
        self.assertNotIn('t', params)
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
    def test_finviz_membership_tv_supplement_and_bulk_sip(self):
        config = copy.deepcopy(CONFIG)
        config.update(universe_limit=1, selection_limit=500)
        def tv_item(ticker):
            r = raw(ticker, week=15)
            return {'s': r['_symbol'], 'd': [r.get(k) for k in TV_COLUMNS]}
        fdata = {'rows': [{'text': {'ticker': 'APPN', 'exchange': 'NYSE'},
                          'numbers': {'marketCap': 500, 'price': 51.79, 'perf1w': 15}}], 'totalCount': 1, 'firstRow': 0}
        def alpaca(client, tickers, key, secret, cutoff, timeframe='1Day', start=None):
            self.assertEqual(tickers, ['APPN'])
            if timeframe == '5Min':
                bars = [{'t': '2026-11-20T16:55:00Z', 'c': 50, 'v': 50},
                        {'t': '2026-11-20T20:55:00Z', 'c': 51.7, 'v': 50},
                        {'t': '2026-11-20T21:00:00Z', 'c': 51.79, 'v': 10000},
                        {'t': '2026-11-20T21:05:00Z', 'c': 52.02, 'v': 500}]
            else:
                bars = [{'t': '2026-11-20T05:00:00Z', 'n': 4000, 'v': 900000}]
            return {'APPN': bars}, 'now'
        with tempfile.TemporaryDirectory() as path, \
             patch.dict(os.environ, {'ALPACA_API_KEY': 'fake', 'ALPACA_SECRET_KEY': 'fake'}), \
             patch('streamlined_screener.sources.tradingview_page', return_value=({'data': [tv_item('TVONLY')], 'totalCount': 10}, 'now')), \
             patch('streamlined_screener.sources.finviz_page', return_value=(fdata, 'now')), \
             patch('streamlined_screener.sources.tradingview_symbols', return_value=([tv_item('APPN')], 'now')) as supplemental, \
             patch('streamlined_screener.sources.yahoo_chart', return_value=(chart(), 'now')) as yahoo, \
             patch('streamlined_screener.sources.yahoo_news', return_value=([], 'now')), \
             patch('streamlined_screener.sources.alpaca_pages', side_effect=alpaca):
            status = run(Path(path), config, FakeClient())
            import csv
            with open(Path(path) / 'finviz.csv', encoding='utf-8-sig') as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([r['Ticker'] for r in rows], ['APPN'])
            self.assertEqual(rows[0]['Performance (Week)'], '15')
            self.assertEqual(rows[0]['After-Hours Close'], '52.02')
            self.assertEqual(rows[0]['Trades'], '4000')
            self.assertEqual(rows[0]['Intraday Source'], 'Alpaca historical SIP five minute bars')
            self.assertEqual(status['tradingview_supplemented_rows'], 1)
            self.assertEqual(status['counts']['small'], 2)
            self.assertEqual(status['selection_shortfall'], 499)
            self.assertTrue(status['universe_capped'])
            yahoo.assert_called_once()
            self.assertEqual(yahoo.call_args.args[1], 'SPY')
            supplemental.assert_called_once()

    def execute(self, directory, fail=False, count=1, page_size=500, tv_fail=False):
        config = copy.deepcopy(CONFIG)
        config.update(universe_limit=count, selection_limit=0, page_size=page_size)
        def tv(client, config, offset, size):
            if tv_fail:
                raise SourceError('TradingView blocked')
            items = []
            for i in range(offset, min(offset + size, count)):
                data = raw('STOCK' + str(i))
                items.append({'s': data['_symbol'], 'd': [data.get(k) for k in TV_COLUMNS]})
            return {'totalCount': count, 'data': items}, '2026-11-20T22:00:00+00:00'
        batches = []
        def fv(client, config, offset):
            tickers = ['STOCK' + str(i) for i in range(offset, min(offset + 20, count))]
            batches.append(tickers)
            if fail is True or fail == 'second' and offset >= 20:
                raise SourceError('HTTP 403')
            return {'rows': [{'text': {'ticker': t, 'exchange': 'NYSE'}, 'numbers': {'price': 11, 'marketCap': 500}} for t in tickers],
                    'totalCount': count, 'firstRow': offset}, 'now'
        with patch.dict(os.environ, {'ALPACA_API_KEY': '', 'ALPACA_SECRET_KEY': ''}), \
             patch('streamlined_screener.sources.tradingview_page', side_effect=tv), \
             patch('streamlined_screener.sources.finviz_page', side_effect=fv), \
             patch('streamlined_screener.sources.tradingview_symbols', return_value=([], 'now')), \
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
            self.assertEqual(book.sheetnames, ['Micro', 'Small', 'Mid', 'Finviz', 'Market Report', 'Coverage and Errors'])
            rows = list(book['Finviz'].values)
            self.assertEqual(rows[1][rows[0].index('Price')], 11)
            book.close()
            self.assertEqual(len(list(Path(path).glob('*.csv'))), 5)
            self.assertTrue((Path(path) / 'state.json.gz').exists())

    def test_finviz_block_preserves_tv_and_yahoo(self):
        with tempfile.TemporaryDirectory() as path:
            s, batches = self.execute(path, fail=True, count=21)
            self.assertEqual(s['status'], 'PARTIAL')
            self.assertEqual(s['counts']['finviz'], 0)
            self.assertEqual(s['counts']['small'], 21)
            self.assertEqual(len(batches), 1)
            import csv
            with open(Path(path) / 'finviz.csv', encoding='utf-8-sig') as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows, [])

    def test_pagination_and_batches(self):
        with tempfile.TemporaryDirectory() as path:
            s, batches = self.execute(path, count=41, page_size=17)
            self.assertEqual(s['tradingview_rows_scanned'], 41)
            self.assertEqual(list(map(len, batches)), [20, 20, 1])

    def test_uncapped_finviz_pagination_passes_500(self):
        with tempfile.TemporaryDirectory() as path:
            status, batches = self.execute(path, count=505)
            self.assertEqual(status['counts']['finviz'], 505)
            self.assertEqual(len(batches), 26)
            self.assertEqual(status['selection_mode'], 'ALL_FINVIZ_MATCHES')
            self.assertFalse(status['selection_capped'])
            self.assertFalse(status['finviz_collection_incomplete'])

    def test_finviz_second_page_failure_preserves_first_page(self):
        with tempfile.TemporaryDirectory() as path:
            status, batches = self.execute(path, fail='second', count=21)
            self.assertEqual(status['status'], 'PARTIAL')
            self.assertEqual(status['counts']['finviz'], 20)
            self.assertEqual(status['finviz_rows_returned'], 20)
            self.assertEqual(len(batches), 2)

    def test_tv_failure_does_not_delete_finviz_matches(self):
        with tempfile.TemporaryDirectory() as path:
            status, batches = self.execute(path, count=1, tv_fail=True)
            self.assertEqual(status['status'], 'PARTIAL')
            self.assertEqual(status['counts']['finviz'], 1)
            self.assertEqual(status['finviz_rows_returned'], 1)

    def test_tv_failure_initial_files_survive(self):
        with tempfile.TemporaryDirectory() as path, patch('streamlined_screener.sources.tradingview_page', side_effect=SourceError('blocked')), \
             patch('streamlined_screener.sources.finviz_page', side_effect=SourceError('blocked')):
            s = run(Path(path), copy.deepcopy(CONFIG), FakeClient())
            self.assertEqual(s['status'], 'FAILED')
            self.assertTrue((Path(path) / 'micro.csv').exists())
            self.assertTrue((Path(path) / 'screener.xlsx').exists())


if __name__ == '__main__':
    unittest.main()

