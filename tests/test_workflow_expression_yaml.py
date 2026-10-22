"""Guard the source-launch run title against YAML comment truncation."""

from pathlib import Path
import unittest

try:
    import yaml
except ImportError:
    yaml = None


WORKFLOW = Path(__file__).parents[1] / ".github/workflows/research-screener.yml"
EXPECTED_RUN_NAME = (
    "${{ inputs.request_id && format('Screener request {0}', inputs.request_id) "
    "|| format('Research Screener Validation #{0}', github.run_number) }}"
)


class WorkflowExpressionYamlTests(unittest.TestCase):
    def assert_run_name(self, value):
        # Source launch recovery matches the request title exactly. Preserve
        # both that branch and the numbered manual-run fallback.
        self.assertEqual(value, EXPECTED_RUN_NAME)
        self.assertEqual(value.count("${{"), 1)
        self.assertEqual(value.count("}}"), 1)
        self.assertTrue(value.endswith("}}"))

    def test_run_name_uses_literal_comment_safe_folded_scalar(self):
        # Always runs with the standard library: the # in the fallback title
        # must live inside a block scalar, not an unquoted YAML plain scalar.
        lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
        index = next(i for i, line in enumerate(lines) if line.startswith("run-name:"))
        self.assertEqual(lines[index], "run-name: >-")
        block = []
        for line in lines[index + 1:]:
            if not line.strip() or not line.startswith("  "):
                break
            block.append(line.strip())
        self.assert_run_name(" ".join(block))

    @unittest.skipIf(yaml is None, "Optional PyYAML parser unavailable; scalar guard still runs")
    def test_run_name_survives_yaml_parse_with_balanced_expression(self):
        data = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        self.assert_run_name(data["run-name"])
        self.assertEqual(set(data["on"]), {"workflow_dispatch"})


if __name__ == "__main__":
    unittest.main()
