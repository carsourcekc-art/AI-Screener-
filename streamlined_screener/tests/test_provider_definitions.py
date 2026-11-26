import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from streamlined_screener.intraday import calculate, calculate_sip

NY = ZoneInfo('America/New_York')


class ProviderDefinitionTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 11, 25, 9, 30, tzinfo=NY)
        self.end = self.start.replace(hour=16, minute=0)
        self.context = {'day': '2026-11-25', 'start': int(self.start.timestamp()),
                        'end': int(self.end.timestamp())}
        self.asof = self.end + timedelta(hours=5)
        self.bars = [{'t': (self.start + timedelta(minutes=5*i)).isoformat(),
                      'c': 100 + i, 'v': 10} for i in range(78)]
        self.bars.append({'t': (self.end + timedelta(minutes=5)).isoformat(), 'c': 180, 'v': 20})

    def test_mismatched_reference_date_uses_exact_session_bar(self):
        result = calculate_sip(self.bars, self.context, self.asof, 999,
                               official_close_session_date='2026-11-26')
        self.assertEqual(result['Regular Session Close Reference'], 177)
        self.assertEqual(result['Regular Session Close Source'], 'LAST_COMPLETED_REGULAR_FIVE_MINUTE_BAR')
        self.assertAlmostEqual(result['After-Hours Change'], (180 / 177 - 1) * 100)

    def test_verified_reference_date_keeps_supplied_quote(self):
        result = calculate_sip(self.bars, self.context, self.asof, 178,
                               official_close_session_date='2026-11-25')
        self.assertEqual(result['Regular Session Close Reference'], 178)
        self.assertEqual(result['Regular Session Close Source'], 'FINVIZ_SAME_SESSION_QUOTE_AFTER_CLOSE')

    def test_missing_exact_closing_bar_cannot_use_other_session_quote(self):
        result = calculate_sip([b for b in self.bars if b['c'] != 177], self.context,
                               self.asof, 999, official_close_session_date=None)
        self.assertIsNone(result['After-Hours Change'])
        self.assertEqual(result['After-Hours Close'], 180)

    def test_unfinished_session_cannot_use_closing_quote(self):
        result = calculate_sip(self.bars, self.context, self.start + timedelta(hours=5),
                               999, official_close_session_date='2026-11-25')
        self.assertIsNone(result['Regular Session Close Reference'])

    def test_yahoo_rejects_other_day_reference(self):
        stamps = [int(datetime.fromisoformat(b['t']).timestamp()) for b in self.bars]
        chart = {'chart': {'result': [{'timestamp': stamps, 'meta': {'currentTradingPeriod':
                 {'regular': {'start': self.context['start'], 'end': self.context['end']}}},
                 'indicators': {'quote': [{'close': [b['c'] for b in self.bars],
                                          'volume': [b['v'] for b in self.bars]}]}}]}}
        result = calculate(chart, self.asof, 999, official_close_session_date=None)
        self.assertEqual(result['Regular Session Close Reference'], 177)
        self.assertAlmostEqual(result['After-Hours Change'], (180 / 177 - 1) * 100)

    def test_yahoo_without_a_complete_regular_bar_returns_gaps(self):
        stamp = self.context['start']
        chart = {'chart': {'result': [{'timestamp': [stamp], 'meta': {'currentTradingPeriod':
                 {'regular': {'start': stamp, 'end': stamp + 60}}},
                 'indicators': {'quote': [{'close': [100], 'volume': [10]}]}}]}}
        result = calculate(chart, self.asof, 999, official_close_session_date=None)
        self.assertIsNone(result['Performance (4 Hours)'])
        self.assertEqual(result['Yahoo Status'], 'NO_COMPLETED_REGULAR_BARS')


if __name__ == '__main__':
    unittest.main()
