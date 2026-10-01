import io
import json
import unittest
from datetime import datetime
from trial import NY, fetch, pct, validate, window
from extended_probe import completed_price_asof


def bar(time, close=10):
    return dict(t=time, o=close, h=close, l=close, c=close, v=100, n=3)


class TrialTest(unittest.TestCase):
    def test_asof_rejects_partial_future_minute(self):
        cutoff = datetime(2026, 9, 29, 15, 31, 58, tzinfo=NY)
        rows = [bar('2026-09-29T19:30:00Z', 10), bar('2026-09-29T19:31:00Z', 50)]
        self.assertEqual(completed_price_asof(rows, cutoff)['c'], 10)

    def test_session_boundary_excludes_closing_minute(self):
        start = datetime(2026, 9, 29, 9, 30, tzinfo=NY)
        end = start.replace(hour=16, minute=0)
        rows = [bar('2026-09-29T19:59:00Z'), bar('2026-09-29T20:00:00Z')]
        self.assertEqual(len(window(rows, start, end)), 1)

    def test_four_hour_baseline_is_exact(self):
        noon = datetime(2026, 9, 29, 12, tzinfo=NY)
        from datetime import timedelta
        rows = [bar('2026-09-29T15:58:00Z'), bar('2026-09-29T15:59:00Z', 12), bar('2026-09-29T16:00:00Z')]
        found = window(rows, noon - timedelta(minutes=1), noon)
        self.assertEqual(found[0]['c'], 12)
        self.assertAlmostEqual(pct(15, 12), 25)

    def test_pagination_and_duplicate_detection(self):
        responses = iter([dict(bars={'LTRX': [bar('2026-09-29T14:00:00Z')]}, next_page_token='second'),
                          dict(bars={'FEIM': [bar('2026-09-29T14:00:00Z')]}, next_page_token=None)])
        urls = []
        def opener(request, timeout):
            urls.append(request.full_url)
            return io.StringIO(json.dumps(next(responses)))
        result = fetch({'symbols': 'LTRX,FEIM,SAIC', 'feed': 'sip'}, {}, opener)
        self.assertEqual(len(result['FEIM']), 1)
        self.assertIn('page_token=second', urls[1])
        with self.assertRaises(ValueError):
            validate([bar('2026-09-29T14:00:00Z')] * 2)

    def test_repeated_token_fails(self):
        def opener(request, timeout):
            return io.StringIO(json.dumps(dict(bars={}, next_page_token='repeat')))
        with self.assertRaisesRegex(ValueError, 'Repeated pagination'):
            fetch({'feed': 'sip'}, {}, opener)


if __name__ == '__main__':
    unittest.main()
