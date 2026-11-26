import unittest
from pathlib import Path
from streamlined_screener.market_report import collect


class SavedSectorTests(unittest.TestCase):
    def test_current_header_without_table_row(self):
        saved = (Path(__file__).parent / 'fixtures/finviz_sector_saved_20261126.html').read_text()
        class Client:
            def get(self, source, url):
                if source == 'Finviz':
                    return saved, '2026-11-26T21:23:00+00:00'
                return '<rss><channel></channel></rss>', '2026-11-26T21:23:00+00:00'
        rows, errors = collect(Client())
        self.assertEqual(errors, [])
        sectors = [r for r in rows if r['Category'] == 'Sector Performance']
        self.assertEqual(len(sectors), 33)
        lookup = {(r['Item'], r['Period']): r['Value'] for r in sectors}
        self.assertEqual(lookup['Basic Materials', 'Daily'], '2.27%')
        self.assertEqual(lookup['Basic Materials', 'Weekly'], '-0.05%')
        self.assertEqual(lookup['Basic Materials', 'Monthly'], '-8.17%')
        self.assertEqual(lookup['Technology', 'Daily'], '-0.80%')
