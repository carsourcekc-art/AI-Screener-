"""Financial evidence date precision and rejection attribution regressions."""
import unittest
from copy import deepcopy

from screener.chatgpt_supplement import apply_reviewed, dated_bounds

class DatedEvidenceTests(unittest.TestCase):
    def data(self):
        return {"cutoff": "2026-10-19T23:59:59-04:00",
                "news_window_start": "2026-10-15T23:59:59-04:00",
                "items": [{"ticker": "AAA", "kind": "field_value",
                    "field": "LT Debt/Equity", "unit": "ratio",
                    "url": "https://issuer.example/results", "source_kind": "issuer",
                    "issuer_evidence": "AAA issuer", "publication_evidence": "August 4",
                    "publication_precision": "date", "published_date": "2026-08-04",
                    "reviewed": True, "reviewed_by": "test",
                    "checked_at_utc": "2026-10-20T10:00:00Z",
                    "as_of": "2026-06-30", "period_end": "2026-06-30",
                    "basis": "Same period and currency", "definition_reference": "accepted method",
                    "currency": "USD", "inputs": {"long_term_debt": 5, "stockholders_equity": -10}}]}

    def test_date_only_financial_as_of_is_preserved(self):
        rows, report = apply_reviewed([{"Ticker": "AAA"}], self.data())
        self.assertEqual(rows[0]["LT Debt/Equity"], -.5)
        self.assertEqual(rows[0]["LT Debt/Equity ChatGPT As Of"], "2026-06-30")
        self.assertFalse(report["rejected"])

    def test_cutoff_day_with_incomplete_time_is_rejected(self):
        data = self.data()
        data["cutoff"] = "2026-10-19T12:00:00-04:00"
        data["items"][0]["as_of"] = "2026-10-19"
        rows, report = apply_reviewed([{"Ticker": "AAA"}], data)
        self.assertNotIn("LT Debt/Equity", rows[0])
        self.assertEqual(report["rejected"][0]["field"], "LT Debt/Equity")
        self.assertEqual(report["rejected"][0]["item_index"], 0)

    def test_date_consensus_before_release_is_valid_but_same_day_is_ambiguous(self):
        data = self.data()
        item = data["items"][0]
        item.update(field="Revenue Surprise %", unit="percentage_points",
                    published_date="2026-10-19", as_of="2026-09-30",
                    period_end="2026-09-30", consensus_url="https://issuer.example/estimate",
                    consensus_as_of="2026-10-17",
                    inputs={"actual_revenue": 100, "consensus_revenue": 80})
        rows, report = apply_reviewed([{"Ticker": "AAA"}], data)
        self.assertEqual(rows[0]["Revenue Surprise %"], 25)
        item["consensus_as_of"] = "2026-10-19"
        rows, report = apply_reviewed([{"Ticker": "AAA"}], data)
        self.assertEqual(len(report["rejected"]), 1)

    def test_missing_timezone_in_datetime_stays_invalid(self):
        with self.assertRaises(ValueError):
            dated_bounds("2026-06-30T10:00:00")

if __name__ == "__main__":
    unittest.main()
