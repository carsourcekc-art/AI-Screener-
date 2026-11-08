import json
import time
from pathlib import Path

import pytest
import requests

from screener.field_lab_providers import Provider


class FakeResponse:
    def __init__(self, status_code, body, headers=None):
        self.status_code = status_code
        self._body = body
        self.headers = headers or {}
        self.text = body if isinstance(body, str) else json.dumps(body)

    def json(self):
        if isinstance(self._body, str):
            return json.loads(self._body)
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class FakeClock:
    def __init__(self, now=1_798_000_000.0):
        self.now = now
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def settings(name="nvidia", **overrides):
    values = {
        "model": {
            "nvidia": "openai/gpt-oss-20b",
            "groq": "openai/gpt-oss-20b",
            "gemini": "gemini-3.1-flash-lite",
        }[name],
        "key_env": {"nvidia": "NVIDIA_API_KEY", "groq": "GROQ_API_KEY", "gemini": "GEMINI_API_KEY"}[name],
        "min_interval_seconds": 0,
        "max_requests": 12,
        "max_attempts_per_call": 2,
        "max_input_chars": 14000,
        "max_output_tokens": 20,
        "max_total_tokens": 100000,
        "timeout_seconds": 60,
        "provider_deadline_seconds": 1800,
    }
    values.update(overrides)
    return values


def chat_response(text="{\"digest\":\"Raised guidance\"}", usage=9):
    return FakeResponse(200, {
        "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 4, "completion_tokens": usage - 4, "total_tokens": usage},
    })


def read_ledger(path, provider="nvidia"):
    return json.loads((Path(path) / f"provider_usage_{provider}.json").read_text())


