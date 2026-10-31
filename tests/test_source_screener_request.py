import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location("source_screener_request", Path(__file__).parents[1] / "scripts/source_screener_request.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SourceLaunchTests(unittest.TestCase):
    def request(self, **changes):
        value = dict(enabled=True, action="collect", authorization="new_collection",
                     request_id="source-test-001", target=500)
        value.update(changes)
        return value

    def validate(self, value):
        return module.validate_request("outputs/research/source_requests/source-test-001.json", value)

    def test_explicit_source_request_allowed(self):
        for target in (25, 50, 100, 200, 500):
            with self.subTest(target=target):
                self.assertEqual(self.validate(self.request(target=target))["target"], target)

    def test_implicit_or_wrong_targets_rejected(self):
        for changes in ({"enabled": 1}, {"enabled": False}, {"authorization": ""},
                        {"target": "500"}, {"target": 20}, {"target": True},
                        {"target": 50.0}, {"target": 501}, {"action": "finish"},
                        {"unknown_flag": True}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.validate(self.request(**changes))

    def test_path_cannot_select_arbitrary_file(self):
        with self.assertRaises(ValueError):
            module.validate_request("../source-test-001.json", self.request())

    def test_push_requires_one_new_request_file_only(self):
        sha = "a" * 40
        path = "outputs/research/source_requests/source-test-001.json"
        for change, allowed in (("A\t" + path, True), ("M\t" + path, False),
                                ("A\t" + path + "\nM\tREADME.md", False),
                                ("A\toutputs/research/source_requests/results/result.json", False),
                                ("M\tREADME.md", False)):
            with self.subTest(change=change), mock.patch.object(
                module, "run", return_value=SimpleNamespace(stdout=change)):
                if allowed:
                    self.assertEqual(module.push_request_path(sha), path)
                else:
                    with self.assertRaises(ValueError):
                        module.push_request_path(sha)

    def test_incomplete_source_run_blocks_recollection(self):
        for state in ({"active_run": {"run_id": "39392576802", "complete": False}},
                      {"full_run_process": {"active_run": {"run_id": "39392576802"}}},
                      {"active_run": {"user_hold": "User said stop"}}):
            with self.subTest(state=state), self.assertRaises(ValueError):
                module.ensure_no_unfinished_run(state)
        module.ensure_no_unfinished_run({"active_run": {"run_id": "12345678", "complete": True}})

    def test_internal_metadata_does_not_change_request_identity(self):
        value = self.request()
        self.assertEqual(module.digest(value), module.digest(dict(value, _new=False)))

    def test_network_error_is_never_reposted(self):
        value = dict(self.request(), _new=True)
        with mock.patch.object(module, "PREPARED", SimpleNamespace(read_text=lambda: json.dumps(value))), \
             mock.patch.object(module, "find_run", return_value=None), \
             mock.patch.object(module, "read_current_state", return_value={}), \
             mock.patch.object(module, "api", side_effect=RuntimeError("Unknown delivery")) as api, \
             mock.patch.object(module, "write_result"):
            with self.assertRaises(RuntimeError):
                module.dispatch()
            self.assertEqual(api.call_count, 1)
            self.assertEqual(api.call_args.args[0], "POST")

    def test_dispatch_preserves_authorized_target(self):
        for target in (25, 50, 100, 200, 500):
            value = dict(self.request(target=target), _new=True)
            existing = dict(id=123456789, html_url="https://github.com/example/run")
            with self.subTest(target=target), \
                 mock.patch.object(module, "PREPARED", SimpleNamespace(read_text=lambda: json.dumps(value))), \
                 mock.patch.object(module, "find_run", side_effect=[None, existing]), \
                 mock.patch.object(module, "read_current_state", return_value={}), \
                 mock.patch.object(module, "api") as api, \
                 mock.patch.object(module, "write_result"):
                module.dispatch()
                api.assert_called_once_with(
                    "POST", "actions/workflows/research-screener.yml/dispatches",
                    {"ref": module.target_branch(), "inputs": {"target": str(target), "request_id": value["request_id"]}})

    def test_existing_run_is_recovered_without_new_dispatch(self):
        value = dict(self.request(), _new=False)
        existing = dict(id=123456789, html_url="https://github.com/example/run")
        with mock.patch.object(module, "PREPARED", SimpleNamespace(read_text=lambda: json.dumps(value))), \
             mock.patch.object(module, "find_run", return_value=existing), \
             mock.patch.object(module, "api") as api, \
             mock.patch.object(module, "write_result") as save:
            module.dispatch()
            api.assert_not_called()
            self.assertEqual(save.call_args.kwargs["source_run_id"], "123456789")

    def test_prior_unconfirmed_intent_never_repeats_collection(self):
        value = dict(self.request(), _new=False)
        with mock.patch.object(module, "PREPARED", SimpleNamespace(read_text=lambda: json.dumps(value))), \
             mock.patch.object(module, "find_run", return_value=None), \
             mock.patch.object(module, "api") as api, \
             mock.patch.object(module, "write_result"):
            with self.assertRaises(RuntimeError):
                module.dispatch()
            api.assert_not_called()

    def test_top_level_and_nested_holds_block_source_collection(self):
        for state in ({"user_hold": "Stop"},
                      {"full_run_process": {"user_hold": True}},
                      {"full_run_process": {"approval": {"user_hold": "Wait"}}},
                      {"tasks": [{"current": {"user_hold": True}}]}):
            with self.subTest(state=state), self.assertRaises(ValueError):
                module.ensure_no_unfinished_run(state)
        module.ensure_no_unfinished_run({"user_hold": None, "nested": [{"user_hold": False}]})

    def test_hold_added_after_prepare_prevents_post(self):
        value = dict(self.request(), _new=True)
        with mock.patch.object(module, "PREPARED", SimpleNamespace(read_text=lambda: json.dumps(value))), \
             mock.patch.object(module, "find_run", return_value=None), \
             mock.patch.object(module, "read_current_state",
                               return_value={"full_run_process": {"user_hold": "New hold"}}) as state, \
             mock.patch.object(module, "api") as api, \
             mock.patch.object(module, "write_result"):
            with self.assertRaises(ValueError):
                module.dispatch()
            state.assert_called_once()
            api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
