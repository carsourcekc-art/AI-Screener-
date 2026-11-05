import json
import socket
from pathlib import Path
from unittest.mock import patch

import pytest
import requests

from screener import field_lab_summary as mod


def prompt(windows):
    return 'Prompt\n\nEvidence JSON:\n' + json.dumps({'ticker': 'ABC', 'cutoff': '2026-10-30T23:59:59Z', 'windows': windows})


def window(field, url, title='Acme Announces New Product Launch', snippet='The company announced a new product.'):
    return {'field': field, 'evidence': [{'evidence_id': 'E1', 'url': url, 'title': title, 'source_summary': snippet}]}


class Response:
    def __init__(self, status=200, body=None):
        self.status_code = status
        self.body = body or {'ok': True, 'summary': 'Acme announced the new product.'}
    def json(self):
        return self.body


class Session:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.trust_env = True
    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


def settings(maximum=30):
    return {'max_requests': maximum, 'min_interval_seconds': 0, 'timeout_seconds': 12,
            'provider_deadline_seconds': 60}


def test_summarize_caps_and_provenance(monkeypatch, tmp_path):
    monkeypatch.setenv('SUMMARIZE_API_KEY', 'not-a-real-secret')
    session = Session([Response(), Response()])
    p = mod.SummarizeFreeProvider(settings(2), tmp_path, session)
    windows = [window('Digest 1w', 'https://a.example/1'), window('Digest 2w', 'https://a.example/2'), window('Digest 3w', 'https://a.example/3')]
    result = p.call(prompt(windows), 'run')
    body = json.loads(result['text'])
    assert len(session.calls) == 2
    assert len(body['digests']) == 2
    assert body['field_failures']['Digest 3w'] == 'REQUEST_BUDGET_EXHAUSTED'
    assert result['details']['Digest 1w']['method'] == 'URL_SUMMARY_UNVERIFIED'
    assert body['digests'][0]['digest'].endswith('[E1]')
    assert session.calls[0][1]['json']['kind'] == 'url'
    assert session.calls[0][1]['timeout'] == 12
    assert session.calls[0][1]['allow_redirects'] is False


def test_summarize_429_stops_future_fields_and_resume(monkeypatch, tmp_path):
    monkeypatch.setenv('SUMMARIZE_API_KEY', 'not-a-real-secret')
    session = Session([Response(429)])
    cases = [window('Digest 1w', 'https://a.example/1'), window('Digest 2w', 'https://a.example/2')]
    p = mod.SummarizeFreeProvider(settings(), tmp_path, session)
    result = json.loads(p.call(prompt(cases), 'first')['text'])
    assert result['field_failures'] == {'Digest 1w': 'QUOTA_EXHAUSTED', 'Digest 2w': 'QUOTA_EXHAUSTED'}
    assert len(session.calls) == 1
    p2 = mod.SummarizeFreeProvider(settings(), tmp_path, Session([]))
    assert json.loads(p2.call(prompt(cases), 'resume')['text'])['field_failures'] == result['field_failures']


def test_timeout_is_not_retried_and_same_url_uses_cache(monkeypatch, tmp_path):
    monkeypatch.setenv('SUMMARIZE_API_KEY', 'not-a-real-secret')
    session = Session([requests.Timeout('timeout')])
    cases = [window('Digest 1w', 'https://a.example/1'), window('Digest 2w', 'https://a.example/1')]
    p = mod.SummarizeFreeProvider(settings(), tmp_path, session)
    result = json.loads(p.call(prompt(cases), 'first')['text'])
    assert len(session.calls) == 1
    assert set(result['field_failures'].values()) == {'REQUEST_OUTCOME_UNKNOWN'}
    assert mod.SummarizeFreeProvider(settings(), tmp_path, Session([])).call(prompt(cases), 'resume')['attempts'] == 0


def test_local_article_and_cached_text(tmp_path):
    url = 'https://a.example/article'
    html = '<title>Acme Announces New Product Launch</title><nav>Ad junk</nav><article><p>Acme announced a new product launch today. The company said it expects a broad rollout across multiple markets next month.</p></article>'
    with patch.object(mod, '_fetch_pinned', return_value=(200, '', html)) as fetch:
        p = mod.LocalSummaryProvider(settings(), tmp_path)
        r = p.call(prompt([window('Digest 1w', url), window('Digest 2w', url)]), 'run')
    parsed = json.loads(r['text'])
    assert fetch.call_count == 1
    assert len(parsed['digests']) == 2
    assert all('Ad junk' not in row['digest'] for row in parsed['digests'])
    assert r['details']['Digest 1w']['method'] == 'ARTICLE_TEXT'


def test_local_redirect_and_unmatched_title_fall_back(tmp_path):
    with patch.object(mod, '_fetch_pinned', side_effect=[(301, 'https://other.example/', ''), (200, '', '<title>Generic news portal</title><article>' + ('content ' * 40) + '</article>')]):
        p = mod.LocalSummaryProvider(settings(), tmp_path)
        r = p.call(prompt([window('Digest 1w','https://a.example/1'), window('Digest 2w','https://a.example/2',snippet='')]), 'run')
    assert r['details']['Digest 1w']['fetch_status'] == 'REDIRECT_NOT_FOLLOWED'
    assert r['details']['Digest 1w']['method'] == 'SOURCE_SNIPPET'
    assert r['details']['Digest 2w']['fetch_status'] == 'TITLE_MISMATCH'
    assert r['details']['Digest 2w']['method'] == 'HEADLINE_ONLY'


def test_nonpublic_addresses_rejected():
    record = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 443))]
    with patch.object(mod.socket, 'getaddrinfo', return_value=record), pytest.raises(ValueError, match='NONPUBLIC'):
        mod._public_endpoint('https://example.com/path')