def test_openai_style_provider_uses_only_plain_text_json_payload_and_persists_success(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-secret")
    session = FakeSession([chat_response()])
    provider = Provider("nvidia", settings(), tmp_path, session=session)

    result = provider.call("Summarize evidence [ABC-1]", "ABC")

    assert result["status"] == "OK"
    assert result["text"] == '{"digest":"Raised guidance"}'
    assert result["usage"]["total_tokens"] == 9
    assert result["attempts"] == 1
    url, request = session.calls[0]
    assert url == "https://integrate.api.nvidia.com/v1/chat/completions"
    assert request["json"]["model"] == "openai/gpt-oss-20b"
    assert request["json"]["reasoning_effort"] == "low"
    assert "tools" not in request["json"]
    assert "tool_choice" not in request["json"]
    assert "search" not in request["json"]
    assert request["allow_redirects"] is False
    ledger = read_ledger(tmp_path)
    assert ledger["request_attempts"] == 1
    assert ledger["reserved_token_upper_bound"] == len("Summarize evidence [ABC-1]") + 20
    assert ledger["actual_usage_tokens"] == 9
    assert "fixture-secret" not in (tmp_path / "provider_usage_nvidia.json").read_text()


def test_groq_completion_limit_is_integer_even_when_resumed_ledger_has_float(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fixture-secret")
    session = FakeSession([chat_response()])
    ledger = {
        "version": 1,
        "provider": "groq",
        "run_started_epoch": time.time(),
        "deadline_epoch": time.time() + 1800,
        "effective_local_caps": {**settings("groq", max_output_tokens=2048), "min_interval_seconds": 65.0, "timeout_seconds": 55.0,
                                 "max_output_tokens": 2048.0},
        "request_attempts": 0,
        "reserved_token_upper_bound": 0,
        "actual_usage_tokens": 0,
        "calls": {},
        "attempt_receipts": [],
    }
    (tmp_path / "provider_usage_groq.json").write_text(json.dumps(ledger))
    provider = Provider("groq", settings("groq", timeout_seconds=120, max_output_tokens=2048), tmp_path, session=session)
    result = provider.call("Summarize evidence [ABC-1]", "ABC")
    assert result["status"] == "OK"
    payload = session.calls[0][1]["json"]
    assert payload["max_completion_tokens"] == 2048
    assert type(payload["max_completion_tokens"]) is int
    assert read_ledger(tmp_path, "groq")["effective_local_caps"]["max_output_tokens"] == 2048


def test_provider_timeout_can_be_extended_for_nvidia(tmp_path):
    provider = Provider("nvidia", settings(timeout_seconds=120), tmp_path)
    assert provider._requested_limits["timeout_seconds"] == 120


def test_resume_returns_saved_output_without_another_http_attempt(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-secret")
    session = FakeSession([chat_response()])
    first = Provider("nvidia", settings(), tmp_path, session=session)
    original = first.call("Same prompt", "ABC")

    resumed = Provider("nvidia", settings(), tmp_path, session=session).call("Same prompt", "ABC")

    assert original["status"] == resumed["status"] == "OK"
    assert resumed["text"] == original["text"]
    assert resumed["resumed"] is True
    assert resumed["attempts"] == 0
    assert len(session.calls) == 1
    assert read_ledger(tmp_path)["request_attempts"] == 1


def test_request_and_token_caps_persist_across_provider_instances(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-secret")
    session = FakeSession([chat_response(), chat_response()])
    config = settings(max_requests=1)
    first = Provider("nvidia", config, tmp_path, session=session)
    assert first.call("prompt one", "one")["status"] == "OK"
    second = Provider("nvidia", config, tmp_path, session=session)

    result = second.call("prompt two", "two")

    assert result["status"] == "REQUEST_BUDGET_EXHAUSTED"
    assert len(session.calls) == 1

    token_dir = tmp_path / "token-capped"
    token_dir.mkdir()
    token_session = FakeSession([chat_response()])
    tiny = Provider("nvidia", settings(max_total_tokens=24), token_dir, session=token_session)
    assert tiny.call("prompt with enough bytes", "large")["status"] == "TOKEN_BUDGET_EXHAUSTED"
    assert token_session.calls == []
    assert not (token_dir / "provider_usage_nvidia.json").exists()


def test_minute_429_retains_the_longer_reset_for_a_different_call(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-secret")
    clock = FakeClock()
    session = FakeSession([
        FakeResponse(429, {"error": {"message": "tokens per minute limit reached"}}, {
            "Retry-After": "8",
            "x-ratelimit-reset-tokens": "1m",
        }),
        chat_response(usage=12),
    ])
    provider = Provider("nvidia", settings(), tmp_path, session=session, sleep=clock.sleep, clock=clock)

    result = provider.call("bounded digest prompt", "ABC")

    assert result["status"] == "RATE_LIMITED_MINUTE"
    assert result["attempts"] == 1
    assert len(session.calls) == 1
    assert provider.call("bounded digest prompt", "XYZ")["status"] == "OK"
    assert len(session.calls) == 2
    assert 60 in clock.sleeps
    ledger = read_ledger(tmp_path)
    assert ledger["request_attempts"] == 2
    assert ledger["reserved_token_upper_bound"] == 2 * (len("bounded digest prompt") + 20)
    assert ledger["actual_usage_tokens"] == 12


def test_unknown_429_blocks_the_provider_for_the_run(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fixture-secret")
    response = FakeResponse(429, {"error": {"message": "Rate limit reached"}}, {"Retry-After": "1"})
    session = FakeSession([response, chat_response()])
    provider = Provider("groq", settings("groq"), tmp_path, session=session)

    first = provider.call("prompt one", "one")
    second = Provider("groq", settings("groq"), tmp_path, session=session).call("prompt two", "two")

    assert first["status"] == "UNKNOWN_429_STOPPED"
    assert second["status"] == "UNKNOWN_429_STOPPED"
    assert len(session.calls) == 1
    assert read_ledger(tmp_path, "groq")["blocked_status"] == "UNKNOWN_429_STOPPED"


def test_daily_quota_429_is_terminal_even_with_short_retry_after(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fixture-secret")
    response = FakeResponse(429, {
        "error": {"message": "tokens per day (TPD) quota exhausted"},
    }, {"Retry-After": "2", "x-ratelimit-reset-tokens": "1m"})
    session = FakeSession([response, chat_response()])
    clock = FakeClock()
    provider = Provider("groq", settings("groq"), tmp_path, session=session, sleep=clock.sleep, clock=clock)

    result = provider.call("prompt one", "one")
    blocked = provider.call("prompt two", "two")

    assert result["status"] == blocked["status"] == "DAILY_TOKEN_QUOTA_EXHAUSTED"
    assert result["attempts"] == 1
    assert session.calls and len(session.calls) == 1
    assert clock.sleeps == []


def test_transient_503_retains_retry_after_for_a_different_call(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-secret")
    clock = FakeClock()
    session = FakeSession([
        FakeResponse(503, {"error": {"message": "temporarily unavailable"}}, {"Retry-After": "11"}),
        chat_response(),
    ])
    provider = Provider("nvidia", settings(), tmp_path, session=session, sleep=clock.sleep, clock=clock)

    result = provider.call("prompt", "ABC")

    assert result["status"] == "HTTP_503"
    assert result["attempts"] == 1
    assert len(session.calls) == 1
    assert provider.call("prompt", "XYZ")["status"] == "OK"
    assert 11 in clock.sleeps


@pytest.mark.parametrize('status', [401, 403, 429, 503])
def test_cohort_stops_after_first_http_error(status, tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-secret")
    clock = FakeClock()
    session = FakeSession([FakeResponse(status, {'error': {'message': 'minute rate limit'}}), chat_response()])
    provider = Provider("nvidia", settings(), tmp_path, session=session, sleep=clock.sleep,
                        clock=clock, stop_on_http_error=True)
    first = provider.call("prompt", "ABC")
    blocked = provider.call("another prompt", "XYZ")
    assert first['status'] == blocked['status']
    assert len(session.calls) == 1
    assert read_ledger(tmp_path)['blocked_status'] == first['status']


def test_groq_gpt_oss_payload_uses_low_reasoning_and_no_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fixture-secret")
    session = FakeSession([chat_response()])
    provider = Provider("groq", settings("groq"), tmp_path, session=session)

    result = provider.call("prompt", "ABC")

    assert result["status"] == "OK"
    payload = session.calls[0][1]["json"]
    assert payload["model"] == "openai/gpt-oss-20b"
    assert payload["reasoning_effort"] == "low"
    assert payload["max_completion_tokens"] == 20
    assert "tools" not in payload


def test_openai_style_list_content_is_combined_as_text(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-secret")
    session = FakeSession([FakeResponse(200, {
        "choices": [{
            "message": {"content": [{"type": "text", "text": "Part one"}, {"type": "text", "text": "Part two"}]},
            "finish_reason": "stop",
        }],
        "usage": {"total_tokens": 4},
    })])
    provider = Provider("nvidia", settings(), tmp_path, session=session)

    result = provider.call("prompt", "ABC")

    assert result["status"] == "OK"
    assert result["text"] == "Part one\nPart two"


def test_gemini_generate_content_is_host_and_model_bound_and_parses_usage(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture-secret")
    body = {
        "candidates": [{
            "content": {"parts": [{"text": '{"digest":"New contract [ABC-1]"}'}]},
            "finishReason": "STOP",
        }],
        "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 7, "totalTokenCount": 12},
    }
    session = FakeSession([FakeResponse(200, body)])
    provider = Provider("gemini", settings("gemini", model="gemini-3.1-flash-lite"), tmp_path, session=session)

    result = provider.call("Summarize [ABC-1]", "ABC")

    assert result["status"] == "OK"
    assert result["usage"]["totalTokenCount"] == 12
    assert session.calls[0][0] == (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.1-flash-lite:generateContent"
    )
    assert "tools" not in session.calls[0][1]["json"]


def test_gemini_compact_minute_quota_id_waits_before_a_different_call(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture-secret")
    clock = FakeClock()
    session = FakeSession([
        FakeResponse(429, {
            "error": {
                "message": "Quota exceeded",
                "details": [{"quotaId": "GenerateContentInputTokensPerMinutePerProject"}],
            },
        }, {"Retry-After": "4"}),
        FakeResponse(200, {
            "candidates": [{"content": {"parts": [{"text": '{"digest":"Guidance [ABC-1]"}'}]}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 4, "candidatesTokenCount": 3, "totalTokenCount": 7},
        }),
    ])
    provider = Provider(
        "gemini", settings("gemini"), tmp_path, session=session, sleep=clock.sleep, clock=clock
    )

    result = provider.call("bounded prompt", "ABC")

    assert result["status"] == "RATE_LIMITED_MINUTE"
    assert len(session.calls) == 1
    assert provider.call("another bounded prompt", "XYZ")["status"] == "OK"
    assert len(session.calls) == 2
    assert 4 in clock.sleeps


def test_gemini_compact_daily_quota_id_stops_even_with_retry_after(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture-secret")
    clock = FakeClock()
    session = FakeSession([
        FakeResponse(429, {
            "error": {
                "message": "Quota exceeded",
                "details": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel"}],
            },
        }, {"Retry-After": "4"}),
        chat_response(),
    ])
    provider = Provider(
        "gemini", settings("gemini"), tmp_path, session=session, sleep=clock.sleep, clock=clock
    )

    result = provider.call("bounded prompt", "ABC")

    assert result["status"] == "DAILY_TOKEN_QUOTA_EXHAUSTED"
    assert len(session.calls) == 1
    assert clock.sleeps == []


def test_redirect_response_is_final_and_not_followed(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-secret")
    session = FakeSession([
        FakeResponse(302, "redirect", {"Location": "https://example.invalid/collect"}),
        chat_response(),
    ])
    provider = Provider("nvidia", settings(), tmp_path, session=session)

    result = provider.call("prompt", "ABC")

    assert result["status"] == "HTTP_302"
    assert len(session.calls) == 1
    assert len(session.responses) == 1
    assert session.calls[0][1]["allow_redirects"] is False


@pytest.mark.parametrize("endpoint", [
    "https://example.com/v1/chat/completions",
    "http://integrate.api.nvidia.com/v1/chat/completions",
    "https://integrate.api.nvidia.com/v1/chat/completions?api_key=unsafe",
    "https://api.groq.com/openai/v1/chat/completions",
])
def test_unsafe_or_cross_provider_endpoint_is_rejected(tmp_path, monkeypatch, endpoint):
    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-secret")
    provider = Provider("nvidia", settings(endpoint=endpoint), tmp_path, session=FakeSession([]))
    result = provider.call("prompt", "ABC")
    assert result["status"] == "CONFIGURATION_ERROR"


def test_missing_key_malformed_response_and_timeout_are_safe(tmp_path, monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    session = FakeSession([])
    provider = Provider("nvidia", settings(), tmp_path, session=session)
    assert provider.call("prompt", "ABC")["status"] == "KEY_MISSING"
    assert session.calls == []

    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-secret")
    malformed_dir = tmp_path / "malformed"
    malformed = Provider(
        "nvidia",
        settings(),
        malformed_dir,
        session=FakeSession([FakeResponse(200, "not json")]),
    )
    assert malformed.call("prompt", "ABC")["status"] == "MALFORMED_RESPONSE"

    timeout_dir = tmp_path / "timeout"
    timeout_clock = FakeClock()
    timeout_session = FakeSession([
        requests.exceptions.ReadTimeout("timed out"),
        chat_response(),
    ])
    timeout = Provider(
        "nvidia",
        settings(max_attempts_per_call=2),
        timeout_dir,
        session=timeout_session,
        sleep=timeout_clock.sleep,
        clock=timeout_clock,
    )
    assert timeout.call("prompt", "ABC")["status"] == "REQUEST_OUTCOME_UNKNOWN"
    assert len(timeout_session.calls) == 1
    assert len(timeout_session.responses) == 1
    assert read_ledger(timeout_dir)["request_attempts"] == 1


def test_unfinished_http_attempt_is_not_replayed_after_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "fixture-secret")
    session = FakeSession([chat_response()])
    provider = Provider("nvidia", settings(), tmp_path, session=session)
    first = provider.call("prompt", "ABC")
    assert first["status"] == "OK"

    ledger_path = tmp_path / "provider_usage_nvidia.json"
    ledger = json.loads(ledger_path.read_text())
    call = next(iter(ledger["calls"].values()))
    call.pop("response")
    call["state"] = "in_flight"
    ledger_path.write_text(json.dumps(ledger))

    resumed = Provider("nvidia", settings(), tmp_path, session=session).call("prompt", "ABC")

    assert resumed["status"] == "INTERRUPTED_REQUEST_OUTCOME_UNKNOWN"
    assert len(session.calls) == 1


@pytest.mark.parametrize('code', ['json_validate_failed', 'context_length_exceeded'])
def test_groq_bad_ticker_does_not_stop_next_ticker(code, tmp_path, monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY', 'fixture-secret')
    clock = FakeClock()
    session = FakeSession([FakeResponse(400, {'error': {'code': code, 'message': 'bad prompt'}}), chat_response()])
    provider = Provider('groq', settings('groq'), tmp_path, session=session,
                        sleep=clock.sleep, clock=clock, stop_on_http_error=True)
    assert provider.call('prompt 1', 'ABC')['status'] == 'HTTP_400'
    assert provider.call('prompt 2', 'XYZ')['status'] == 'OK'
    assert len(session.calls) == 2
    assert not read_ledger(tmp_path, 'groq').get('blocked_status')

@pytest.mark.parametrize('code', ['invalid_api_key', 'model_not_found'])
def test_groq_account_or_configuration_error_still_stops(code, tmp_path, monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY', 'fixture-secret')
    clock = FakeClock()
    session = FakeSession([FakeResponse(400, {'error': {'code': code}}), chat_response()])
    provider = Provider('groq', settings('groq'), tmp_path, session=session,
                        sleep=clock.sleep, clock=clock, stop_on_http_error=True)
    assert provider.call('prompt 1', 'ABC')['status'] == 'HTTP_400'
    assert provider.call('prompt 2', 'XYZ')['status'] == 'HTTP_400'
    assert len(session.calls) == 1
    assert read_ledger(tmp_path, 'groq')['blocked_status'] == 'HTTP_400'

def test_openrouter_large_prompt_does_not_stop_other_tickers(tmp_path, monkeypatch):
    monkeypatch.setenv('OPENROUTER_API_KEY', 'fixture-secret')
    clock = FakeClock()
    session = FakeSession([FakeResponse(413, {'error': {'message': 'too large'}}), chat_response()])
    provider = Provider('openrouter', {'model':'openrouter/free','min_interval_seconds':0}, tmp_path,
                        session=session, sleep=clock.sleep, clock=clock, stop_on_http_error=True)
    assert provider.call('prompt 1','ABC')['status'] == 'HTTP_413'
    assert provider.call('prompt 2','XYZ')['status'] == 'OK'
    assert len(session.calls) == 2

def test_groq_json_error_with_long_generated_text_is_still_request_scoped(tmp_path, monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY', 'fixture-secret')
    clock = FakeClock()
    error = {'error': {'code': 'json_validate_failed', 'failed_generation': 'x' * 5000}}
    session = FakeSession([FakeResponse(400, error), chat_response()])
    provider = Provider('groq', settings('groq'), tmp_path, session=session,
                        sleep=clock.sleep, clock=clock, stop_on_http_error=True)
    assert provider.call('prompt 1', 'ABC')['status'] == 'HTTP_400'
    assert provider.call('prompt 2', 'XYZ')['status'] == 'OK'
    assert len(session.calls) == 2
