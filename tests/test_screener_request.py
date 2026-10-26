"""Completion requests cannot start collection or use unrelated files."""
import importlib.util
from pathlib import Path
import unittest
import json
import os
import tempfile
from unittest import mock
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location("screener_request", Path(__file__).parents[1] / "scripts/screener_request.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class RequestContractTests(unittest.TestCase):
    def request(self, **changes):
        source = "outputs/research/2026-10-19/39392576802"
        value = dict(enabled=True, request_id="finish-test-001", action="finish",
                     run_id="39392576802", source_directory=source,
                     evidence_path=source + "/chatgpt/approved_evidence.json",
                     research_log_path=source + "/chatgpt/research_log.json",
                     output_directory=source + "/chatgpt/reviewed-001")
        value.update(changes)
        return value

    def validate(self, value, path="outputs/research/requests/finish-test-001.json"):
        return module.validate_request(path, value)

    def test_completion_is_scoped_to_existing_run(self):
        result = self.validate(self.request())
        self.assertEqual(result["action"], "finish")
        self.assertFalse(result["skip_gemini"])

    def test_push_requires_one_new_request_file_only(self):
        sha = "a" * 40
        path = "outputs/research/requests/finish-test-001.json"
        for change, allowed in (("A\t" + path, True), ("M\t" + path, False),
                                ("A\t" + path + "\nA\tREADME.md", False),
                                ("A\toutputs/research/requests/results/result.json", False),
                                ("M\tREADME.md", False)):
            with self.subTest(change=change), mock.patch.object(
                module, "run", return_value=SimpleNamespace(stdout=change)):
                if allowed:
                    self.assertEqual(module.push_request_path(sha), path)
                else:
                    with self.assertRaises(ValueError):
                        module.push_request_path(sha)

    def test_reviewed_chatgpt_digest_input_stays_under_the_same_source_run(self):
        path = self.request()["source_directory"] + "/chatgpt/digest_evidence.json"
        result = self.validate(self.request(digest_provider="chatgpt", digest_evidence_path=path))
        self.assertEqual(result["digest_evidence_path"], path)
        self.assertNotEqual(module.digest(result), module.digest(self.validate(self.request())))
        for invalid in ("../other.json", path.replace("/chatgpt/", "/chatgpt/../../"), path + "\\bad"):
            with self.subTest(path=invalid), self.assertRaises(ValueError):
                self.validate(self.request(digest_evidence_path=invalid))
        for provider in ("gemini", "skip", "bad", []):
            with self.subTest(provider=provider), self.assertRaises(ValueError):
                self.validate(self.request(digest_provider=provider, digest_evidence_path=path))
        with self.assertRaisesRegex(ValueError, "requires saved evidence"):
            self.validate(self.request(digest_provider="chatgpt"))

    def test_old_request_does_not_gain_default_provider_keys_or_change_its_identity(self):
        result = self.validate(self.request())
        self.assertNotIn("digest_provider", result)
        self.assertNotIn("digest_evidence_path", result)

    def test_requires_explicit_enablement(self):
        for enabled in (False, None, "true", 1):
            with self.subTest(enabled=enabled), self.assertRaises(ValueError):
                self.validate(self.request(enabled=enabled))

    def test_collection_actions_rejected(self):
        for action in ("collect", "source", "run", "restart", ""):
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.validate(self.request(action=action))

    def test_unrelated_paths_rejected(self):
        for field in ("source_directory", "evidence_path", "research_log_path", "output_directory"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.validate(self.request(**{field: "../../arbitrary"}))

    def test_request_identity_and_path(self):
        for path in ("outputs/research/requests/results/test.json", "../test.json",
                     "outputs/research/requests/different.json"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.validate(self.request(), path)

    def test_request_id_is_immutable_for_deduplication(self):
        first = self.validate(self.request())
        second = self.validate(self.request(skip_gemini=True))
        self.assertNotEqual(module.digest(first), module.digest(second))
        self.assertEqual(module.digest(first), module.digest(dict(reversed(list(first.items())))))

    def test_self_test_does_not_require_live_inputs(self):
        value = self.request(action="self_test")
        value.pop("evidence_path")
        value.pop("research_log_path")
        value.pop("output_directory")
        self.assertEqual(self.validate(value)["action"], "self_test")

    def test_imported_replay_only_retries_remote_verification(self):
        request = self.validate(self.request())
        prior = dict(status="IMPORTED", request_sha256=module.digest(request))
        commit = "a" * 40
        original = Path.cwd()
        with tempfile.TemporaryDirectory() as temporary:
            try:
                os.chdir(temporary)
                request_path = Path("outputs/research/requests/finish-test-001.json")
                request_path.parent.mkdir(parents=True)
                request_path.write_text(json.dumps(request))
                with mock.patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_dispatch",
                                                   "REQUEST_PATH_INPUT": str(request_path)}), \
                     mock.patch.object(module, "output"), \
                     mock.patch.object(module, "run", side_effect=[
                         SimpleNamespace(stdout=""), SimpleNamespace(stdout=commit + "\n")]), \
                     mock.patch.object(module.subprocess, "run", return_value=SimpleNamespace(
                         returncode=0, stdout=json.dumps(prior))):
                    module.prepare()
                with mock.patch.object(module, "run") as runner:
                    module.execute()
                    runner.assert_not_called()
                with mock.patch.object(module, "run") as runner, \
                     mock.patch.object(module, "output") as writer:
                    module.publish()
                    runner.assert_not_called()
                    writer.assert_called_once_with(commit=commit)
            finally:
                os.chdir(original)

    def test_internal_resume_metadata_does_not_change_request_identity(self):
        request = self.validate(self.request())
        resumed = dict(request, _resume_commit="a" * 40)
        self.assertEqual(module.digest(request), module.digest(resumed))

    def test_final_receipt_must_match_request(self):
        original = Path.cwd()
        with tempfile.TemporaryDirectory() as temporary:
            try:
                os.chdir(temporary)
                request = self.validate(self.request())
                module.PREPARED.write_text(json.dumps(request))
                receipt = Path("outputs/research/full_runs/39392576802.json")
                receipt.parent.mkdir(parents=True)
                receipt.write_text(json.dumps(dict(run_id="39392576802",
                    request_id="wrong", output_directory=request["output_directory"], complete=True)))
                with self.assertRaises(ValueError):
                    module.finalize()
            finally:
                os.chdir(original)


if __name__ == "__main__":
    unittest.main()
