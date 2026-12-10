import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess, CalledProcessError
from openpyxl import load_workbook
from streamlined_screener.archive import archive_run, publish_download, write_results_page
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

    def test_results_date_uses_six_am_central_cutoff(self):
        cases = [
            ('2026-12-09T11:59:59+00:00', '120826', 'Dec 08, 2026', 'Dec 09, 2026 05:59 AM'),
            ('2026-12-09T12:00:00+00:00', '120926', 'Dec 09, 2026', 'Dec 09, 2026 06:00 AM'),
            ('2026-07-01T10:59:59+00:00', '063026', 'Jun 30, 2026', 'Jul 01, 2026 05:59 AM'),
            ('2026-07-01T11:00:00+00:00', '070126', 'Jul 01, 2026', 'Jul 01, 2026 06:00 AM'),
        ]
        for timestamp, prefix, day, run_time in cases:
            with self.subTest(timestamp=timestamp), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                source = root / 'output' / 'run'
                save(source, [], [{'Ticker': 'TEST'}], {'started_at': timestamp,
                     'status': 'COMPLETE', 'settings': {}}, final=True)
                repo = root / 'repo'
                self.assertEqual(archive_run(root / 'output', repo, '1'), prefix)
                page = (repo / 'screener_results' / 'README.md').read_text()
                self.assertIn(f'| {day} | {run_time} |', page)
                self.assertIn(f'({prefix}gitwiz.xlsx)', page)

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


    def test_attachment_links_and_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            folder = repo / 'screener_results'
            folder.mkdir()
            filename = '110226gitwiz.xlsx'
            (folder / filename).write_bytes(b'unchanged workbook')
            index = repo / 'docs/internal/screener_results_index.json'
            index.parent.mkdir(parents=True)
            records = [{'run_id': '101', 'started_at': '2026-11-03T04:00:00+00:00',
                        'filename': filename}]
            index.write_text(json.dumps(records))
            write_results_page(repo, records)
            page = folder / 'README.md'
            self.assertIn(f'[Download Excel (file page)]({filename})', page.read_text())
            self.assertNotIn('?raw=true', page.read_text())
            env = {'GITHUB_REPOSITORY': 'owner/repo', 'GITHUB_SHA': 'abc'}
            with patch.dict('os.environ', env), patch('streamlined_screener.archive.subprocess.run',
                    side_effect=[CompletedProcess([], 1), CalledProcessError(1, 'gh')]):
                self.assertFalse(publish_download(repo, '101'))
            self.assertNotIn('download_url', json.loads(index.read_text())[0])
            with patch.dict('os.environ', env), patch('streamlined_screener.archive.subprocess.run',
                    side_effect=[CompletedProcess([], 1), CompletedProcess([], 0)]):
                self.assertTrue(publish_download(repo, '101'))
            url = f'https://github.com/owner/repo/releases/download/screener-download-101/{filename}'
            self.assertIn(f'[Download Excel]({url})', page.read_text())
            self.assertEqual((folder / filename).read_bytes(), b'unchanged workbook')


if __name__ == '__main__':
    unittest.main()
