"""Keep a full paced research cohort inside the fundamentals watchdog."""

import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from screener.research_runtime import fundamental_stage_limits


class FundamentalStageLimitsTests(unittest.TestCase):
    def test_full_cohort_has_request_and_drain_time(self):
        watchdog, request_gate = fundamental_stage_limits(500)
        self.assertGreaterEqual(request_gate, 500)
        self.assertGreaterEqual(watchdog - request_gate, 180)

    def test_small_cohort_keeps_existing_budget(self):
        self.assertEqual(fundamental_stage_limits(100), (480, 420))
        self.assertEqual(fundamental_stage_limits(200), (720, 600))

    def test_invalid_count_is_rejected(self):
        for count in (-1, True, 500.0):
            with self.subTest(count=count), self.assertRaises(ValueError):
                fundamental_stage_limits(count)


if __name__ == "__main__":
    unittest.main()
