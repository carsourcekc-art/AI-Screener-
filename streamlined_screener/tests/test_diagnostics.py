import tempfile
import unittest
from pathlib import Path
from openpyxl import load_workbook

from streamlined_screener.diagnostics import completion_status, source_issues, issue_summary
from streamlined_screener.output import save, readable_settings
from streamlined_screener.run import finviz_close_session_date


class DiagnosticsTests(unittest.TestCase):
    def test_regular_close_reference_requires_same_completed_session(self):
        context = {'day': '2026-11-25', 'end': 1795640400}
        self.assertEqual(finviz_close_session_date({'Finviz Observed At': '2026-11-25T22:00:00Z'}, context), '2026-11-25')
        for stamp in ('2026-11-26T08:00:00Z', '2026-11-25T20:00:00Z', '2026-11-25T22:00:00', 'bad'):
            self.assertIsNone(finviz_close_session_date({'Finviz Observed At': stamp}, context))
        self.assertIsNone(finviz_close_session_date({}, context))

    def test_source_stops_are_partial_but_missing_values_are_not(self):
        self.assertEqual(completion_status(True, {'source_stops': {'Yahoo': 'URLError'}}), 'PARTIAL')
        self.assertEqual(completion_status(True, {'field_coverage': {'Trades': 0}}), 'COMPLETE_WITH_GAPS')
        self.assertEqual(completion_status(False, {}), 'FAILED')
        self.assertEqual(completion_status(True, {'errors': [{'source': 'Alpaca', 'reason': 'Recovered HTTP 500'}]}), 'COMPLETE_WITH_GAPS')

    def test_summary_retains_stops_errors_rejections_and_coverage(self):
        status = {'status': 'PARTIAL', 'counts': {'finviz': 10},
                  'field_coverage': {'Price': 10, 'Performance (4 Hours)': 9, 'Trades': 10,
                                     'After-Hours Close': 5, 'After-Hours Change': 5,
                                     'After-Hours Volume': 5, 'News Title': 7},
                  'source_stops': {'Yahoo': 'URLError'},
                  'errors': [{'source': 'Yahoo', 'reason': 'URLError'}] * 3,
                  'rejected_symbols': [{'ticker': 'BAD', 'reason': 'invalid symbol'}],
                  'market_report_errors': [{'source': 'Finviz Groups', 'error': 'Bad table'}]}
        issues = source_issues(status)
        self.assertEqual(sum(i['reason'] == 'URLError' for i in issues), 1)
        self.assertTrue(any(i['kind'] == 'REJECTED_SYMBOL' for i in issues))
        text = issue_summary(status)
        for phrase in ('Partial', 'Stopped sources: Yahoo', 'Alpaca', 'Finviz Groups', 'News Title: 7 of 10'):
            self.assertIn(phrase, text)

    def test_workbook_contains_client_errors_and_target_session(self):
        status = {'started_at': '2026-11-26T08:00:00+00:00', 'status': 'PARTIAL',
                  'settings': {}, 'data_cutoff_at': '2026-11-26T07:44:00+00:00',
                  'session_context': {'day': '2026-11-25'},
                  'source_stops': {'Yahoo': 'URLError'},
                  'errors': [{'source': 'Yahoo', 'reason': 'URLError'}],
                  'rejected_symbols': [{'ticker': 'BAD', 'reason': 'invalid symbol'}]}
        with tempfile.TemporaryDirectory() as tmp:
            save(Path(tmp), [], [{'Ticker': 'TEST', 'Price': 0, 'Trades': 'NA'}], status, final=True)
            self.assertEqual(status['field_coverage']['Price'], 1)
            self.assertEqual(status['field_coverage']['Trades'], 0)
            book = load_workbook(Path(tmp) / 'screener.xlsx', read_only=True)
            values = [str(value) for row in book['Coverage and Errors'].values for value in row if value is not None]
            self.assertIn('Source stopped: URLError', values)
            self.assertIn('Rejected symbol BAD: invalid symbol', values)
            settings = dict(readable_settings(status))
            self.assertEqual(settings['Target trading session'], '2026-11-25')
            self.assertEqual(settings['Collection cutoff'], status['data_cutoff_at'])
            self.assertIn('Trades definition', settings)
            book.close()


if __name__ == '__main__':
    unittest.main()
