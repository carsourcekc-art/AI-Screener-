import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location('field_lab_request', Path(__file__).resolve().parents[1] / 'scripts/field_lab_request.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class RequestTest(unittest.TestCase):
    def test_request_has_hard_spend_caps(self):
        root = Path(__file__).resolve().parents[1]
        config = json.loads((root / 'config/field_lab/digest_ten_template.json').read_text())
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            path = home / 'outputs/field_test_requests/fieldlab-20261103T000001Z.json'
            path.parent.mkdir(parents=True)
            config.update(enabled=True, test_id='fieldlab-20261103T000001Z', output_directory='outputs/field_tests/fieldlab-20261103T000001Z')
            path.write_text(json.dumps(config))
            self.assertEqual(module.validate_request(home, str(path.relative_to(home)))['max_tickers'], 10)
            config['provider_settings']['groq']['max_requests'] = 13
            path.write_text(json.dumps(config))
            with self.assertRaisesRegex(ValueError, 'spending cap'):
                module.validate_request(home, str(path.relative_to(home)))

    def test_request_rejects_path_traversal(self):
        with self.assertRaises(ValueError):
            module.validate_request(Path('.'), 'outputs/field_test_requests/../other.json')

    def test_launch_rejects_a_request_with_a_code_change(self):
        with patch.dict(module.os.environ, {'BEFORE_SHA': 'a' * 40, 'GITHUB_SHA': 'b' * 40}):
            with patch.object(module.subprocess, 'run', return_value=SimpleNamespace(stdout='A\toutputs/field_test_requests/fieldlab-20261103T000001Z.json\nM\tsrc/code.py\n')):
                with self.assertRaisesRegex(ValueError, 'own commit'):
                    module.prepare(Path('.'))

    def test_record_rejects_output_symlink(self):
        config = json.loads((Path(__file__).resolve().parents[1] / 'config/field_lab/digest_ten_template.json').read_text())
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as outside:
            root = Path(folder)
            relative = 'outputs/field_test_requests/fieldlab-20261103T000003Z.json'
            path = root / relative
            path.parent.mkdir(parents=True)
            config.update(enabled=True, test_id='fieldlab-20261103T000003Z', output_directory='outputs/field_tests/fieldlab-20261103T000003Z')
            path.write_text(json.dumps(config))
            output = root / config['output_directory']
            output.parent.mkdir(parents=True)
            output.symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'symlink'):
                module.record(root, relative)
            self.assertFalse((Path(outside) / 'run_receipt.json').exists())

    def test_corrupt_summary_and_usage_still_record_failure(self):
        root = Path(__file__).resolve().parents[1]
        config = json.loads((root / 'config/field_lab/digest_ten_template.json').read_text())
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            relative = 'outputs/field_test_requests/fieldlab-20261103T000002Z.json'
            path = home / relative
            path.parent.mkdir(parents=True)
            config.update(enabled=True, test_id='fieldlab-20261103T000002Z', output_directory='outputs/field_tests/fieldlab-20261103T000002Z')
            path.write_text(json.dumps(config))
            output = home / config['output_directory']
            output.mkdir(parents=True)
            (output / 'summary.json').write_text('{broken')
            (output / 'provider_usage_nvidia.json').write_text('{broken')
            register = home / module.REGISTER
            register.parent.mkdir(parents=True)
            register.write_text('# Register\n')
            module.record(home, relative)
            receipt = json.loads((output / 'run_receipt.json').read_text())
            self.assertEqual(receipt['status'], 'SUMMARY_UNREADABLE')
            self.assertEqual(receipt['provider_usage']['nvidia']['status'], 'USAGE_LEDGER_UNREADABLE')
            self.assertIn('Isolated test', register.read_text())
