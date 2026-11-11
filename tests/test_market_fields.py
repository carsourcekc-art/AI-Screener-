import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collectors"))

import unittest
from datetime import datetime, timezone
from market_fields import summarize_sip_after_hours


class TestAfterHours(unittest.TestCase):
    def test_display_volume_excludes_closing_auction_and_keeps_extended_trades(self):
        def row(time, price, size, conditions):
            return {"t": f"2026-09-30T{time}Z", "p": price, "s": size, "c": conditions}

        rows = [
            row("20:00:00", 10, 1000, ["@", "6", "X"]),
            row("20:00:01", 10, 1000, ["@", "M"]),
            row("20:01:00", 11, 100, ["@", "T"]),
            row("20:02:00", 50, 5, ["@", "T", "I"]),
            row("20:03:00", 70, 30, ["@", "T", "P"]),
            row("20:04:00", 80, 50, ["@", "U"]),
            row("19:59:59", 9, 900, ["@"]),
            row("00:00:00", 20, 900, ["@", "T"]),
        ]
        result = summarize_sip_after_hours(
            rows,
            datetime(2026, 9, 30, 20, tzinfo=timezone.utc),
            datetime(2026, 10, 1, tzinfo=timezone.utc),
            10,
            True,
        )
        self.assertEqual(result["close"], 50)
        self.assertEqual(result["volume"], 185)
        self.assertEqual(result["extended_volume"], 185)
        self.assertEqual(result["closing_auction_volume"], 1000)
        self.assertIn("excluding-auction", result["definition"])
        self.assertAlmostEqual(result["change_pct"], 400)

    def test_incomplete_pagination_never_looks_complete(self):
        result = summarize_sip_after_hours(
            [],
            datetime(2026, 9, 30, 20, tzinfo=timezone.utc),
            datetime(2026, 10, 1, tzinfo=timezone.utc),
            10,
            False,
        )
        self.assertIsNone(result["volume"])
        self.assertEqual(result["status"], "INCOMPLETE_PAGINATION")

    def test_no_real_extended_price_not_carried_forward(self):
        result = summarize_sip_after_hours(
            [],
            datetime(2026, 9, 30, 20, tzinfo=timezone.utc),
            datetime(2026, 10, 1, tzinfo=timezone.utc),
            10,
            True,
        )
        self.assertIsNone(result["close"])
        self.assertEqual(result["volume"], 0)


if __name__ == "__main__":
    unittest.main()
