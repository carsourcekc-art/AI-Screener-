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
                  "approved_evidence.json": b'{"items":[]}',
                  "extended_chatgpt_reviewed.csv": b"Ticker\nABC\n",
                  "screener_chatgpt_reviewed.csv": b"Ticker\nABC\n",
                  "field_coverage.csv": b"Export\n",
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
