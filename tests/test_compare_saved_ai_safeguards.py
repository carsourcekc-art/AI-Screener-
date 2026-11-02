import importlib.util
import json
import shutil
import uuid
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'compare_saved_ai.py'


class FakeResponse:
    def __init__(self, status_code, body, headers=None):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self.text = body if isinstance(body, str) else json.dumps(body)
        self.headers = headers or {}
        self._body = json.loads(self.text) if isinstance(body, str) else body

    def json(self):
        return self._body


@pytest.fixture
def comparison_module(tmp_path, monkeypatch):
    request_id = 'test-' + uuid.uuid4().hex
    request_path = tmp_path / 'request.json'
    request_path.write_text(json.dumps({
        'request_id': request_id,
        'source_directory': 'unused',
        'cutoff': '2026-11-01',
        'provider_budget_seconds': 650,
    }))
    monkeypatch.setenv('COMPARISON_REQUEST', str(request_path))
    spec = importlib.util.spec_from_file_location('compare_saved_ai_safeguards', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.OUT = tmp_path / 'out'
    module.OUT.mkdir()
    yield module
    shutil.rmtree(module.ROOT / 'outputs' / 'ai_comparisons' / request_id, ignore_errors=True)


def test_daily_tpd_429_is_terminal_and_short_retry_after_does_not_retry(comparison_module, monkeypatch):
    module = comparison_module
    calls = []
    sleeps = []
    body = {
        'error': {
            'message': 'Rate limit reached for tokens per day (TPD): Limit 200000, Used 200000, Requested 1172'
        }
    }
    response = FakeResponse(429, body, {
        'Retry-After': '8',
        'x-ratelimit-reset-tokens': '1m26.4s',
    })

    def fake_post(*args, **kwargs):
        calls.append(kwargs)
        return response

    monkeypatch.setattr(module.requests, 'post', fake_post)
    monkeypatch.setattr(module.time, 'sleep', sleeps.append)
    provider = module.Provider('groq', 'openai/gpt-oss-120b', 'fake-key', 'https://example.invalid', 0)

    first = provider.call('bounded digest input', 'digest_1')
    second = provider.call('another digest input', 'digest_2')

    assert first['status'] == 'DAILY_TOKEN_QUOTA_EXHAUSTED'
    assert first['quota_scope'] == 'TPD'
    assert first['retry_decision'] == 'TERMINAL_FOR_PROVIDER_RUN'
    assert first['retry_after_ignored'] is True
    assert second['status'] == 'DAILY_TOKEN_QUOTA_EXHAUSTED'
    assert second['retry_decision'] == 'BLOCKED_AFTER_DAILY_QUOTA'
    assert len(calls) == 1
    assert not [delay for delay in sleeps if delay > 0]

    receipts = json.loads((module.OUT / 'groq_receipts.json').read_text())
    assert len(receipts) == 1
    assert receipts[0]['quota_scope'] == 'TPD'


def test_tpm_429_waits_for_longer_token_reset_before_retry(comparison_module, monkeypatch):
    module = comparison_module
    calls = []
    sleeps = []
    responses = [
        FakeResponse(429, {'error': {'message': 'Limit reached for tokens per minute (TPM)'}}, {
            'Retry-After': '8',
            'x-ratelimit-reset-tokens': '1m',
        }),
        FakeResponse(200, {
            'choices': [{'message': {'content': 'ok'}, 'finish_reason': 'stop'}],
            'usage': {'total_tokens': 12},
        }),
    ]

    def fake_post(*args, **kwargs):
        calls.append(kwargs)
        return responses.pop(0)

    monkeypatch.setattr(module.requests, 'post', fake_post)
    monkeypatch.setattr(module.time, 'sleep', sleeps.append)
    provider = module.Provider('groq', 'openai/gpt-oss-120b', 'fake-key', 'https://example.invalid', 0)

    result = provider.call('bounded digest input', 'digest_1')

    assert result['status'] == 'OK'
    assert len(calls) == 2
    assert 60 in sleeps
    receipts = json.loads((module.OUT / 'groq_receipts.json').read_text())
    assert receipts[0]['quota_scope'] == 'TPM'
    assert receipts[0]['retry_decision'] == 'RETRY_AFTER_TPM_RESET'


def test_groq_browser_search_is_disabled_while_text_digest_remains(comparison_module, monkeypatch):
    module = comparison_module
    calls = []
    sleeps = []
    answer = {'digests': [{'ticker': 'ABC', 'digest': 'Raised full-year guidance [ABC-1]'}]}
    response = FakeResponse(200, {
        'choices': [{'message': {'content': json.dumps(answer)}, 'finish_reason': 'stop'}],
        'usage': {'total_tokens': 30},
    })

    def fake_post(*args, **kwargs):
        calls.append(kwargs)
        return response

    monkeypatch.setattr(module.requests, 'post', fake_post)
    monkeypatch.setattr(module.time, 'sleep', sleeps.append)
    provider = module.Provider('groq', 'openai/gpt-oss-120b', 'fake-key', 'https://example.invalid', 0)

    disabled = provider.call('browser-search prompt', 'search_1', search=True)
    assert disabled['status'] == 'DISABLED_UNBOUNDED_BROWSER'
    assert 'provider-enforced limits' in disabled['reason']
    assert calls == []

    summary, rows = module.benchmark(provider, {
        'ABC': [{'evidence_id': 'ABC-1', 'title': 'Guidance increased'}],
    }, [{'ticker': 'ABC', 'field': 'Offering/Dilution Flag'}])

    assert len(calls) == 1
    assert 'tools' not in calls[0]['json']
    assert 'tool_choice' not in calls[0]['json']
    assert rows[0]['status'] == 'VALID_FORMAT_AND_REFERENCES'
    assert summary['web_research_status'] == 'DISABLED_UNBOUNDED_BROWSER'
    assert summary['search_company_assignments'] == 1
    candidate = json.loads((module.OUT / 'groq_research_candidates.json').read_text())
    assert candidate[0]['response']['status'] == 'DISABLED_UNBOUNDED_BROWSER'
    assert candidate[0]['response']['reason']
