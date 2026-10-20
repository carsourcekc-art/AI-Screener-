"""Completion requests cannot start collection or use unrelated files."""
import importlib.util
from pathlib import Path
import unittest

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


if __name__ == "__main__":
    unittest.main()
