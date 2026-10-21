"""Small offline provider-selection and template CLI checks; no API calls."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from screener.full_run import prepare
from test_full_run_contract import write_csv, CUTOFF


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

    def test_reviewed_input_is_preferred_without_calling_gemini(self):
        with patch("screener.reviewed_digest.reviewed_digest_followup", return_value="callback") as reviewed, \
             patch.object(self.module, "gemini_followup") as gemini:
            self.assertEqual(self.module.choose_digest_followup("auto", "saved.json", self.contract, None), "callback")
            self.assertEqual(reviewed.call_args.kwargs["run_id"], "fixture")
            gemini.assert_not_called()

    def test_invalid_provider_combinations_are_explicit(self):
        for provider, evidence in (("chatgpt", None), ("gemini", "saved.json"), ("skip", "saved.json")):
            with self.subTest(provider=provider), self.assertRaises(ValueError):
                self.module.choose_digest_followup(provider, evidence, self.contract, None)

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


if __name__ == "__main__":
    unittest.main()
