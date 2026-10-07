"""Focused offline tests for the production Yahoo 5-minute 4-hour helper."""
import ast
import pathlib
import unittest
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
TREE = ast.parse((ROOT / "collectors/smcolab_extended.py").read_text())
NODE = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == "performance_4_hours_from_bars")
NS = {"pd": pd, "np": np}
exec(compile(ast.Module(body=[NODE], type_ignores=[]), "<production helper>", "exec"), NS)
calculate = NS["performance_4_hours_from_bars"]
ET = "America/New_York"

def bars(rows):
    index = pd.DatetimeIndex([timestamp for timestamp, _ in rows]).tz_localize(ET)
    return pd.DataFrame({"Close": [price for _, price in rows]}, index=index)

class PerformanceFourHoursTests(unittest.TestCase):
    def test_exact_four_hour_baseline(self):
        result = calculate(bars([("2026-10-07 11:55", 100), ("2026-10-07 15:55", 110)]), "2026-10-07")
        self.assertEqual(result["status"], "OK")
        self.assertAlmostEqual(result["value"], 10.0)
        self.assertEqual(result["endpoint_timestamp"], "2026-10-07T16:00:00-04:00")
        self.assertEqual(result["baseline_timestamp"], "2026-10-07T12:00:00-04:00")
        self.assertIn("no more than 5 minutes stale", result["source"])

    def test_five_minute_boundary_and_stale_baseline(self):
        accepted = calculate(bars([("2026-10-07 11:50", 100), ("2026-10-07 15:55", 110)]), "2026-10-07")
        stale = calculate(bars([("2026-10-07 11:49", 100), ("2026-10-07 15:55", 110)]), "2026-10-07")
        self.assertEqual(accepted["status"], "OK")
        self.assertEqual(stale["status"], "BASELINE_TOO_OLD")
        self.assertTrue(np.isnan(stale["value"]))
        self.assertEqual(stale["baseline_timestamp"], "2026-10-07T11:54:00-04:00")

    def test_missing_baseline_and_insufficient_session_history(self):
        missing = calculate(bars([("2026-10-07 12:00", 100), ("2026-10-07 15:55", 110)]), "2026-10-07")
        short = calculate(bars([("2026-10-07 07:00", 90), ("2026-10-07 09:30", 100), ("2026-10-07 10:55", 110)]), "2026-10-07")
        self.assertEqual(missing["status"], "BASELINE_NOT_FOUND")
        self.assertEqual(short["status"], "BASELINE_NOT_FOUND")
        self.assertTrue(np.isnan(missing["value"]))
        self.assertTrue(np.isnan(short["value"]))

    def test_nonpositive_baseline_and_endpoint(self):
        no_baseline = calculate(bars([("2026-10-07 11:55", 0), ("2026-10-07 15:55", 110)]), "2026-10-07")
        bad_endpoint = calculate(bars([("2026-10-07 11:55", 100), ("2026-10-07 15:55", 0)]), "2026-10-07")
        self.assertEqual(no_baseline["status"], "BASELINE_NOT_FOUND")
        self.assertEqual(bad_endpoint["status"], "ENDPOINT_PRICE_INVALID")
        self.assertTrue(np.isnan(no_baseline["value"]))
        self.assertTrue(np.isnan(bad_endpoint["value"]))

    def test_snapshot_asof_excludes_future_bars(self):
        result = calculate(bars([("2026-10-07 11:50", 100), ("2026-10-07 15:50", 110), ("2026-10-07 15:55", 250), ("2026-10-07 16:00", 400), ("2026-10-08 09:30", 500)]), "2026-10-07", "2026-10-07T15:55:00-04:00")
        self.assertEqual(result["status"], "OK")
        self.assertAlmostEqual(result["value"], 10.0)
        self.assertEqual(result["endpoint_timestamp"], "2026-10-07T15:55:00-04:00")
        self.assertEqual(result["baseline_timestamp"], "2026-10-07T11:55:00-04:00")
 
    def test_bar_labeled_1600_is_excluded(self):
        result = calculate(
            bars([("2026-10-07 11:55", 100), ("2026-10-07 15:55", 110),
                  ("2026-10-07 16:00", 250)]),
            "2026-10-07",
        )
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["endpoint_timestamp"], "2026-10-07T16:00:00-04:00")
        self.assertEqual(result["baseline_timestamp"], "2026-10-07T12:00:00-04:00")
        self.assertIn("target-date NYSE calendar session", result["source"])

    def test_1555_bar_is_excluded_until_its_close(self):
        result = calculate(
            bars([("2026-10-07 11:50", 100), ("2026-10-07 15:50", 105),
                  ("2026-10-07 15:55", 110)]),
            "2026-10-07",
            "2026-10-07T15:58:00-04:00",
        )
        self.assertEqual(result["status"], "OK")
        self.assertAlmostEqual(result["value"], 5.0)
        self.assertEqual(result["endpoint_timestamp"], "2026-10-07T15:55:00-04:00")
        self.assertEqual(result["baseline_timestamp"], "2026-10-07T11:55:00-04:00")

    def test_nonfinite_endpoint_and_baseline_are_rejected(self):
        infinite_baseline = calculate(
            bars([("2026-10-07 11:55", np.inf), ("2026-10-07 15:55", 110)]),
            "2026-10-07",
        )
        infinite_endpoint = calculate(
            bars([("2026-10-07 11:55", 100), ("2026-10-07 15:55", np.inf)]),
            "2026-10-07",
        )
        self.assertEqual(infinite_baseline["status"], "BASELINE_NOT_FOUND")
        self.assertEqual(infinite_endpoint["status"], "ENDPOINT_PRICE_INVALID")

    def test_early_close_uses_target_session_calendar_boundary(self):
        result = calculate(
            bars([("2026-11-27 08:55", 90), ("2026-11-27 12:55", 100),
                  ("2026-11-27 13:00", 250)]),
            "2026-11-27",
            None,
            "09:30",
            "13:00",
        )
        self.assertEqual(result["status"], "BASELINE_NOT_FOUND")
        self.assertEqual(result["endpoint_timestamp"], "2026-11-27T13:00:00-05:00")

if __name__ == "__main__":
    unittest.main()
