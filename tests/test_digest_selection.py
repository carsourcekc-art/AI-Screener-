"""Small offline provider-selection and template CLI checks; no API calls."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from screener.full_run import prepare, read_csv
from screener.reviewed_digest import FILES, build_reviewed_digest_template
from test_full_run_contract import write_csv, CUTOFF
from test_reviewed_digest import headline, approve


class DigestSelectionTests(unittest.TestCase):
    def setUp(self):
        file = Path(__file__).parents[1] / "scripts/finish_full_screener_run.py"
        spec = importlib.util.spec_from_file_location("digest_finish_selection", file)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.contract = {"run_id": "fixture", "baseline_hashes": {}, "news_contract_version": 2}

    def test_skip_does_not_call_gemini(self):
        with patch.object(self.module, "gemini_followup") as gemini:
            callback = self.module.choose_digest_followup("skip", None, self.contract, None)
            self.assertEqual(callback(None, CUTOFF, set())["status"], "SKIPPED_BY_REQUEST")
            gemini.assert_not_called()

    def test_auto_missing_key_requests_reviewed_evidence_and_preserves_result(self):
        with patch.object(self.module, "gemini_followup", return_value={
                "status": "GEMINI_API_KEY_MISSING", "remaining_digests": 2}) as gemini:
            result = self.module.choose_digest_followup("auto", None, self.contract, "cache")(None, CUTOFF, set())
            self.assertEqual(result["status"], "CHATGPT_DIGEST_EVIDENCE_REQUIRED")
            self.assertEqual(result["remaining_digests"], 2)
            self.assertEqual(gemini.call_args.kwargs["lookback_days"], 7)

    def test_reviewed_input_is_used_without_key_and_restores_checkpoint_first(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}), \
             patch("screener.reviewed_digest.reviewed_digest_followup",
                   return_value=lambda stage, cutoff, symbols: {"updated_tickers": ["NEW"], "new_digests": 1}) as reviewed, \
             patch.object(self.module, "restore_digest_successes", return_value=({"OLD": {}}, None)) as restore, \
             patch.object(self.module, "gemini_followup") as gemini:
            callback = self.module.choose_digest_followup("auto", "saved.json", self.contract, "cache")
            result = callback("stage", CUTOFF, set())
            self.assertEqual(result["updated_tickers"], ["OLD", "NEW"])
            self.assertEqual(result["reused_checkpoint_digests"], 1)
            restore.assert_called_once()
            self.assertEqual(reviewed.call_args.kwargs["run_id"], "fixture")
            gemini.assert_not_called()

    def test_invalid_provider_combinations_are_explicit(self):
        for provider, evidence in (("chatgpt", None), ("gemini", "saved.json"), ("skip", "saved.json")):
            with self.subTest(provider=provider), self.assertRaises(ValueError):
                self.module.choose_digest_followup(provider, evidence, self.contract, None)

    def test_saved_gemini_success_and_new_review_both_survive_exact_restage(self):
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary) / "stage"
            stage.mkdir()
            rows = [headline("AAA"), headline("BBB")]
            for name in FILES:
                write_csv(stage / name, rows)
            originals = {name: (stage / name).read_bytes() for name in FILES}
            checkpoint = Path(temporary) / "checkpoint.json"
            checkpoint.write_text(json.dumps({"version": 1, "cutoff": CUTOFF,
                "successes": {"AAA": {"signature": self.module._signature(rows[0], CUTOFF),
                    "fields": {"Daily Digest": "Gemini digest", "Daily Digest AI Status": "OK",
                               "News Evidence JSON": "[]"}}}}))
            restored, warning = self.module.restore_digest_successes(stage, CUTOFF, checkpoint)
            self.assertEqual(list(restored), ["AAA"])
            self.assertIsNone(warning)
            hashes = {"extended.csv": "a" * 64, "screener.csv": "b" * 64}
            artifact = approve(build_reviewed_digest_template(
                stage, run_id="fixture", cutoff=CUTOFF, baseline_hashes=hashes), "BBB")
            self.assertEqual([item["ticker"] for item in artifact["digests"]], ["BBB"])
            review = Path(temporary) / "review.json"
            review.write_text(json.dumps(artifact))
            for name in FILES:
                (stage / name).write_bytes(originals[name])
            with patch.object(self.module, "gemini_followup") as gemini:
                callback = self.module.choose_digest_followup(
                    "chatgpt", review, {"run_id": "fixture", "baseline_hashes": hashes,
                                        "news_contract_version": 2}, checkpoint)
                result = callback(stage, CUTOFF, set())
            gemini.assert_not_called()
            self.assertEqual(result["status"], "CHATGPT_REVIEWED_OK")
            self.assertEqual(result["updated_tickers"], ["AAA", "BBB"])
            self.assertEqual(result["reused_checkpoint_digests"], 1)
            for name in FILES:
                saved = read_csv(stage / name)[1]
                self.assertEqual(saved[0]["Daily Digest"], "Gemini digest")
                self.assertEqual(saved[1]["Daily Digest Provider"], "chatgpt")

    def test_malformed_checkpoint_shape_does_not_change_staged_csv(self):
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary)
            for name in FILES:
                write_csv(stage / name, [headline("AAA")])
            originals = {name: (stage / name).read_bytes() for name in FILES}
            checkpoint = stage / "checkpoint.json"
            for malformed in ([], None, "invalid", {"cutoff": CUTOFF, "successes": []}):
                with self.subTest(malformed=malformed):
                    checkpoint.write_text(json.dumps(malformed))
                    restored, warning = self.module.restore_digest_successes(
                        stage, CUTOFF, checkpoint)
                    self.assertEqual(restored, {})
                    self.assertEqual(warning, "STALE_OR_INVALID_CHECKPOINT")
                    self.assertEqual({name: (stage / name).read_bytes() for name in FILES}, originals)
            checkpoint.write_text(json.dumps({"cutoff": CUTOFF, "successes": {"AAA": {
                "signature": self.module._signature(headline("AAA"), CUTOFF),
                "fields": {"Daily Digest": ["not text"], "Daily Digest AI Status": "OK"}}}}))
            restored, _ = self.module.restore_digest_successes(stage, CUTOFF, checkpoint)
            self.assertEqual(restored, {})
            self.assertEqual({name: (stage / name).read_bytes() for name in FILES}, originals)

    def test_cli_template_only_stages_small_saved_sources_without_finalizing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "outputs/research/2026-10-15/12345678"
            source.mkdir(parents=True)
            row = {"Ticker": "AAA", "News Title": "A dated issuer announcement", "Daily Digest": "",
                   "News URL": "https://issuer.example/news", "News Published At": "2026-10-14T12:00:00Z"}
            write_csv(source / "extended.csv", [row])
            write_csv(source / "screener.csv", [{k: v for k, v in row.items() if k in {"Ticker", "News Title", "Daily Digest"}}])
            prepare(source, CUTOFF)
            evidence = source / "chatgpt_evidence_template.json"
            log, template, output = source / "log.json", source / "digests.json", source / "reviewed-001"
            log.write_text("{}")
            args = ["finish", "--run-directory", str(source), "--evidence", str(evidence),
                    "--research-log", str(log), "--output", str(output), "--digest-template", str(template)]
            with patch.object(self.module, "ROOT", root), patch("sys.argv", args), \
                 patch.object(self.module, "finalize") as finish:
                self.module.main()
                finish.assert_not_called()
            artifact = json.loads(template.read_text())
            self.assertEqual(artifact["provider"], "chatgpt")
            self.assertEqual(artifact["digests"][0]["ticker"], "AAA")
            self.assertFalse(artifact["digests"][0]["reviewed"])
            self.assertFalse(output.exists())

    def test_cli_template_excludes_exact_restored_gemini_success(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "outputs/research/2026-10-15/12345678"
            source.mkdir(parents=True)
            rows = [headline("AAA"), headline("BBB")]
            for name in ("extended.csv", "screener.csv"):
                write_csv(source / name, rows)
            prepare(source, CUTOFF)
            checkpoint = source / "chatgpt/gemini_checkpoint.json"
            checkpoint.parent.mkdir(parents=True, exist_ok=True)
            checkpoint.write_text(json.dumps({"version": 1, "cutoff": CUTOFF,
                "successes": {"AAA": {"signature": self.module._signature(rows[0], CUTOFF),
                    "fields": {"Daily Digest": "Gemini digest", "Daily Digest AI Status": "OK"}}}}))
            template_path = source / "review.json"
            args = ["finish", "--run-directory", str(source), "--evidence",
                    str(source / "chatgpt_evidence_template.json"), "--research-log",
                    str(source / "log.json"), "--output", str(source / "reviewed-001"),
                    "--digest-template", str(template_path)]
            with patch.object(self.module, "ROOT", root), patch("sys.argv", args), \
                 patch.object(self.module, "finalize") as finish:
                self.module.main()
                finish.assert_not_called()
            self.assertEqual([row["ticker"] for row in json.loads(
                template_path.read_text())["digests"]], ["BBB"])


if __name__ == "__main__":
    unittest.main()
