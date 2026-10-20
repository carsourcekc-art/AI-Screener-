import copy
import unittest

from screener.parallel_research import (canonical_hash, make_plan, merge_shards,
                                        repaired_retry_plan)


class ParallelResearchTests(unittest.TestCase):
    def setUp(self):
        self.queue = {"cutoff": "2026-10-19T23:59:59-04:00",
                      "baseline_hashes": {"extended.csv": "a" * 64, "screener.csv": "b" * 64},
                      "rows": [{"ticker": "T" + str(i), "missing_fields": ["News Title", "Earnings Date"]}
                               for i in range(13)]}
        self.template = {"cutoff": self.queue["cutoff"],
                         "news_window_start": "2026-10-15T23:59:59-04:00",
                         "baseline_sha256": "a" * 64,
                         "compatibility_baseline_sha256": "b" * 64, "items": []}
        self.plan = make_plan(self.queue, self.template, "123")

    def checkpoint(self, index=0):
        return {"run_id": "123", "plan_digest": self.plan["plan_digest"],
                "shard_id": self.plan["shards"][index]["shard_id"], "revision": 1,
                "model": "actual model unknown", "attempts": [], "items": [],
                "plugin_checks": []}

    def attempt(self, ticker="T0", field="News Title", outcome="checked_no_relevant_result"):
        return {"ticker": ticker, "field": field, "outcome": outcome,
                "checked_at_utc": "2026-10-20T12:00:00Z",
                "reason": "Actual checked source had no eligible result",
                "queries": [ticker + " issuer news"]}

    def test_partition_is_complete_nonoverlapping_deterministic(self):
        rows = [r for s in self.plan["shards"] for r in s["rows"]]
        self.assertEqual(len(rows), 13)
        self.assertEqual(len({r["ticker"] for r in rows}), 13)
        self.assertEqual(self.plan, make_plan(self.queue, self.template, "123"))
        self.assertLessEqual(max(len(s["rows"]) for s in self.plan["shards"])
                             - min(len(s["rows"]) for s in self.plan["shards"]), 1)

    def test_changed_snapshot_rejected(self):
        bad = copy.deepcopy(self.template)
        bad["baseline_sha256"] = "c" * 64
        with self.assertRaises(ValueError):
            make_plan(self.queue, bad, "123")
        with self.assertRaises(ValueError):
            merge_shards(self.plan, bad, [])

    def test_duplicate_queue_ticker_rejected(self):
        self.queue["rows"].append(self.queue["rows"][0])
        with self.assertRaises(ValueError):
            make_plan(self.queue, self.template, "123")

    def test_edited_assignment_rejected(self):
        self.plan["shards"][0]["rows"].pop()
        with self.assertRaises(ValueError):
            merge_shards(self.plan, self.template, [])

    def test_partial_merge_retains_completed_other_field(self):
        cp = self.checkpoint()
        cp["attempts"] = [self.attempt(), self.attempt(field="Earnings Date", outcome="source_error")]
        result = merge_shards(self.plan, self.template, [cp])
        self.assertEqual(len(result["research_log"]["attempts"]), 2)
        self.assertEqual(len(result["report"]["pending_fields"]), 24)
        self.assertFalse(result["report"]["complete"])
        self.assertFalse(result["report"]["ready_for_import"])

    def test_foreign_field_and_duplicate_checkpoint_rejected(self):
        cp = self.checkpoint()
        cp["attempts"] = [self.attempt("T1")]
        with self.assertRaises(ValueError):
            merge_shards(self.plan, self.template, [cp])
        with self.assertRaises(ValueError):
            merge_shards(self.plan, self.template, [self.checkpoint(), self.checkpoint()])

    def test_no_result_requires_real_search_trail(self):
        cp = self.checkpoint()
        entry = self.attempt()
        entry["queries"] = []
        cp["attempts"] = [entry]
        with self.assertRaises(ValueError):
            merge_shards(self.plan, self.template, [cp])

    def test_rejected_evidence_downgrades_verified_and_requeues(self):
        cp = self.checkpoint()
        cp["attempts"] = [self.attempt(outcome="verified")]
        cp["items"] = [{"ticker": "T0", "kind": "news", "reviewed": False}]
        result = merge_shards(self.plan, self.template, [cp])
        self.assertEqual(result["research_log"]["attempts"][0]["outcome"], "source_error")
        self.assertEqual(len(result["report"]["rejected_evidence"]), 1)
        self.assertEqual(result["evidence"]["items"], [])
        self.assertEqual(len(result["report"]["retry_candidates"]), 1)

    def test_valid_evidence_and_plugin_calls_survive(self):
        cp = self.checkpoint()
        cp["attempts"] = [self.attempt(outcome="verified")]
        cp["items"] = [{"ticker": "T0", "kind": "news", "reviewed": True,
                        "reviewed_by": "actual checking worker", "source_kind": "issuer",
                        "url": "https://example.com/issuer-release",
                        "issuer_evidence": "Issuer ticker matches",
                        "publication_evidence": "Original page date",
                        "publication_precision": "date", "published_date": "2026-10-17",
                        "checked_at_utc": "2026-10-20T12:00:00Z", "summary": "Issuer announced a contract"}]
        cp["plugin_checks"] = [{"name": "eligible actual plugin", "calls": 2, "status": "success"}]
        result = merge_shards(self.plan, self.template, [cp])
        self.assertEqual(result["research_log"]["attempts"][0]["outcome"], "verified")
        self.assertEqual(len(result["evidence"]["items"]), 1)
        self.assertEqual(result["report"]["plugin_calls"], 2)
        self.assertFalse(result["report"]["verified_import"])

    def test_retry_requires_repair_and_is_bounded(self):
        report = {"retry_candidates": [{"ticker": "T0", "field": "News Title", "reason": "source_error"}]}
        pair = ("T0", "News Title")
        self.assertEqual(repaired_retry_plan(report, []), [])
        self.assertEqual(len(repaired_retry_plan(report, [pair])), 1)
        self.assertEqual(repaired_retry_plan(report, [pair], [pair]), [])


if __name__ == "__main__":
    unittest.main()
