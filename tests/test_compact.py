"""Boundary, paging, unit and immutability contracts independent of live sources."""
import json
import ast
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from screener.compact import discovery_frame, export_frame, immutable_csv, paged_quotes, strict_view, validate_publication
from screener.profiles import validate_profile


class CompactContracts(unittest.TestCase):
    def setUp(self):
        self.profile = validate_profile(json.loads((Path(__file__).parents[1]/"config/compact.json").read_text())["universe"])
        self.row = {"Ticker": "TEST", "Data Date": "2026-10-13", "Country": "USA", "Listing Exchange": "NASDAQ",
                    "Market Cap": 100_000_000, "Shares Float": 7_500_000, "Price": 2.01,
                    "Average Volume": 100001, "Relative Volume": .7,
                    "Performance (Week)": -4.99, "Performance (Month)": .01}

    def test_required_boundary_rules(self):
        self.assertEqual(len(strict_view(pd.DataFrame([self.row]), self.profile, "2026-10-13")[0]), 1)
        for field, value in [("Price", 2), ("Average Volume", 100000), ("Performance (Week)", -5),
                             ("Performance (Month)", 0), ("Shares Float", None), ("Country", ""),
                             ("Country", "Canada"), ("Market Cap", 99_999_999), ("Listing Exchange", "AMEX")]:
            with self.subTest(field=field, value=value):
                row = {**self.row, field: value}
                self.assertTrue(strict_view(pd.DataFrame([row]), self.profile, "2026-10-13")[0].empty)

    def test_float_max_inclusive_and_approximate_rejected(self):
        self.assertEqual(len(strict_view(pd.DataFrame([{**self.row, "Shares Float": 140_000_000}]), self.profile, "2026-10-13")[0]), 1)
        self.assertTrue(strict_view(pd.DataFrame([{**self.row, "Float Is Approximate": True}]), self.profile, "2026-10-13")[0].empty)

    def test_wrong_session_and_duplicates_fail(self):
        with self.assertRaises(ValueError):
            strict_view(pd.DataFrame([self.row]), self.profile, "2026-10-12")
        with self.assertRaises(ValueError):
            strict_view(pd.DataFrame([self.row, self.row]), self.profile, "2026-10-13")

    def test_reference_units_and_incompatible_estimate_blank(self):
        f = pd.DataFrame([{**self.row, "Sales": 500_000_000, "Short Interest": 2_000_000,
                           "Revenue Surprise %": 1.25, "Insider Transactions % Est": 2,
                           "All-Time High": 99, "20-Day Simple Moving Average": -2.5}])
        ref = {"columns": ["No.", "Ticker", "Market Cap", "Shares Float", "Sales", "Average Volume", "Short Interest",
                           "Revenue Surprise", "Insider Transactions", "All-Time High", "20-Day Simple Moving Average"],
               "percent_columns": ["Revenue Surprise", "Insider Transactions", "All-Time High", "20-Day Simple Moving Average"]}
        out = export_frame(f, ref).iloc[0]
        self.assertEqual(out["Market Cap"], 100)
        self.assertEqual(out["Shares Float"], 7.5)
        self.assertAlmostEqual(out["Average Volume"], 100.001)
        self.assertEqual(out["Short Interest"], 2)
        self.assertEqual(out["Revenue Surprise"], "1.25%")
        self.assertEqual(out["20-Day Simple Moving Average"], "-2.50%")
        self.assertEqual(out["Insider Transactions"], "")
        self.assertEqual(out["All-Time High"], "")

    def test_immutable_duplicate_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"x.csv"
            self.assertTrue(immutable_csv(p, pd.DataFrame([self.row])))
            self.assertFalse(immutable_csv(p, pd.DataFrame([self.row])))
            with self.assertRaises(ValueError):
                immutable_csv(p, pd.DataFrame([{**self.row, "Price": 10}]))

    def test_exhaust_pagination_without_stock_cap(self):
        with tempfile.TemporaryDirectory() as d:
            def screen(q, offset, **kw):
                return {"total": 501, "quotes": [{"symbol": f"T{i}"} for i in range(offset, min(offset+250, 501))]}
            self.assertEqual(len(paged_quotes(screen, None, Path(d)/"checkpoint.json")), 501)

    def test_bad_discovery_does_not_fall_back_to_all_listings(self):
        for reply in ({}, {"total": 10, "quotes": []}, {"total": 2, "quotes": [{"symbol": "A"}, {"symbol": "A"}]}):
            with tempfile.TemporaryDirectory() as d, self.assertRaises(RuntimeError):
                paged_quotes(lambda *a, **kw: reply, None, Path(d)/"x.json")

    def test_discovery_session_required(self):
        with self.assertRaises(ValueError):
            discovery_frame({"status": "COMPLETE", "session": "2026-10-12"}, "2026-10-13")

    def test_news_text_with_percent_sign_preserved(self):
        ref = json.loads((Path(__file__).parents[1]/"docs/reference/finviz_reference.json").read_text())
        f = pd.DataFrame([{**self.row, "News Title": "Revenue grew 20%", "Daily Digest": "Sales up 20%"}])
        out = export_frame(f, ref).iloc[0]
        self.assertEqual(out["News Title"], "Revenue grew 20%")
        self.assertEqual(out["Daily Digest"], "Sales up 20%")

    def test_truncated_csv_never_reused(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p/"health.json").write_text(json.dumps({"csv_sha256": "wrong", "row_count": 1, "requested_columns": 2}))
            (p/"screener.csv").write_text("Ticker,Price\nTES")
            with self.assertRaises(ValueError):
                validate_publication(p)

    def test_legacy_extracted_price_branch_keeps_archive_capture(self):
        source = Path(__file__).parents[1]/"collectors/smcolab_extended.py"
        tree = ast.parse(source.read_text())
        branch = next(n for n in tree.body if isinstance(n, ast.If) and isinstance(n.test, ast.Name)
                      and n.test.id == "ARCHIVE_CAPTURE" and "_current_price_mask" in ast.unparse(n))
        from screener.profiles import load_settings, evaluate_filters
        settings = load_settings(Path(__file__).parents[1]/"config/system.json")
        frame = pd.DataFrame([{**self.row, "Yahoo Ticker": "TEST"}])
        captured = []
        with tempfile.TemporaryDirectory() as d:
            ns = {"ARCHIVE_CAPTURE": True, "CURRENT_PROFILE": settings["profiles"]["current"],
                  "COLLECTION_SETTINGS": settings, "evaluate_filters": evaluate_filters,
                  "technical_df": frame, "universe_df": pd.DataFrame({"Yahoo Ticker": ["TEST"], "Current Prefilter Match": [True]}),
                  "begin_capture": lambda *a: captured.append(a[4].copy()) or {},
                  "os": __import__("os"), "RESULTS_DIR": Path(d), "TARGET_DATE_STR": "2026-10-13",
                  "history_by_symbol": {}, "price_source_map": {}, "universe_source": "offline"}
            exec(compile(ast.Module(body=[branch], type_ignores=[]), "actual legacy price branch", "exec"), ns)
            self.assertEqual(len(captured), 1)
            self.assertEqual(ns["price_filtered"]["Ticker"].tolist(), ["TEST"])


if __name__ == "__main__":
    unittest.main()
