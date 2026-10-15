"""Boundary, paging, unit and immutability contracts independent of live sources."""
import json
import ast
import importlib.util
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from screener.compact import build_first_pass_query, discovery_frame, deterministic_candidate_sample, export_frame, immutable_csv, paged_quotes, consistent_quotes, strict_view, validate_publication, preserve_deferred_details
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

    def test_one_row_count_change_and_single_overlap_are_recorded_and_accepted(self):
        replies = iter([
            {"total": 251, "quotes": [{"symbol": f"T{i}"} for i in range(250)]},
            {"total": 252, "quotes": [{"symbol": "T249"}, {"symbol": "T250"}]},
        ])
        with tempfile.TemporaryDirectory() as d:
            checkpoint = Path(d)/"checkpoint.json"
            rows = paged_quotes(lambda *a, **kw: next(replies), None, checkpoint)
            report = json.loads(checkpoint.read_text())
        self.assertEqual(len(rows), 251)
        self.assertEqual(report["status"], "COMPLETE")
        self.assertTrue(report["one_row_drift"])
        self.assertEqual(report["duplicates_skipped"], 1)

    def test_candidate_test_sample_is_capped_and_repeatable(self):
        frame = pd.DataFrame({"Yahoo Ticker": [f"T{i}" for i in range(2626)], "Price": range(2626)})
        first = deterministic_candidate_sample(frame, 1200)
        again = deterministic_candidate_sample(frame.sample(frac=1, random_state=4), 1200)
        self.assertEqual(len(first), 1200)
        self.assertEqual(first["Yahoo Ticker"].tolist(), again["Yahoo Ticker"].tolist())

    def test_bad_discovery_does_not_fall_back_to_all_listings(self):
        for reply in ({}, {"total": 10, "quotes": []}, {"total": 2, "quotes": [{"symbol": "A"}, {"symbol": "A"}]}):
            with tempfile.TemporaryDirectory() as d, self.assertRaises(RuntimeError):
                paged_quotes(lambda *a, **kw: reply, None, Path(d)/"x.json")

    def test_changed_discovery_restarts_without_mixing_pages(self):
        offsets = []
        def screen(q, offset, **kw):
            offsets.append(offset)
            if len(offsets) == 1:
                return {"total": 251, "quotes": [{"symbol": f"OLD{i}"} for i in range(250)]}
            return {"total": 1, "quotes": [{"symbol":"NEW"}]}
        with tempfile.TemporaryDirectory() as d:
            rows = consistent_quotes(screen, None, Path(d)/"x.json")
        self.assertEqual(offsets, [0, 250, 0])
        self.assertEqual(rows, [{"symbol":"NEW"}])
        changing = iter([{"total":2,"quotes":[{"symbol":"A"}]}, {"total":3,"quotes":[{"symbol":"B"}]},
                         {"total":2,"quotes":[{"symbol":"A"}]}, {"total":3,"quotes":[{"symbol":"B"}]}])
        with tempfile.TemporaryDirectory() as d, self.assertRaises(RuntimeError):
            consistent_quotes(lambda *a, **kw: next(changing), None, Path(d)/"x.json")

    def test_discovery_session_required(self):
        with self.assertRaises(ValueError):
            discovery_frame({"status": "COMPLETE", "session": "2026-10-12"}, "2026-10-13")

    def test_discovery_query_uses_configured_first_pass_filters(self):
        class Query:
            def __init__(self, op, args):
                self.op, self.args = op, args
        profile = {"exchanges": ["NASDAQ", "NYSE"], "min_market_cap": 100_000_000,
                   "max_market_cap": 10_000_000_000, "min_price": 2.0, "min_average_volume": 100_000}
        query = build_first_pass_query(Query, profile)
        clauses = [(clause.op, clause.args[0], clause.args[1:]) for clause in query.args]
        self.assertIn(("gte", "intradaymarketcap", [100_000_000]), clauses)
        self.assertIn(("lte", "intradaymarketcap", [10_000_000_000]), clauses)
        self.assertIn(("gt", "intradayprice", [2.0]), clauses)
        self.assertIn(("gt", "avgdailyvol3m", [100_000]), clauses)
        exchange_clause = next(args[0] for op, field, args in clauses if field == "exchange")
        self.assertIn("NMS", exchange_clause)

    def test_news_text_with_percent_sign_preserved(self):
        ref = json.loads((Path(__file__).parents[1]/"docs/reference/finviz_reference.json").read_text())
        f = pd.DataFrame([{**self.row, "News Title": "Revenue grew 20%", "Daily Digest": "Sales up 20%"}])
        out = export_frame(f, ref).iloc[0]
        self.assertEqual(out["News Title"], "Revenue grew 20%")
        self.assertEqual(out["Daily Digest"], "Sales up 20%")

    def test_deferred_cache_keeps_dates_and_never_refreshes_expired_estimate(self):
        now = pd.Timestamp("2026-10-14T08:00:00Z")
        old = {"updated_at":"2026-10-13T08:00:00Z", "data":{"EPS Next Q":2.5,"EPS Surprise":0}}
        result = preserve_deferred_details({"Country":"USA"}, old, now)
        self.assertEqual(result["EPS Next Q"], 2.5)
        self.assertEqual(result["EPS Surprise"], 0)
        self.assertEqual(result["EPS Next Q Cached Retrieved At UTC"], old["updated_at"])
        old["updated_at"] = "2026-09-01T08:00:00Z"
        expired = preserve_deferred_details({"Country":"USA"}, old, now)
        self.assertNotIn("EPS Next Q", expired)
        self.assertEqual(expired["Previous EPS Next Q"], 2.5)
        self.assertIn("EXPIRED", expired["Deferred Yahoo Detail Cache"])
        refreshed_core = {"updated_at":"2026-10-22T08:00:00Z", "data":result}
        repeated = preserve_deferred_details({"Country":"USA"},refreshed_core,pd.Timestamp("2026-10-22T09:00:00Z"))
        self.assertNotIn("EPS Next Q", repeated)
        self.assertEqual(repeated["EPS Next Q Cached Retrieved At UTC"],"2026-10-13T08:00:00Z")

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

    def test_compact_primary_bundle_defers_individual_eps_actions_to_bulk(self):
        source = Path(__file__).parents[1]/"collectors/smcolab_extended.py"
        node = next(n for n in ast.parse(source.read_text()).body if isinstance(n, ast.FunctionDef) and n.name == "fetch_company_bundle")
        from types import SimpleNamespace
        info = {"country": "United States", "marketCap": 100_000_000, "floatShares": 10_000_000,
                "sharesOutstanding": 12_000_000, "currentPrice": 10, "trailingEps": 2}
        ticker = SimpleNamespace(get_info=lambda: info)
        calls = []
        def number(x):
            return float(x) if x is not None else float("nan")
        ns = {"COMPACT_MODE": True, "time": __import__("time"), "yf": SimpleNamespace(Ticker=lambda _: ticker), "pd": pd,
              "np": __import__("numpy"), "safe_number": number, "safe_percent": lambda x: 100*number(x),
              "first_value": lambda d,*keys: next((d[k] for k in keys if d.get(k) is not None),None),
              "next_earnings_date": lambda *a: ("2026-11-01",19),
              "latest_earnings_surprise": lambda _: calls.append("surprise") or {"EPS Surprise":1},
              "earnings_estimates": lambda _: calls.append("estimates") or {"EPS Next Q":2},
              "analyst_actions": lambda _: calls.append("actions") or {"Analyst Actions 30D":3}}
        exec(compile(ast.Module(body=[node],type_ignores=[]),"actual primary bundle","exec"),ns)
        compact = ns["fetch_company_bundle"]("TEST")
        self.assertEqual(calls, [])
        self.assertEqual(compact["Country"], "United States")
        self.assertEqual(compact["Shares Float"], 10_000_000)
        self.assertEqual(compact["EPS (ttm)"], 2)
        self.assertIn("Compact Optional Detail Status", compact)
        ns["COMPACT_FUNDAMENTAL_DEADLINE"] = 0
        deferred = ns["fetch_company_bundle"]("COLD")
        self.assertTrue(deferred["Compact Metadata Deferred"])
        self.assertNotIn("Country", deferred)
        ns["COMPACT_MODE"] = False
        legacy = ns["fetch_company_bundle"]("TEST")
        self.assertEqual(calls, ["surprise", "estimates", "actions"])
        self.assertEqual(legacy["EPS Next Q"], 2)

    def test_interrupted_metadata_preserves_actual_price_checkpoint(self):
        source = Path(__file__).parents[1]/"collectors/smcolab_extended.py"
        tree = ast.parse(source.read_text())
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in
                     {"load_price_history_cache", "save_price_history_cache"}]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ns = {"pd": pd, "_BootstrapPath": Path, "json": json, "PRICE_CACHE_KEEP_ROWS": 320,
                  "PRICE_CACHE_FILE": root/"history.pkl.gz", "PRICE_META_FILE": root/"meta.json",
                  "PRICE_SOURCE_FILE": root/"source.pkl", "TARGET_DATE_STR": "2026-10-13",
                  "TARGET_DATE": pd.Timestamp("2026-10-13"), "PRICE_CACHE_MAX_STALE_DAYS": 45,
                  "normalize_price_frame": lambda frame: frame,
                  "save_pickle_file": lambda *a: None, "load_pickle_file": lambda *a: {},
                  "utc_now_iso": lambda: "2026-10-14T07:00:00+00:00", "COMPACT_MODE": True}
            exec(compile(ast.Module(body=functions, type_ignores=[]), "actual cache functions", "exec"), ns)
            prices = pd.DataFrame({"Close": range(23)}, index=pd.date_range("2026-09-21", periods=23))
            ns["save_price_history_cache"]({"TEST": prices}, {})
            self.assertEqual(json.loads((root/"meta.json").read_text())["as_of"], "2026-10-13")
            (root/"meta.json").write_text("{broken")
            histories, sources, asof = ns["load_price_history_cache"]()
            self.assertEqual(len(histories["TEST"]), 23)
            ns.update(history_by_symbol=histories, price_cache_as_of=asof)
            start = next(i for i,n in enumerate(tree.body) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="cache_usable" for t in n.targets))
            exec(compile(ast.Module(body=tree.body[start:start+2], type_ignores=[]), "actual resume check", "exec"), ns)
            self.assertTrue(ns["cache_usable"])

    def test_primary_detail_submission_returns_before_jobs_finish(self):
        from concurrent.futures import ThreadPoolExecutor, wait
        from contextlib import nullcontext
        import threading

        source = Path(__file__).parents[1]/"src/screener/yahoo_requests.py"
        tree = ast.parse(source.read_text())
        client_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "PacedYahooClient")
        method = next(n for n in client_class.body if isinstance(n, ast.FunctionDef) and n.name == "submit_details")
        ns = {"wait": wait}
        exec(compile(ast.Module(body=[method], type_ignores=[]), "actual submit_details method", "exec"), ns)

        class Gate:
            def scope(self, optional=False):
                return nullcontext()

        class Client:
            gate = Gate()

            @staticmethod
            def optional(_symbol):
                return False

        started, release, returned = threading.Event(), threading.Event(), threading.Event()
        result = {}

        def job(_symbol):
            started.set()
            release.wait()
            return "done"

        def submit():
            result["futures"] = ns["submit_details"](Client(), pool, job, [("PRIMARY",)])
            returned.set()

        with ThreadPoolExecutor(max_workers=1) as pool:
            caller = threading.Thread(target=submit)
            caller.start()
            try:
                self.assertTrue(started.wait(5), "primary job did not start")
                self.assertTrue(returned.wait(5), "submit_details waited for primary work to finish")
                futures = result["futures"]
                self.assertEqual(len(futures), 1)
                self.assertFalse(release.is_set())
                self.assertFalse(next(iter(futures)).done())
            finally:
                release.set()
                caller.join(5)
            self.assertFalse(caller.is_alive(), "submit_details caller did not exit")
            self.assertEqual(next(iter(result["futures"])).result(), "done")

    @unittest.skipUnless(importlib.util.find_spec("pandas_market_calendars"), "Calendar installed in GitHub dependency gate")
    def test_actual_schedule_holidays_dst_and_single_daily_window(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("compact_entry_test", Path(__file__).parents[1]/"scripts/run_compact.py")
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)
        cases = {"2026-10-13T21:30:00Z": True, "2026-10-13T22:30:00Z": False,
                 "2026-12-08T21:30:00Z": False, "2026-12-08T22:30:00Z": True,
                 "2026-11-26T22:30:00Z": False, "2026-11-27T22:30:00Z": True,
                 "2026-10-17T21:30:00Z": False, "2026-10-13T20:00:00Z": False}
        for timestamp, expected in cases.items():
            with self.subTest(timestamp=timestamp):
                self.assertEqual(script.schedule_eligible(pd.Timestamp(timestamp)), expected)


if __name__ == "__main__":
    unittest.main()
