import json
import tempfile
import unittest
from pathlib import Path
from openpyxl import load_workbook
from streamlined_screener.archive import archive_run
from streamlined_screener.output import save, SELECTED_COLUMNS


class ArchiveTests(unittest.TestCase):
    def test_one_excel_settings_same_day_and_idempotency(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); source = root / 'output' / 'run'
            status = {'started_at': '2026-11-03T04:00:00+00:00', 'status': 'PARTIAL',
                      'settings': {'universe_limit': 3000, 'finviz_filters': 'sh_price_o2', 'selection_limit': None}}
            save(source, [], [{'Ticker': 'TEST', 'Price': 3}], status, final=True)
            repo = root / 'repo'
            self.assertEqual(archive_run(root / 'output', repo, '101'), '110226')
            self.assertEqual(archive_run(root / 'output', repo, '101'), '110226')
            self.assertEqual(archive_run(root / 'output', repo, '102'), '1102262')
            self.assertEqual(archive_run(root / 'output', repo, '103'), '1102263')
            saved = repo / 'screener_results'
            self.assertEqual(len(list(saved.glob('*.xlsx'))), 3)
            self.assertEqual(len(list(saved.glob('*.csv'))), 0)
            self.assertEqual(len(list(saved.glob('*.json'))), 0)
            book = load_workbook(saved / '110226gitwiz.xlsx', read_only=False)
            self.assertEqual(book.sheetnames, ['Micro', 'Small', 'Mid', 'Finviz', 'Market Report', 'Coverage and Errors'])
            sheet = book['Finviz']
            values = list(sheet.values)
            self.assertIn(('Share price', 'Over $2'), [tuple(r[:2]) for r in values])
            self.assertEqual(sheet.auto_filter.ref, f'A1:{__import__("openpyxl").utils.get_column_letter(len(SELECTED_COLUMNS))}2')
            self.assertIn('Download Excel', (saved / 'README.md').read_text())
            coverage = list(book['Coverage and Errors'].values)
            self.assertIn(('Finviz', 'Price', 1, 1, 0), coverage)
            self.assertIn('Finviz tickers', (saved / 'README.md').read_text())
            self.assertIn('Partial', (saved / 'README.md').read_text())
            book.close()

    def test_stopped_run_recovers_excel_from_checkpoint(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'output' / 'run'
            save(source, [], [{'Ticker': 'TEST'}], {'started_at': '2026-11-02T12:00:00+00:00',
                 'status': 'RUNNING', 'settings': {}})
            archive_run(root / 'output', root / 'repo', '1')
            self.assertTrue((root / 'repo/screener_results/110226gitwiz.xlsx').exists())
            self.assertIn('Partial', (root / 'repo/screener_results/README.md').read_text())

    def test_does_not_archive_without_results(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); source = root / 'output' / 'run'; source.mkdir(parents=True)
            (source / 'status.json').write_text(json.dumps({'started_at': '2026-11-02T12:00:00+00:00'}))
            with self.assertRaises(ValueError):
                archive_run(root / 'output', root / 'repo', '1')


if __name__ == '__main__':
    unittest.main()
