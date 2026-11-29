"""Offline regressions for the November 29 Yahoo RSS interruption."""
import copy
import gzip
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from streamlined_screener.diagnostics import completion_status, issue_summary
from streamlined_screener.http import Client, SourceError
from streamlined_screener.model import CONFIG
from streamlined_screener.run import run
from streamlined_screener.sources import yahoo_news


def response(body=b'<rss><channel/></rss>'):
    result = MagicMock()
    result.__enter__.return_value.read.return_value = body
    return result


def http_error(code=500):
    return urllib.error.HTTPError('https://feeds.finance.yahoo.com/', code,
                                  'failed', {}, io.BytesIO(b'failed'))


class ReliabilityTests(unittest.TestCase):
    def client(self, root):
        config = copy.deepcopy(CONFIG)
        config['request_spacing_seconds']['Yahoo'] = 0
        return Client(Path(root), config)

    def test_scattered_rss_errors_do_not_cancel_later_tickers(self):
        with tempfile.TemporaryDirectory() as root:
            client = self.client(root)
            # Three failed tickers, each bounded to two attempts, with good
            # feeds in between. The former cumulative circuit stopped here.
            replies = []
            for _ in range(3):
                replies.extend([http_error(), http_error(), response()])
            with patch('urllib.request.urlopen', side_effect=replies) as call:
                for bad, good in [('THG', 'GOOD1'), ('OPRT', 'GOOD2'), ('BAD3', 'GOOD3')]:
                    with self.assertRaises(SourceError):
                        yahoo_news(client, bad)
                    self.assertEqual(yahoo_news(client, good)[0], [])
            self.assertEqual(call.call_count, 9)
            self.assertEqual(client.report()['source_stops'], {})
            self.assertEqual(len(client.report()['errors']), 6)

    def test_rss_outage_stops_only_news_and_prices_still_work(self):
        with tempfile.TemporaryDirectory() as root:
            client = self.client(root)
            replies = [http_error() for _ in range(6)] + [response(b'{"chart":{}}')]
            with patch('urllib.request.urlopen', side_effect=replies) as call:
                for ticker in ('BAD1', 'BAD2', 'BAD3', 'NOT_REQUESTED'):
                    with self.assertRaises(SourceError):
                        yahoo_news(client, ticker)
                body, _ = client.get('Yahoo', 'https://query1.finance.yahoo.com/chart/SPY')
            self.assertEqual(json.loads(body), {'chart': {}})
            self.assertEqual(call.call_count, 7)
            report = client.report()
            self.assertEqual(set(report['source_stops']), {'Yahoo News'})
            self.assertEqual(completion_status(True, report), 'COMPLETE_WITH_GAPS')
            self.assertIn('Stopped sources: Yahoo News', issue_summary(report))
            self.assertEqual(completion_status(True, {**report, 'collection_errors':
                [{'source': 'Finviz', 'reason': 'Pagination incomplete'}]}), 'PARTIAL')

    def test_rate_limit_is_never_retried(self):
        with tempfile.TemporaryDirectory() as root:
            client = self.client(root)
            with patch('urllib.request.urlopen', side_effect=http_error(429)) as call:
                for _ in range(2):
                    with self.assertRaises(SourceError):
                        yahoo_news(client, 'TEST')
            self.assertEqual(call.call_count, 1)
            self.assertIn('Yahoo News', client.report()['source_stops'])

    def test_missing_symbol_feeds_do_not_stop_other_tickers(self):
        with tempfile.TemporaryDirectory() as root:
            client = self.client(root)
            with patch('urllib.request.urlopen', side_effect=[http_error(404) for _ in range(4)] + [response()]):
                for ticker in ('BAD1', 'BAD2', 'BAD3', 'BAD4'):
                    with self.assertRaises(SourceError):
                        yahoo_news(client, ticker)
                yahoo_news(client, 'GOOD')
            self.assertFalse(client.report()['source_stops'])

    def test_news_outage_preserves_all_rows_and_still_collects_trades(self):
        with tempfile.TemporaryDirectory() as root:
            client = self.client(root)
            client.disabled['Yahoo News'] = 'HTTP 500: failed'
            config = copy.deepcopy(CONFIG)
            config.update(universe_limit=1, selection_limit=0)
            data = {'totalCount': 2, 'firstRow': 0, 'rows': [
                {'text': {'ticker': ticker, 'newsTitle': 'Saved Finviz headline'},
                 'numbers': {'price': 10}} for ticker in ('ONE', 'TWO')]}
            context = {'start': 1795789800, 'end': 1795802400, 'day': '2026-11-27'}
            def bars(client, tickers, key, secret, cutoff, timeframe='1Day', start=None):
                return {t: ([{'t': '2026-11-27T17:55:00Z', 'c': 10, 'v': 100}]
                            if timeframe == '5Min' else [{'t': '2026-11-27T05:00:00Z', 'n': 123}])
                        for t in tickers}, 'now'
            with patch.dict(os.environ, {'ALPACA_API_KEY': 'fake', 'ALPACA_SECRET_KEY': 'fake'}), \
                 patch('streamlined_screener.sources.tradingview_page', return_value=({'data': [], 'totalCount': 0}, 'now')), \
                 patch('streamlined_screener.sources.finviz_page', return_value=(data, 'now')), \
                 patch('streamlined_screener.market_report.collect', return_value=([], [])), \
                 patch('streamlined_screener.sources.yahoo_chart', return_value=({}, 'now')), \
                 patch('streamlined_screener.run.session_context', return_value=context), \
                 patch('streamlined_screener.sources.alpaca_pages', side_effect=bars) as alpaca:
                status = run(Path(root), config, client)
            state = json.load(gzip.open(Path(root) / 'state.json.gz', 'rt'))
            self.assertEqual(status['status'], 'COMPLETE_WITH_GAPS')
            self.assertEqual(status['counts']['finviz'], 2)
            self.assertEqual(alpaca.call_count, 2)
            for row in state['selected']:
                self.assertEqual(row['Trades'], 123)
                self.assertEqual(row['News Title'], 'Saved Finviz headline')
                self.assertEqual(row['News Status'], 'SOURCE_UNAVAILABLE')
                self.assertEqual(row['Performance (4 Hours) Status'], 'SESSION_SHORTER_THAN_FOUR_HOURS')
            self.assertTrue((Path(root) / 'screener.xlsx').is_file())


if __name__ == '__main__':
    unittest.main()
