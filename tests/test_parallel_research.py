import copy
import unittest

from screener.parallel_research import (canonical_hash, make_plan, merge_shards,
                                        repaired_retry_plan, worker_recovery_actions)
from test_research_quality import check, opened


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
        self.assertEqual(len(result["report"]["pending_fields"]), 25)
        self.assertEqual(len(result["report"]["not_researched_fields"]), 24)
        self.assertEqual(result["report"]["searched_no_result_fields"],
                         [{"ticker": "T0", "field": "News Title", "shard_id": "batch-01"}])
        self.assertEqual(result["report"]["research_outcome_counts"],
                         {"not_researched": 24, "searched_no_result": 1,
                          "pending_review_or_retry": 1})
        self.assertEqual(result["report"]["research_outcome_counts_by_field"]["News Title"],
                         {"searched_no_result": 1, "not_researched": 12})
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
        self.assertTrue(result["research_log"]["attempts"][0]["retry_required"])
        self.assertIn({"ticker": "T0", "field": "News Title", "shard_id": "batch-01"},
                      result["report"]["pending_fields"])
        self.assertFalse(result["report"]["ready_for_import"])

    def completed_checkpoints(self):
        checkpoints = []
        for index, shard in enumerate(self.plan["shards"]):
            cp = self.checkpoint(index)
            cp["attempts"] = [self.attempt(row["ticker"], field)
                              for row in shard["rows"] for field in row["missing_fields"]]
            checkpoints.append(cp)
        return checkpoints

    def test_complete_work_with_audit_or_retry_flag_stays_pending(self):
        for flag in ("audit_requires_retry", "retry_required"):
            with self.subTest(flag=flag):
                checkpoints = self.completed_checkpoints()
                checkpoints[0]["attempts"][0][flag] = True
                result = merge_shards(self.plan, self.template, checkpoints)
                self.assertEqual(len(result["report"]["pending_fields"]), 1)
                self.assertFalse(result["report"]["ready_for_import"])

    def test_first_rejection_blocks_ready_even_when_all_fields_logged(self):
        checkpoints = self.completed_checkpoints()
        checkpoints[0]["attempts"][0]["outcome"] = "verified"
        result = merge_shards(self.plan, self.template, checkpoints)
        self.assertFalse(result["report"]["ready_for_import"])
        self.assertEqual(len(result["report"]["pending_fields"]), 1)

    def test_exhausted_actual_repair_can_leave_terminal_source_error(self):
        checkpoints = self.completed_checkpoints()
        entry = checkpoints[0]["attempts"][0]
        entry.update(outcome="source_error", previous_outcome="verified",
                     retry_after_repair_completed=True, retry_required=False,
                     audit_requires_retry=False, reason="Repaired source retried; still unavailable")
        result = merge_shards(self.plan, self.template, checkpoints)
        self.assertEqual(result["report"]["pending_fields"], [])
        self.assertEqual(result["report"]["retry_candidates"], [])
        self.assertTrue(result["report"]["ready_for_import"])
        self.assertFalse(result["report"]["complete"])

    def test_historical_unknown_time_preserves_claim_without_relabeling(self):
        cp = self.checkpoint()
        entry = self.attempt()
        claimed = entry["checked_at_utc"]
        entry.update(checked_at_utc=None, observation_time_status="unknown_historical",
                     saved_at_utc="2026-10-20T18:00:00Z",
                     original_claimed_checked_at_utc=claimed)
        cp["attempts"] = [entry]
        actual = merge_shards(self.plan, self.template, [cp])["research_log"]["attempts"][0]
        self.assertIsNone(actual["checked_at_utc"])
        self.assertEqual(actual["original_claimed_checked_at_utc"], claimed)
        self.assertEqual(actual["saved_at_utc"], "2026-10-20T18:00:00Z")

    def test_null_observation_requires_explicit_valid_historical_metadata(self):
        for patch in ({}, {"saved_at_utc": "2026-10-20T18:00:00Z"},
                      {"observation_time_status": "unknown_historical"},
                      {"observation_time_status": "unknown_historical", "saved_at_utc": "bad"}):
            with self.subTest(patch=patch):
                cp = self.checkpoint()
                entry = self.attempt()
                entry.update(checked_at_utc=None, **patch)
                cp["attempts"] = [entry]
                with self.assertRaises(ValueError):
                    merge_shards(self.plan, self.template, [cp])

    def test_unknown_evidence_kind_is_rejected_but_other_work_survives(self):
        cp = self.checkpoint()
        cp["attempts"] = [self.attempt()]
        cp["items"] = [{"ticker": "T0", "kind": "unrecognized",
                        "url": "https://example.com/unknown"}]
        result = merge_shards(self.plan, self.template, [cp])
        self.assertEqual(len(result["report"]["rejected_evidence"]), 1)
        self.assertEqual(len(result["research_log"]["attempts"]), 1)
        cp["items"][0]["ticker"] = "T1"
        with self.assertRaises(ValueError):
            merge_shards(self.plan, self.template, [cp])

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

    def test_recovery_uses_saved_outcomes_not_heartbeats_and_caps_replacements(self):
        report = {"run_id": "123", "plan_digest": self.plan["plan_digest"],
                  "pending_fields": [{"ticker": "T0", "field": "News Title",
                                      "shard_id": "batch-01"}]}
        state = {"run_id": "123", "plan_digest": self.plan["plan_digest"],
                 "run_active": True, "observed_at_utc": "2026-10-20T12:11:00Z",
                 "workers": {"batch-01": {"status": "running", "agent_id": "worker-1",
                                             "started_at_utc": "2026-10-20T12:00:00Z",
                                             "heartbeat_at_utc": "2026-10-20T12:10:59Z"}}}
        action = worker_recovery_actions(self.plan, report, state)[0]
        self.assertEqual(action["action"], "replace_stalled_pending")
        state["workers"]["batch-01"]["replacement_count"] = 2
        action = worker_recovery_actions(self.plan, report, state)[0]
        self.assertEqual(action["action"], "coordinator_fallback")
        state["run_active"] = False
        self.assertEqual(worker_recovery_actions(self.plan, report, state)[0]["action"], "stop")

    def test_recent_saved_outcome_waits_even_with_old_start(self):
        report = {"run_id": "123", "plan_digest": self.plan["plan_digest"],
                  "pending_fields": [{"ticker": "T0", "field": "News Title",
                                      "shard_id": "batch-01"}]}
        state = {"run_id": "123", "plan_digest": self.plan["plan_digest"],
                 "run_active": True, "observed_at_utc": "2026-10-20T12:11:00Z",
                 "workers": {"batch-01": {"status": "running", "agent_id": "worker-1",
                                             "started_at_utc": "2026-10-20T12:00:00Z",
                                             "last_saved_outcome_at_utc": "2026-10-20T12:10:00Z"}}}
        self.assertEqual(worker_recovery_actions(self.plan, report, state)[0]["action"],
                         "wait_for_event")

    def test_strict_plan_policy_is_immutable_and_survives_legacy_worker(self):
        self.queue["coverage_policy"] = {"version": 2}
        self.plan = make_plan(self.queue, self.template, "123")
        checkpoints = self.completed_checkpoints()
        checkpoints[0]["coverage_policy"] = {"version": 1}
        result = merge_shards(self.plan, self.template, checkpoints)
        self.assertEqual(result["research_log"]["coverage_policy"], {"version": 2})
        self.assertEqual(len(result["report"]["research_quality_pending_fields"]), 13)
        self.assertFalse(result["report"]["ready_for_import"])

    def test_required_queue_policy_protects_plan_when_log_policy_was_omitted(self):
        self.queue["required_research_coverage_policy"] = 2
        self.plan = make_plan(self.queue, self.template, "123")
        result = merge_shards(self.plan, self.template, self.completed_checkpoints())
        self.assertEqual(self.plan["required_research_coverage_policy"], 2)
        self.assertEqual(result["report"]["coverage_policy_version"], 2)
        self.assertEqual(len(result["report"]["research_quality_pending_fields"]), 13)
        self.assertFalse(result["report"]["ready_for_import"])

    def test_actual_receipts_survive_merge_and_only_resolve_their_owned_ticker(self):
        checkpoints = self.completed_checkpoints()
        cp = checkpoints[0]
        cp["coverage_policy"] = {"version": 2}
        cp["source_checks"] = [check(ticker="T0"), opened(ticker="T0")]
        cp["attempts"][0]["source_check_ids"] = ["broad", "issuer"]
        result = merge_shards(self.plan, self.template, checkpoints)
        log = result["research_log"]
        self.assertEqual(log["source_checks"][0]["receipt_ref"], "actual-tool-result-1")
        self.assertEqual(log["source_checks"][0]["shard_id"], "batch-01")
        self.assertEqual(result["report"]["measured_source_checks"], 2)
        self.assertEqual(len(result["report"]["research_quality_pending_fields"]), 12)
        self.assertNotIn({"ticker": "T0", "field": "News Title", "shard_id": "batch-01"},
                         result["report"]["pending_fields"])
        self.assertTrue(any(item["reason"] == "research_quality_insufficient"
                            for item in result["report"]["retry_candidates"]))

    def test_malformed_receipts_are_kept_without_erasing_other_worker_progress(self):
        cp = self.checkpoint()
        cp["attempts"] = [self.attempt()]
        cp["source_checks"] = {"actual_unusable_response": "partial notes"}
        result = merge_shards(self.plan, self.template, [cp])
        self.assertEqual(len(result["research_log"]["attempts"]), 1)
        self.assertEqual(result["report"]["malformed_source_checks"], 1)
        self.assertEqual(result["research_log"]["source_checks"][0]["raw_source_checks"],
                         cp["source_checks"])

    def test_receipt_cannot_cross_assignment_boundary(self):
        cp = self.checkpoint()
        cp["source_checks"] = [check(ticker="T1")]
        with self.assertRaisesRegex(ValueError, "Foreign source receipt"):
            merge_shards(self.plan, self.template, [cp])

    def test_merge_repairs_real_earnings_kind_and_publication_aliases(self):
        cp = self.checkpoint()
        cp["attempts"] = [self.attempt(field="Earnings Date", outcome="verified")]
        cp["items"] = [{"ticker": "T0", "kind": "field_value", "field": "Earnings Date",
                        "value": "2026-11-01", "confirmation": "issuer_confirmed",
                        "event_basis": "results_release", "reviewed": True,
                        "reviewed_by": "actual worker source check", "source_kind": "issuer",
                        "url": "https://example.com/issuer-release", "issuer_evidence": "Issuer T0",
                        "publication_evidence": "Original release date October 17",
                        "publication_date": "2026-10-17", "date_precision": "date",
                        "checked_at_utc": "2026-10-20T12:00:00Z"}]
        result = merge_shards(self.plan, self.template, [cp])
        self.assertEqual(result["evidence"]["items"][0]["kind"], "earnings_date")
        self.assertEqual(result["research_log"]["attempts"][0]["outcome"], "verified")
        self.assertTrue(result["report"]["schema_repairs"])
        self.assertEqual(cp["items"][0]["kind"], "field_value")

    def test_merge_rejects_conflicting_schema_alias_as_individual_candidate(self):
        cp = self.checkpoint()
        cp["attempts"] = [self.attempt()]
        cp["items"] = [{"ticker": "T0", "kind": "news", "publication_date": "2026-10-17",
                        "published_date": "2026-10-18", "publication_precision": "date"}]
        result = merge_shards(self.plan, self.template, [cp])
        self.assertEqual(len(result["report"]["rejected_evidence"]), 1)
        self.assertEqual(result["evidence"]["items"], [])
        self.assertEqual(len(result["research_log"]["attempts"]), 1)


if __name__ == "__main__":
    unittest.main()

