import ast
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'collectors'))
from sec_fields import sec_quick_ratio, extract_share_classes, apply_sec_quick_ratios
from field_enrichment import TestedEnrichment

SAMPLES = json.loads((ROOT / 'tests/fixtures/sec_quick_samples.json').read_text())


class SECChecks(unittest.TestCase):
    def test_thirteen_source_backed_ratios(self):
        self.assertEqual(len(SAMPLES), 13)
        for ticker, sample in SAMPLES.items():
            with self.subTest(ticker=ticker):
                value = sec_quick_ratio(sample['payload'], '2026-09-30')['value']
                self.assertLessEqual(abs(value / sample['benchmark'] - 1), .05)

    def test_missing_stale_and_future_facts(self):
        missing = json.loads((ROOT / 'tests/fixtures/sec_missing_samples.json').read_text())
        self.assertEqual(sec_quick_ratio(missing['SAIC'], '2026-09-30')['status'], 'PERIOD_OR_FILING_MISMATCH')
        self.assertEqual(sec_quick_ratio({}, '2026-09-30')['status'], 'MISSING_COMPONENT')
        sample = copy.deepcopy(SAMPLES['WTTR']['payload'])
        for tag in sample['facts']['us-gaap'].values():
            tag['units']['USD'][0]['filed'] = '2099-01-01'
        self.assertNotIn('value', sec_quick_ratio(sample, '2026-09-30'))
        self.assertNotIn('value', sec_quick_ratio(SAMPLES['WTTR']['payload'], '2027-09-30'))

    def test_invalid_denominator(self):
        sample = copy.deepcopy(SAMPLES['WTTR']['payload'])
        sample['facts']['us-gaap']['LiabilitiesCurrent']['units']['USD'][0]['val'] = 0
        self.assertNotIn('value', sec_quick_ratio(sample, '2026-09-30'))

    def test_class_extraction_and_no_future_classes(self):
        samples = json.loads((ROOT / 'tests/fixtures/sec_share_samples.json').read_text())
        for ticker, expected in [('WTTR', [9537941, 128942892]), ('CRCT', [54662100, 154782316])]:
            classes = extract_share_classes(samples[ticker], '2026-09-30')['classes']
            self.assertEqual(sorted(r['shares'] for r in classes), expected)
            self.assertTrue(all(r['members'] for r in classes))
            self.assertFalse(extract_share_classes(samples[ticker], '1900-01-01')['classes'])

    def test_integration_and_evidence(self):
        sample = SAMPLES['WTTR']
        evidence = {'candidate': sec_quick_ratio(sample['payload'], '2026-09-30'), 'metadata': sample['metadata']}
        frame = pd.DataFrame([
            {'Ticker': 'WTTR', 'Quick Ratio': sample['previous'], 'SEC Quick Ratio Evidence': evidence, 'Sector': 'Industrials'},
            {'Ticker': 'MISSING', 'Quick Ratio': 2.1, 'SEC Quick Ratio Evidence': {'candidate': {'status': 'MISSING_COMPONENT'}}},
            {'Ticker': 'BANK', 'Quick Ratio': 2.2, 'SEC Quick Ratio Evidence': evidence, 'Sector': 'Financial Services'}])
        with tempfile.TemporaryDirectory() as path:
            client = TestedEnrichment('2026-09-30', '2026-10-01T03:53:00-04:00', path, path)
            frame = apply_sec_quick_ratios(frame, client)
            self.assertAlmostEqual(frame.loc[0, 'Quick Ratio'], 1.404399819)
            self.assertEqual(list(frame.loc[1:, 'Quick Ratio']), [2.1, 2.2])
            record = client.fields['WTTR']['Quick Ratio']
            self.assertEqual(record['previous_value'], sample['previous'])
            self.assertTrue(record['conflict'])
            self.assertEqual(record['components'], evidence['candidate']['components'])
            client.finalize(frame)
            self.assertTrue((client.out / 'field_provenance.json').exists())

    def test_collector_fetch_path_includes_tested_candidate(self):
        # Run the real collector function without bootstrapping its universe.
        import datetime
        import numpy as np
        import types
        tree = ast.parse((ROOT / 'collectors/smcolab_extended.py').read_text())
        names = {'_sec_fact_date', '_sec_period_days', 'sec_ttm_sales', 'latest_sec_fact', 'fetch_sec_bundle'}
        module = ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names], type_ignores=[])
        class Response:
            def __init__(self, ok): self.ok = ok
            def json(self): return SAMPLES['WTTR']['payload']
        requests = types.SimpleNamespace(get=lambda url, **kwargs: Response('companyfacts' in url))
        env = {'np': np, 'pd': pd, '_sec_dt': datetime, 'TARGET_DATE': pd.Timestamp('2026-09-30'),
               'SEC_HEADERS': {}, 'SEC_TICKER_MAP': {'WTTR': {'SEC CIK': 1693256, 'SEC Company': 'Select Water'}},
               'output_symbol': lambda x: x, 'safe_number': lambda x: pd.to_numeric(x, errors='coerce'),
               'requests': requests, 'time': types.SimpleNamespace(sleep=lambda *args: None),
               'utc_now_iso': lambda: '2026-10-03T07:49:00Z'}
        exec(compile(module, '<actual SEC fetch>', 'exec'), env)
        result = env['fetch_sec_bundle']('WTTR')
        self.assertAlmostEqual(result['SEC Quick Ratio Evidence']['candidate']['value'], 1.404399819)
        self.assertIsNone(env['fetch_sec_bundle']('WTTR', need_facts=False)['SEC Quick Ratio Evidence'])


if __name__ == '__main__':
    unittest.main()
