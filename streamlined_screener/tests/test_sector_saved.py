import unittest
from pathlib import Path
from streamlined_screener.market_report import group_rows, SECTOR_URL


class SavedSectorTests(unittest.TestCase):
    def test_current_header_without_table_row(self):
        saved = (Path(__file__).parent / 'fixtures/finviz_sector_saved_20261126.html').read_text()
        rows = group_rows(saved, 'Sector Performance', SECTOR_URL,
                          '2026-11-26T21:23:00+00:00')
        # Exercise the real saved sector table without requesting unrelated
        # briefings, breadth, industry data or asset histories.
        sectors = [r for r in rows if r['Period'] in ('Daily', 'Weekly', 'Monthly')]
        self.assertEqual(len(sectors), 33)
        self.assertTrue(all(r['Status'] == 'OK' for r in sectors))
        lookup = {(r['Item'], r['Period']): r['Value'] for r in sectors}
        self.assertAlmostEqual(lookup['Basic Materials', 'Daily'], 2.27)
        self.assertAlmostEqual(lookup['Basic Materials', 'Weekly'], -0.05)
        self.assertAlmostEqual(lookup['Basic Materials', 'Monthly'], -8.17)
        self.assertAlmostEqual(lookup['Technology', 'Daily'], -0.80)
