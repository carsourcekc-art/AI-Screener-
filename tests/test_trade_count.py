import sys
from datetime import date, datetime, timezone
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "collectors"))
from field_enrichment import TestedEnrichment, summarize_trade_count


class TradeCountTests(unittest.TestCase):
    def test_uses_only_completed_target_day_bar(self):
        bars = [
            {"t": "2026-10-01T04:00:00Z", "n": 100},
            {"t": "2026-10-02T04:00:00Z", "n": 2500},
            {"t": "2026-10-03T04:00:00Z", "n": 9000},
        ]
        result = summarize_trade_count(
            bars, date(2026, 10, 2), datetime(2026, 10, 3, tzinfo=timezone.utc)
        )
        self.assertEqual(result["value"], 2500)

    def test_missing_count_is_not_invented(self):
        self.assertIsNone(summarize_trade_count(
            [{"t": "2026-10-02T04:00:00Z"}],
            date(2026, 10, 2),
            datetime(2026, 10, 3, tzinfo=timezone.utc),
        ))

    def test_trade_field_works_without_finra_short_data(self):
        with tempfile.TemporaryDirectory() as temp:
            client = TestedEnrichment(
                date(2026, 10, 2),
                datetime(2026, 10, 3, tzinfo=timezone.utc),
                temp,
                temp,
            )
            frame = pd.DataFrame([{"Ticker": "TEST", "Trades": np.nan}])
            client.apply_trades(frame, {
                "TEST": {
                    "trade_count": 2500,
                    "source": "Alpaca historical SIP daily bars",
                    "source_asof": "2026-10-02",
                    "fetched_at": "2026-10-03T00:00:00+00:00",
                }
            })
            self.assertEqual(frame.loc[0, "Trades"], 2500)
            self.assertEqual(frame.loc[0, "Trades Source"],
                             "Alpaca SIP daily bar trade count")
            self.assertEqual(
                client.fields["TEST"]["Trades"]["definition_version"],
                "alpaca_sip_daily_bar_trade_count_v1",
            )


if __name__ == "__main__":
    unittest.main()
