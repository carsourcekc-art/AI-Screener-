"""Offline regression checks for resumable, optional Gemini follow-up."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from screener.full_run import read_csv
from test_full_run_contract import write_csv, CUTOFF


class ResumableGeminiTests(unittest.TestCase):
    def setUp(self):
        script = Path(__file__).resolve().parents[1] / "scripts/finish_full_screener_run.py"
        spec = importlib.util.spec_from_file_location("resumable_finish", script)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.stage = Path(self.temp.name)
        self.checkpoint = self.stage / "checkpoint.json"
        self.fake = types.ModuleType("screener.news_digest")
        self.calls = []
        self.fake.enrich_news_frame = self.success
        self.env = patch.dict(os.environ, {"GEMINI_API_KEY": "offline-fixture",
                                         "SCREENER_SKIP_GEMINI": "",
                                         "SCREENER_GEMINI_SECONDS": "480"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.modules = patch.dict(sys.modules, {"screener.news_digest": self.fake})
        self.modules.start()
        self.addCleanup(self.modules.stop)

    def success(self, frame, **kwargs):
        self.calls.append(list(frame["Ticker"]))
        frame = frame.copy()
        frame["Daily Digest"] = frame["Ticker"].map(lambda ticker: "Saved [" + ticker + "-1].")
        frame["Daily Digest AI Status"] = "OK"
        frame["Daily Digest Method"] = "gemini_headline_digest"
        frame["Daily Digest Provider"] = "gemini"
        frame["News Evidence JSON"] = "[]"
        return frame

    def rows(self, count=1):
        return [{"Ticker": "T" + str(i), "Price": "7.000000", "Daily Digest": "",
                 "News Title": "Saved release " + str(i),
                 "News URL": "https://example.test/" + str(i),
                 "News Published At": "2026-10-15T12:00:00Z",
                 "Daily Digest AI Status": "AI_INPUT_LIMIT" if i % 2 else "GEMINI_ERROR_503"}
                for i in range(count)]

    def write(self, rows):
        for name in ("extended_chatgpt_reviewed.csv", "screener_chatgpt_reviewed.csv"):
            write_csv(self.stage / name, rows)

    def run_followup(self, symbols=frozenset()):
        return self.module.gemini_followup(self.stage, CUTOFF, symbols, self.checkpoint)

    def test_weekly_auto_prefers_production_then_uses_supplied_review_without_hosted_keys(self):
        contract = {"run_id": "123", "baseline_hashes": {"extended.csv": "a" * 64,
                                                       "screener.csv": "b" * 64},
                    "news_contract_version": 2}
        with patch.object(self.module, "production_digest_followup", return_value={
                "status": "PARTIAL", "remaining_digests": 2, "provider": "production"}) as production:
            followup = self.module.choose_digest_followup(
                "auto", self.stage / "pre-gemini-review.json", contract, self.checkpoint)
            result = followup(self.stage, CUTOFF, {"T0"})
        production.assert_called_once()
        self.assertEqual(result["provider"], "production")
        self.assertEqual(result["remaining_digests"], 2)

        reviewed = types.ModuleType("screener.reviewed_digest")
        reviewed.reviewed_digest_followup = lambda *args, **kwargs: (
            lambda stage, cutoff, symbols: {"updated_tickers": ["T1"], "new_digests": 1})
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "GROQ_API_KEY": "", "OPENROUTER_API_KEY": ""}), \
             patch.dict(sys.modules, {"screener.reviewed_digest": reviewed}), \
             patch.object(self.module, "restore_digest_successes", return_value=({}, None)):
            callback = self.module.choose_digest_followup(
                "auto", self.stage / "review.json", contract, self.checkpoint)
            self.assertEqual(callback(self.stage, CUTOFF, set())["updated_tickers"], ["T1"])

    def test_failed_existing_unattempted_and_new_news_all_get_small_batches(self):
        rows = self.rows(12)
        rows[1]["Daily Digest AI Status"] = "PENDING"
        rows.append(dict(self.rows()[0], Ticker="KEEP", **{
            "Daily Digest": "Existing [KEEP-1]",
            "Daily Digest Method": "gemini_headline_digest",
            "Daily Digest Provider": "gemini",
            "Daily Digest AI Status": "EXISTING_DIGEST",
        }))
        self.write(rows)
        result = self.run_followup({"T0"})
        self.assertEqual([len(call) for call in self.calls], [5, 5, 2])
        self.assertEqual(result["new_digests"], 12)
        self.assertEqual(result["retried_existing"], 11)
        saved = read_csv(self.stage / "extended_chatgpt_reviewed.csv")[1]
        self.assertEqual(saved[-1]["Daily Digest"], rows[-1]["Daily Digest"])
        self.assertEqual(saved[0]["Price"], "7.000000")

    def test_unexpected_batch_exception_does_not_stop_later_batch(self):
        def fail_first(frame, **kwargs):
            if "T0" in set(frame["Ticker"]):
                raise RuntimeError("simulated adapter failure")
            return self.success(frame, **kwargs)
        self.fake.enrich_news_frame = fail_first
        self.write(self.rows(6))
        result = self.run_followup()
        self.assertEqual(result["new_digests"], 1)
        self.assertEqual(result["remaining_digests"], 5)
        self.assertEqual(result["statuses"]["GEMINI_ERROR_ADAPTER_RUNTIMEERROR"], 5)
        cache = json.loads(self.checkpoint.read_text())
        self.assertEqual(set(cache["successes"]), {"T5"})

    def test_success_checkpoint_reused_only_for_identical_evidence(self):
        rows = self.rows(2)
        self.write(rows)
        self.run_followup()
        self.calls.clear()
        self.write(rows)
        result = self.run_followup()
        self.assertEqual(self.calls, [])
        self.assertEqual(result["reused_checkpoint_digests"], 2)
        self.assertEqual(result["status"], "COMPLETE_FROM_CHECKPOINT")
        rows[1]["News Title"] = "Different evidence"
        self.write(rows)
        result = self.run_followup()
        self.assertEqual(self.calls, [["T1"]])
        self.assertEqual(result["reused_checkpoint_digests"], 1)

    def test_time_budget_defers_without_dropping_rows_or_calling_api(self):
        self.write(self.rows(7))
        with patch.dict(os.environ, {"SCREENER_GEMINI_SECONDS": "0"}):
            result = self.run_followup()
        self.assertEqual(self.calls, [])
        self.assertEqual(result["statuses"]["GEMINI_DEFERRED_TIME_BUDGET"], 7)
        self.assertEqual(len(read_csv(self.stage / "extended_chatgpt_reviewed.csv")[1]), 7)

    def test_permanent_error_stops_repeated_bad_requests_but_saves_all_rows(self):
        def bad_key(frame, **kwargs):
            self.calls.append(list(frame["Ticker"]))
            frame = frame.copy()
            frame["Daily Digest AI Status"] = "GEMINI_ERROR_401"
            return frame
        self.fake.enrich_news_frame = bad_key
        self.write(self.rows(12))
        result = self.run_followup()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(result["statuses"]["GEMINI_ERROR_401"], 12)
        self.assertEqual(result["remaining_digests"], 12)

    def test_missing_key_still_restores_successful_checkpoint(self):
        rows = self.rows()
        self.write(rows)
        self.run_followup()
        self.write(rows)
        self.calls.clear()
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            result = self.run_followup()
        self.assertEqual(self.calls, [])
        self.assertEqual(result["new_digests"], 1)
        self.assertEqual(result["reused_checkpoint_digests"], 1)

    def test_source_summary_is_retried_with_gemini_and_cleared_when_key_is_missing(self):
        row = self.rows()[0]
        row.update({"Daily Digest": "Source summary: old API text",
                    "Daily Digest Method": "source_summary",
                    "Daily Digest Provider": "news_api",
                    "Daily Digest AI Status": "SOURCE_SUMMARY",
                    "News Summary": "The article summary remains available as Gemini evidence."})
        self.checkpoint.unlink(missing_ok=True)
        self.write([row])

        result = self.run_followup()
        saved = read_csv(self.stage / "extended_chatgpt_reviewed.csv")[1][0]
        self.assertEqual(self.calls, [["T0"]])
        self.assertEqual(saved["Daily Digest Method"], "gemini_headline_digest")
        self.assertEqual(saved["Daily Digest Provider"], "gemini")
        self.assertEqual(saved["Daily Digest"], "Saved [T0-1].")
        self.assertEqual(result["new_digests"], 1)

        self.calls.clear()
        self.checkpoint.unlink(missing_ok=True)
        self.write([row])
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            result = self.run_followup()
        saved = read_csv(self.stage / "extended_chatgpt_reviewed.csv")[1][0]
        self.assertEqual(saved["Daily Digest"], "")
        self.assertEqual(saved["Daily Digest Method"], "")
        self.assertEqual(saved["Daily Digest AI Status"], "GEMINI_API_KEY_MISSING")
        self.assertEqual(result["new_digests"], 0)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
