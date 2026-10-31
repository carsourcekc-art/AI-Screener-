import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "validate_source_inputs", Path(__file__).parents[1] / "scripts/validate_source_inputs.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ValidateSourceInputsTests(unittest.TestCase):
    def test_all_supported_sizes_are_preserved(self):
        for target in ("25", "50", "100", "200", "500"):
            with self.subTest(target=target):
                self.assertEqual(module.validate_inputs(target, "fresh-001", "16")["target"], int(target))

    def test_bad_targets_fail_instead_of_defaulting_to_500(self):
        for target in ("", "abc", "101", "100.0", "100'", "100; echo bad", "-100"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                module.validate_inputs(target, "fresh-001", "16")

    def test_request_id_is_required_and_safe(self):
        for request_id in ("", "../run", "x\nrun", "x" * 101):
            with self.subTest(request_id=request_id), self.assertRaises(ValueError):
                module.validate_inputs("100", request_id, "16")

    def test_bad_budget_rejected(self):
        for budget in ("", "0", "33", "1.5", "unlimited"):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                module.validate_inputs("100", "fresh-001", budget)


if __name__ == "__main__":
    unittest.main()
