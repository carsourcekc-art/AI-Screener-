import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("publisher", Path(__file__).resolve().parents[1] / "scripts/publish_research_outputs.py")
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class PublicationTests(unittest.TestCase):
    def test_pending_request_ownership_requires_exact_saved_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / 'outputs/research/source_requests/results/request1.json'
            path.parent.mkdir(parents=True)
            pending = {'request_id': 'request1', 'complete': False}
            state = {'active_run': pending, 'full_run_process': {'active_run': pending}}
            with self.assertRaises(ValueError):
                publisher.validate_run_owner(root, state, '123', 'test')
            result = dict(status='DISPATCHED', request_id='request1', source_run_id='123', code_branch='test')
            path.write_text(json.dumps(result))
            publisher.validate_run_owner(root, state, '123', 'test')
            for field, value in [('source_run_id', '456'), ('request_id', 'other'), ('code_branch', 'other'), ('status', 'DISPATCHING')]:
                path.write_text(json.dumps({**result, field: value}))
                with self.assertRaises(ValueError):
                    publisher.validate_run_owner(root, state, '123', 'test')
            path.write_text(json.dumps(result))
            state['full_run_process']['active_run'] = {'run_id': '456', 'complete': False}
            with self.assertRaises(ValueError):
                publisher.validate_run_owner(root, state, '123', 'test')

    def test_dirty_runner_remote_advance_and_idempotent_handoff(self):
        self.exercise(True)

    def test_source_only_save_is_complete_and_has_download_links(self):
        self.exercise(False)

    def test_partial_csv_is_published_without_claiming_source_completion(self):
        self.exercise(False, partial=True)

    def exercise(self, enabled, partial=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote, runner, other = [root / p for p in ("remote", "runner", "other")]
            def git(path, *args):
                return publisher.git(path, *args)
            subprocess.check_call(["git", "init", "--bare", str(remote)], stdout=subprocess.DEVNULL)
            subprocess.check_call(["git", "clone", str(remote), str(runner)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            git(runner, "config", "user.name", "Test")
            git(runner, "config", "user.email", "test@example.com")
            (runner / "docs").mkdir(); (runner / "state").mkdir()
            (runner / "docs/SCREENER_STATE.json").write_text('{"active_run": null, "full_run_process": {"active_run": null}}')
            (runner / "state/news_api_usage.json").write_text('{}')
            git(runner, "add", "."); git(runner, "commit", "-m", "seed")
            branch = git(runner, "branch", "--show-current").decode().strip()
            git(runner, "push", "origin", branch)
            subprocess.check_call(["git", "clone", str(remote), str(other)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            git(other, "config", "user.name", "Test"); git(other, "config", "user.email", "test@example.com")
            (other / "launcher.json").write_text('{}')
            git(other, "add", "."); git(other, "commit", "-m", "launcher confirmation"); git(other, "push", "origin", branch)
            output = runner / "outputs/research/2026-10-29/123"
            output.mkdir(parents=True)
            data = b'Ticker\nABC\n'
            csv_name = "partial_screener.csv" if partial else "screener.csv"
            (output / csv_name).write_bytes(data)
            hashes = {}
            for name in ("extended.csv", "chatgpt_work_queue.json", "chatgpt_evidence_template.json"):
                value = data if name.endswith('.csv') else b'{}'
                (output / name).write_bytes(value); hashes[name] = hashlib.sha256(value).hexdigest()
            (output / "manifest.json").write_text(json.dumps(hashes))
            display_data = b'Ticker,Price\nABC,3.00\n'
            details_data = b'Ticker,Price Source\nABC,fixture\n'
            display_exports = {}
            for name, value in (("finviz.csv", display_data), ("screener_details.csv", details_data)):
                (output / name).write_bytes(value)
                display_exports[name] = {"sha256": hashlib.sha256(value).hexdigest(), "rows": 1}
            (output / "source_delivery.json").write_text(json.dumps(dict(run_id="123", csv=csv_name, kind="partial_source" if partial else "source", rows=1, sha256=hashlib.sha256(data).hexdigest(), gpt_research_enabled=enabled,
                primary_csv="finviz.csv", details_csv="screener_details.csv", display_exports=display_exports)))
            (runner / "state/news_api_usage.json").write_text('{"used": 2}')
            result = publisher.publish(runner, "123", branch)
            self.assertEqual(result['status'], 'PARTIAL_SOURCE_SAVED' if partial else 'READY_FOR_GPT' if enabled else 'GPT_DISABLED')
            self.assertEqual(result['complete'], not enabled and not partial)
            self.assertIn('/actions/runs/123', result['run_url'])
            self.assertIn('/raw/', result['csv_download_url'])
            self.assertTrue(result['primary_csv_download_url'].endswith('/123/finviz.csv'))
            self.assertTrue(result['details_csv_url'].endswith('/123/screener_details.csv'))
            self.assertEqual(git(runner, "show", "origin/" + branch + ":state/news_api_usage.json"), b'{"used": 2}')
            self.assertEqual((runner / "state/news_api_usage.json").read_text(), '{"used": 2}')
            self.assertEqual(git(runner, "show", "origin/" + branch + ":launcher.json"), b'{}')
            self.assertEqual(result, publisher.publish(runner, "123", branch))
            (output / "finviz.csv").write_bytes(b'Ticker\nOTHER\n')
            with self.assertRaisesRegex(ValueError, 'Display CSV hash mismatch'):
                publisher.publish(runner, "123", branch)
            (output / "finviz.csv").write_bytes(display_data)
            (output / csv_name).write_bytes(b'Ticker\nCHANGED\n')
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                publisher.publish(runner, "123", branch)


if __name__ == '__main__':
    unittest.main()
