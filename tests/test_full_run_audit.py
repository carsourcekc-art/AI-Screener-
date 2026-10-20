"""Finalizer audit and bounded retry contract; entirely synthetic and offline."""
import json
import unittest

import test_full_run_contract as fixtures
from screener.full_run import read_csv, verify_saved


class FullRunAuditRetryTests(unittest.TestCase):
    setUp = fixtures.FullRunTests.setUp
    finish = fixtures.FullRunTests.finish

    def test_audited_missing_observation_time_saves_partial_valid_csvs(self):
        attempt = self.log["attempts"][0]
        attempt.update(outcome="source_error", checked_at_utc=None, audit_requires_retry=True)
        result = self.finish(continue_on_rejected=True)
        self.assertFalse(result["research_complete"])
        self.assertEqual(result["pending_fields"], [("AAA", "News Title")])
        self.assertEqual(result["news_added"], 1)
        self.assertEqual(len(read_csv(self.output / "extended_chatgpt_reviewed.csv")[1]), 2)
        retry = json.loads((self.output / "retry_queue.json").read_text())
        self.assertEqual(retry["pending_fields"], [["AAA", "News Title"]])
        self.assertFalse(verify_saved(self.output, "a" * 40)["complete"])

    def test_terminal_attempt_without_real_time_or_audit_marker_is_rejected(self):
        self.log["attempts"][0]["checked_at_utc"] = None
        with self.assertRaisesRegex(ValueError, "real observation time"):
            self.finish(continue_on_rejected=True)

    def test_explicit_historical_unknown_time_is_disclosed_without_faking_check_time(self):
        self.log["attempts"][0].update(
            checked_at_utc=None, observation_time_status="unknown_historical",
            saved_at_utc="2026-10-20T08:00:00Z",
            original_claimed_checked_at_utc="2026-10-21T01:30:00Z")
        result = self.finish(continue_on_rejected=True)
        self.assertTrue(result["research_complete"])
        self.assertEqual(result["historical_observation_times_unknown"], 1)
        self.assertTrue(result["warnings"])
        saved = json.loads((self.output / "research_log.json").read_text())
        attempt = saved["attempts"][0]
        self.assertIsNone(attempt["checked_at_utc"])
        self.assertEqual(attempt["saved_at_utc"], "2026-10-20T08:00:00Z")
        self.assertEqual(attempt["original_claimed_checked_at_utc"], "2026-10-21T01:30:00Z")

    def test_explicit_historical_unknown_time_rejects_malformed_save_time(self):
        self.log["attempts"][0].update(
            checked_at_utc=None, observation_time_status="unknown_historical",
            saved_at_utc="not-a-timestamp")
        with self.assertRaises(ValueError):
            self.finish(continue_on_rejected=True)
        self.assertFalse(self.output.exists())

    def test_nonterminal_unknown_time_remains_pending_without_halting_import(self):
        self.log["attempts"][0].update(outcome="pending", checked_at_utc=None)
        result = self.finish(continue_on_rejected=True)
        self.assertFalse(result["research_complete"])
        self.assertEqual(result["pending_fields"], [("AAA", "News Title")])

    def test_first_import_rejection_requests_retry_and_keeps_other_findings(self):
        self.evidence["items"][0]["published_at"] = "2026-10-16T12:00:00Z"
        result = self.finish(continue_on_rejected=True)
        self.assertFalse(result["research_complete"])
        self.assertEqual(result["news_added"], 0)
        self.assertEqual(result["earnings_dates_added"], 1)
        self.assertEqual(result["pending_fields"], [("AAA", "News Title")])
        saved = json.loads((self.output / "research_log.json").read_text())
        news = next(a for a in saved["attempts"] if a["field"] == "News Title")
        self.assertEqual(news["outcome"], "source_error")
        self.assertTrue(news["retry_required"])
        row = read_csv(self.output / "extended_chatgpt_reviewed.csv")[1][0]
        self.assertEqual(row["News Title"], "")
        self.assertEqual(row["Price"], "0")

    def test_exhausted_repaired_retry_can_finish_with_honest_gap(self):
        self.evidence["items"][0]["published_at"] = "2026-10-16T12:00:00Z"
        self.log["attempts"][0]["retry_after_repair_completed"] = True
        result = self.finish(continue_on_rejected=True)
        self.assertTrue(result["research_complete"])
        self.assertEqual(result["news_added"], 0)
        self.assertEqual(len(result["rejected_evidence"]), 1)
        self.assertEqual(result["pending_fields"], [])
        receipt = verify_saved(self.output, "a" * 40)
        self.assertTrue(receipt["complete"])
        self.assertEqual(receipt["status"], "COMPLETE_WITH_GAPS")

    def test_retry_completed_flag_cannot_silence_unresolved_audit_marker(self):
        self.log["attempts"][0].update(audit_requires_retry=True,
                                       retry_after_repair_completed=True)
        result = self.finish(continue_on_rejected=True)
        self.assertFalse(result["research_complete"])
        self.assertEqual(result["pending_fields"], [("AAA", "News Title")])

    def test_real_new_attempt_clears_retry_markers_and_finishes(self):
        self.log["attempts"][0].update(audit_requires_retry=False, retry_required=False,
                                       retry_after_repair_completed=True)
        result = self.finish(continue_on_rejected=True)
        self.assertTrue(result["research_complete"])
        self.assertEqual(result["pending_fields"], [])


if __name__ == "__main__":
    unittest.main()
