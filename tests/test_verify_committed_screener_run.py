"""Contract tests for actual pinned read-back before completion receipts."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "verify_committed_screener_run.py"
SPEC = importlib.util.spec_from_file_location("verify_committed_screener_run", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class PublishedOutputVerificationTests(unittest.TestCase):
    def setUp(self):
        self.commit = "a" * 40
        self.run_id = "39392576802"
        self.source = "outputs/research/2026-10-19/" + self.run_id
        self.output = self.source + "/chatgpt/reviewed-001"
        self.hashes = {"extended.csv": "b" * 64, "screener.csv": "c" * 64}
        self.status = {"run_id": self.run_id, "research_complete": True,
                       "cutoff": "2026-10-19T23:59:59-04:00",
                       "news_window_start": "2026-10-15T23:59:59-04:00",
                       "remaining_gaps": 3, "pending_fields": [],
                       "baseline_hashes": self.hashes, "plugin_stage_tested": True}
        self.log = {"run_id": self.run_id, "baseline_sha256": self.hashes["extended.csv"],
                    "attempts": [{"ticker": "ABC", "field": "News Title",
                                  "outcome": "source_error"}],
                    "plugin_checks": [{"calls": 1, "name": "zacks", "status": "success"}]}
        self.queue = {"baseline_hashes": self.hashes,
                      "rows": [{"ticker": "ABC", "missing_fields": ["News Title"]}]}
        self.files = {}

    def make_remote(self):
        def encode(obj):
            return json.dumps(obj).encode("utf-8")
        bodies = {"full_run_status.json": encode(self.status),
                  "research_log.json": encode(self.log),
                  "approved_evidence.json": encode({"items": [], "cutoff": self.status["cutoff"],
                        "news_window_start": self.status["news_window_start"],
                        **{key: self.status[key] for key in ("news_contract_version", "news_window_days", "primary_news_window_days") if key in self.status}}),
                  "extended_chatgpt_reviewed.csv": b"Ticker\nABC\n",
                  "screener_chatgpt_reviewed.csv": b"Ticker\nABC\n",
                  "field_coverage.csv": b"Export\n",
                  "source_health.json": b'{"version":1}',
                  "extended_chatgpt_reviewed.report.json": b'{"applied":[]}'}
        self.files = {self.output + "/" + name: value for name, value in bodies.items()}
        self.files[self.output + "/manifest.json"] = encode({
            name: hashlib.sha256(value).hexdigest() for name, value in bodies.items()})
        self.files[self.source + "/chatgpt_work_queue.json"] = encode(self.queue)
        self.files[self.source + "/full_run_status.json"] = encode({"baseline_hashes": self.hashes})

    def fetch(self, url):
        prefix = "https://raw.githubusercontent.com/thedukeryan/AI-Screener-/" + self.commit + "/"
        self.assertTrue(url.startswith(prefix))
        return self.files[url[len(prefix):]]

    def verify(self):
        return module.download_and_verify("thedukeryan/AI-Screener-", self.output,
                                          self.commit, self.run_id, self.fetch)

    def test_pinned_hashes_and_attempted_gap_make_honest_receipt(self):
        self.make_remote()
        result = self.verify()
        self.assertTrue(result["complete"])
        self.assertEqual(result["status"], "COMPLETE_WITH_GAPS")
        self.assertEqual(result["queued_fields_total"], 1)
        self.assertEqual(result["queued_fields_terminal"], 1)
        self.assertEqual(result["saved_commit"], self.commit)

    def test_pinned_weekly_window_must_match_source_contract_and_queue(self):
        from screener.chatgpt_supplement import news_contract_metadata
        metadata = dict(cutoff=self.status["cutoff"], **news_contract_metadata(self.status["cutoff"]))
        self.status.update(metadata)
        self.queue.update(metadata)
        self.make_remote()
        self.files[self.source + "/full_run_status.json"] = json.dumps(
            dict(baseline_hashes=self.hashes, **metadata)).encode()
        self.assertTrue(self.verify()["complete"])
        self.queue["primary_news_window_days"] = 14
        self.files[self.source + "/chatgpt_work_queue.json"] = json.dumps(self.queue).encode()
        with self.assertRaisesRegex(ValueError, "weekly source window"):
            self.verify()

    def test_remote_csv_corruption_is_rejected(self):
        self.make_remote()
        self.files[self.output + "/extended_chatgpt_reviewed.csv"] += b"OTHER\n"
        with self.assertRaisesRegex(ValueError, "manifest mismatch"):
            self.verify()

    def test_unattempted_queue_item_cannot_claim_completion(self):
        self.log["attempts"] = []
        self.make_remote()
        with self.assertRaisesRegex(ValueError, "Claimed completion"):
            self.verify()

    def test_claimed_verified_item_must_have_accepted_import(self):
        self.log["attempts"][0]["outcome"] = "verified"
        self.make_remote()
        with self.assertRaisesRegex(ValueError, "Claimed completion"):
            self.verify()

    def test_no_actual_plugin_call_cannot_claim_completion(self):
        self.log["plugin_checks"][0]["calls"] = 0
        self.make_remote()
        with self.assertRaisesRegex(ValueError, "Claimed completion"):
            self.verify()

    def strict_receipts(self):
        self.log["coverage_policy"] = {"version": 2}
        self.log["attempts"][0].update(retry_after_repair_completed=True,
                                      source_check_ids=["retry"])
        self.log["source_checks"] = [
            {"check_id": "retry", "ticker": "ABC", "field": "News Title",
             "tool_name": "web", "action": "open", "route": "issuer",
             "url": "https://issuer.example/news", "checked_at_utc": "2026-10-20T19:00:00Z",
             "status": "error", "error": "HTTP 403", "phase": "retry_after_repair",
             "receipt_ref": "actual-retry-result"},
            {"check_id": "plugin", "tool_name": "Zacks", "action": "plugin", "route": "plugin",
             "checked_at_utc": "2026-10-20T19:01:00Z", "status": "restricted",
             "receipt_ref": "actual-plugin-result"}]

    def test_strict_actual_plugin_receipt_can_complete_without_legacy_call_totals(self):
        self.strict_receipts()
        self.log["plugin_checks"] = []
        self.make_remote()
        result = self.verify()
        self.assertTrue(result["complete"])
        self.assertTrue(result["plugin_stage_tested"])

    def test_strict_legacy_totals_cannot_replace_actual_plugin_receipt(self):
        self.strict_receipts()
        self.log["source_checks"].pop()
        self.make_remote()
        with self.assertRaisesRegex(ValueError, "actual plugin receipt"):
            self.verify()

    def test_strict_malformed_plugin_receipt_cannot_replace_actual_call(self):
        self.strict_receipts()
        self.log["source_checks"][-1].pop("receipt_ref")
        self.make_remote()
        with self.assertRaisesRegex(ValueError, "actual plugin receipt"):
            self.verify()

    def test_partial_strict_receipt_counts_quality_failures_as_pending(self):
        self.status["research_complete"] = False
        self.log["coverage_policy"] = {"version": 2}
        self.log["attempts"][0]["outcome"] = "checked_no_relevant_result"
        self.make_remote()
        result = self.verify()
        self.assertFalse(result["complete"])
        self.assertEqual(result["queued_fields_pending"], 1)
        self.assertEqual(result["queued_fields_terminal"], 0)

    def test_pinned_source_contract_requires_v2_despite_legacy_output_log(self):
        self.make_remote()
        self.files[self.source + "/full_run_status.json"] = json.dumps({
            "baseline_hashes": self.hashes, "required_research_coverage_policy": 2}).encode()
        with self.assertRaisesRegex(ValueError, "research quality"):
            self.verify()

    def test_audit_retry_marker_blocks_claimed_completion(self):
        self.log["attempts"][0]["audit_requires_retry"] = True
        self.make_remote()
        with self.assertRaisesRegex(ValueError, "Claimed completion"):
            self.verify()

    def test_import_retry_marker_stays_pending_in_partial_receipt(self):
        self.status["research_complete"] = False
        self.log["attempts"][0]["retry_required"] = True
        self.make_remote()
        result = self.verify()
        self.assertFalse(result["complete"])
        self.assertEqual(result["queued_fields_pending"], 1)

    def test_partial_output_stays_partial(self):
        self.status["research_complete"] = False
        self.log["attempts"] = []
        self.make_remote()
        result = self.verify()
        self.assertFalse(result["complete"])
        self.assertEqual(result["status"], "PARTIAL_CHATGPT_RESEARCH")
        self.assertEqual(result["queued_fields_pending"], 1)

    def test_manifest_path_escape_is_rejected(self):
        self.make_remote()
        self.files[self.output + "/manifest.json"] = json.dumps({"../outside": "a" * 64}).encode()
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            self.verify()

    def test_other_active_run_is_not_overwritten_by_older_receipt(self):
        self.make_remote()
        result = self.verify()
        with tempfile.TemporaryDirectory() as temporary:
            state_path = Path(temporary) / "state.json"
            state = {"active_run": {"run_id": "99999999999", "phase": "collecting"},
                     "status": "COLLECTING", "next_command": "Keep collecting"}
            state_path.write_text(json.dumps(state))
            with patch.object(module, "RECEIPT_ROOT", Path(temporary) / "receipts"):
                receipt_path = module.save_receipt(result, "finish-001", state_path)
                self.assertTrue(receipt_path.exists())
            saved = json.loads(state_path.read_text())
            self.assertEqual(saved["active_run"], state["active_run"])
            self.assertEqual(saved["status"], "COLLECTING")
            self.assertEqual(saved["next_command"], "Keep collecting")


if __name__ == "__main__":
    unittest.main()

