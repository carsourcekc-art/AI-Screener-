"""Offline report checks using the real paced HTTP client with mocked transport."""
import copy
import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
from streamlined_screener.http import Client
from streamlined_screener.market_report import collect
from streamlined_screener.model import CONFIG
from streamlined_screener.output import save

SECTORS = '<table><tr><th>Name</th><th>Perf Week</th><th>Perf Month</th><th>Change %</th></tr><tr><td>Technology</td><td>2%</td><td>5%</td><td>-1%</td></tr></table>'
RSS = '<rss><channel><item><title>Sample headline</title><link>https://example.org/story</link><pubDate>Mon, 23 Nov 2026 12:00:00 GMT</pubDate></item></channel></rss>'


class MarketReportTests(unittest.TestCase):
    def collect_fixture(self, path, sector=SECTORS, feed=RSS):
        client = Client(Path(path), copy.deepcopy(CONFIG))
        def respond(req, **kwargs):
            body = sector if 'finviz.com' in req.full_url else feed
            return io.BytesIO(body.encode())
        with patch('urllib.request.urlopen', side_effect=respond) as http:
            rows, errors = collect(client)
        self.assertEqual(http.call_count, 3)
        return rows, errors, client

    def test_three_requests_with_real_source_pacing(self):
        with tempfile.TemporaryDirectory() as path:
            rows, errors, client = self.collect_fixture(path)
            self.assertEqual(errors, [])
            self.assertEqual(client.report()['requests'], {'Finviz': 1, 'US News': 1, 'Global News': 1})
            self.assertEqual([r['Value'] for r in rows[:3]], ['-1%', '2%', '5%'])
            self.assertTrue(all(r['Status'] == 'OK' for r in rows))

    def test_bad_sector_page_preserves_both_news_feeds(self):
        with tempfile.TemporaryDirectory() as path:
            rows, errors, _ = self.collect_fixture(path, sector='<html>Unavailable</html>')
            self.assertEqual(len(errors), 1)
            self.assertEqual(len([r for r in rows if r['Status'] == 'OK']), 2)
            self.assertEqual({r['Period'] for r in rows[:3]}, {'Daily', 'Weekly', 'Monthly'})

    def test_header_aliases(self):
        with tempfile.TemporaryDirectory() as path:
            rows, errors, _ = self.collect_fixture(path, sector=SECTORS.replace('Perf Week', 'Performance (Week)').replace('Perf Month', 'Performance (Month)'))
            self.assertFalse(errors)
            self.assertEqual(len(rows), 5)

    def test_bad_news_format_is_explicit(self):
        with tempfile.TemporaryDirectory() as path:
            rows, errors, _ = self.collect_fixture(path, feed='<html>Blocked</html>')
            self.assertEqual(len(errors), 2)
            self.assertEqual([r['Status'] for r in rows[-2:]], ['SOURCE_UNAVAILABLE'] * 2)

    def test_five_sheets_with_report_and_empty_checkpoint(self):
        with tempfile.TemporaryDirectory() as path:
            out = Path(path)
            for rows in ([], [{'Category': 'US News', 'Item': '=unsafe()', 'Status': 'OK'}]):
                save(out, [], [], {'market_report_rows': rows}, final=True)
                with (out / 'market_report.csv').open(encoding='utf-8-sig') as handle:
                    self.assertEqual(len(list(csv.DictReader(handle))), len(rows))
                book = load_workbook(out / 'screener.xlsx', read_only=True)
                self.assertEqual(book.sheetnames, ['Micro', 'Small', 'Mid', 'Finviz', 'Market Report', 'Coverage and Errors'])
                if rows:
                    self.assertEqual(book['Market Report']['C2'].data_type, 's')
                book.close()
