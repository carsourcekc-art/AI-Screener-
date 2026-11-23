import json
import tempfile
import unittest
from pathlib import Path

from streamlined_screener.archive import archive_run


class ArchiveTests(unittest.TestCase):
    def test_names_settings_same_day_and_idempotency(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'output' / 'run'
            source.mkdir(parents=True)
            (source / 'status.json').write_text(json.dumps({'started_at': '2026-11-03T04:00:00+00:00', 'status': 'PARTIAL', 'settings': {'finviz_filters': 'cap_mid'}}))
            for name in ('finviz.csv', 'micro.csv', 'small.csv', 'mid.csv'):
                (source / name).write_text('Ticker\nTEST\n')
            repo = root / 'repo'
            repo.mkdir()
            self.assertEqual(archive_run(root / 'output', repo, '101'), '110226')
            self.assertEqual(archive_run(root / 'output', repo, '101'), '110226')
            self.assertEqual(archive_run(root / 'output', repo, '102'), '1102262')
            self.assertEqual(archive_run(root / 'output', repo, '103'), '1102263')
            saved = repo / 'screener_results'
            self.assertTrue((saved / '110226gitwiz.csv').exists())
            self.assertTrue((saved / '1102262gitwiz.csv').exists())
            info = json.loads((saved / '110226settings.json').read_text())
            self.assertEqual(info['settings']['finviz_filters'], 'cap_mid')
            self.assertEqual(info['status'], 'PARTIAL')

    def test_does_not_archive_without_results(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); source = root / 'output' / 'run'; source.mkdir(parents=True)
            (source / 'status.json').write_text(json.dumps({'started_at': '2026-11-02T12:00:00+00:00'}))
            with self.assertRaises(ValueError):
                archive_run(root / 'output', root / 'repo', '1')


if __name__ == '__main__':
    unittest.main()
