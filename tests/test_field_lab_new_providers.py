from pathlib import Path
import json

import pytest

from screener.field_lab_providers import Provider


@pytest.mark.parametrize("name,model", [
    ("cerebras", "qwen-3.8-27b"),
    ("mistral", "mistral-small-latest"),
    ("openrouter", "meta-llama/llama-3.3-70b-instruct:free"),
])
def test_new_chat_adapter_builds_bounded_request(tmp_path: Path, name: str, model: str):
    p = Provider(name, {"model": model}, tmp_path)
    assert p._configuration_error == ""
    payload = p._payload("saved evidence", {"max_output_tokens": 256})
    assert payload["model"] == model
    assert payload["max_tokens"] == 256
    assert payload["messages"][0]["content"] == "saved evidence"


def test_openrouter_paid_model_is_rejected(tmp_path: Path):
    p = Provider("openrouter", {"model": "vendor/paid-model"}, tmp_path)
    assert p._configuration_error


def test_nvidia_pending_without_id_is_not_success_or_retried(tmp_path: Path):
    class Response:
        status_code = 202
        headers = {}
        def json(self):
            return {}
    class Session:
        def post(self, *args, **kwargs):
            assert kwargs["timeout"] == 120
            return Response()
    p = Provider("nvidia", {"timeout_seconds": 120}, tmp_path, session=Session())
    result = p._http_attempt("test", {"max_output_tokens": 16}, "fake", 120)
    assert result["status"] == "NVIDIA_PENDING_UNSUPPORTED"
    assert result["retry_kind"] == "NONE"


def test_nvidia_pending_polls_are_bounded_and_counted(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-key")
    class Clock:
        now = 1798000000.0
        def __call__(self):
            return self.now
        def sleep(self, seconds):
            self.now += seconds
    class Response:
        def __init__(self, code, body):
            self.status_code, self.body, self.headers = code, body, {}
        def json(self):
            return self.body
    class Session:
        def __init__(self):
            self.posts = 0
            self.gets = 0
        def post(self, *args, **kwargs):
            self.posts += 1
            return Response(202, {"requestId": "12345678-1234-4234-8234-123456789abc"})
        def get(self, url, **kwargs):
            self.gets += 1
            assert url == "https://integrate.api.nvidia.com/v1/status/12345678-1234-4234-8234-123456789abc"
            return Response(200, {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "usage": {"total_tokens": 3}})
    clock, session = Clock(), Session()
    p = Provider("nvidia", {"max_requests": 3, "min_interval_seconds": 1}, tmp_path,
                 session=session, clock=clock, sleep=clock.sleep)
    result = p.call("saved evidence", "ticker")
    assert result["status"] == "OK"
    assert (session.posts, session.gets) == (1, 1)
    assert json.loads((tmp_path / "provider_usage_nvidia.json").read_text())["request_attempts"] == 2
