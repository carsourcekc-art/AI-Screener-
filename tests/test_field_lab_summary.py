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


def test_summarize_skips_one_rejected_url_but_stops_after_service_error(monkeypatch, tmp_path):
    monkeypatch.setenv('SUMMARIZE_API_KEY', 'not-a-real-secret')
    session = Session([Response(422), Response(), Response(503)])
    cases = [window(f'Digest {n}w', f'https://a.example/{n}') for n in range(1, 5)]
    provider = mod.SummarizeFreeProvider(settings(), tmp_path, session)
    result = json.loads(provider.call(prompt(cases), 'run')['text'])
    assert result['field_failures'] == {'Digest 1w': 'HTTP_422', 'Digest 3w': 'HTTP_503', 'Digest 4w': 'HTTP_503'}
    assert [row['field'] for row in result['digests']] == ['Digest 2w']
    assert len(session.calls) == 3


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
    with patch.object(mod, '_fetch_pinned', side_effect=[(311, 'http://other.example/', ''), (200, 'https://a.example/2', '<title>Generic news portal</title><article>' + ('content ' * 40) + '</article>')]):
        p = mod.LocalSummaryProvider(settings(), tmp_path)
        r = p.call(prompt([window('Digest 1w','https://a.example/1'), window('Digest 2w','https://a.example/2',snippet='')]), 'run')
    assert r['details']['Digest 1w']['fetch_status'] == 'HTTPS_DOWNGRADE_BLOCKED'
    assert r['details']['Digest 1w']['method'] == 'SOURCE_SNIPPET'
    assert r['details']['Digest 2w']['fetch_status'] == 'TITLE_MISMATCH'
    assert r['details']['Digest 2w']['method'] == 'HEADLINE_ONLY'


def test_local_named_publisher_content_has_article_provenance(tmp_path):
    url = 'https://publisher.example/story'
    html = ('<title>Acme Announces New Product Launch</title><nav>Subscribe now</nav>'
            '<div class="article-body"><p>Acme announced a new product launch today. '
            'The company said the product will ship to customers in several markets next month.</p>'
            '<p>Executives discussed the launch during an event on Tuesday.</p></div>')
    with patch.object(mod, '_fetch_pinned', return_value=(200, '', html)):
        r = mod.LocalSummaryProvider(settings(), tmp_path).call(
            prompt([window('Digest 1w', url)]), 'run')
    detail = r['details']['Digest 1w']
    assert detail['fetch_status'] == 'OK'
    assert detail['method'] == 'ARTICLE_TEXT'
    assert detail['extraction_method'] == 'NAMED_CONTENT'
    assert 'Subscribe now' not in json.loads(r['text'])['digests'][0]['digest']


def test_redirect_destination_is_recorded_but_never_fetched(tmp_path):
    with patch.object(mod, '_fetch_pinned', return_value=(310, 'http://127.0.0.1/admin', '')) as fetch:
        r = mod.LocalSummaryProvider(settings(), tmp_path).call(
            prompt([window('Digest 1w', 'https://publisher.example/story')]), 'run')
    assert fetch.call_count == 1
    detail = r['details']['Digest 1w']
    assert detail['fetch_status'] == 'REDIRECT_DESTINATION_REJECTED'
    assert detail['redirect_location_not_followed'] == 'http://127.0.0.1/admin'
    assert detail['method'] == 'SOURCE_SNIPPET'


def test_sumy_failure_is_explicit_and_falls_back(tmp_path):
    provider = mod.SumySummaryProvider(settings(), tmp_path)
    provider._summarize_text = lambda text: ''
    html = '<title>Acme Announces New Product Launch</title><article><p>' + ('Acme product launch details. ' * 12) + '</p></article>'
    with patch.object(mod, '_fetch_pinned', return_value=(200, '', html)):
        result = provider.call(prompt([window('Digest 1w', 'https://publisher.example/story')]), 'run')
    detail = result['details']['Digest 1w']
    assert detail['fetch_status'] == 'SUMMARIZER_UNAVAILABLE'
    assert detail['method'] == 'SOURCE_SNIPPET'
    assert detail['summarizer'] == 'sumy_lexrank'


def test_nonpublic_addresses_rejected():
    record = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 443))]
    with patch.object(mod.socket, 'getaddrinfo', return_value=record), pytest.raises(ValueError, match='NONPUBLIC'):
        mod._public_endpoint('https://example.com/path')


def test_fetch_follows_public_redirects_with_validation_per_hop():
    class WireResponse:
        def __init__(self, status, headers=None, body=b''):
            self.status, self.headers, self.body = status, headers or {}, body
        def read(self, size, decode_content=True):
            value, self.body = self.body, b''
            return value
        def release_conn(self):
            pass

    class Pool:
        calls = []
        responses = [WireResponse(302, {'Location': 'https://cdn.example/story'}),
                     WireResponse(200, {'Content-Type': 'text/html'}, b'<article>story</article>')]
        def __init__(self, *args, **kwargs):
            pass
        def urlopen(self, method, path, **kwargs):
            self.calls.append((method, path, kwargs))
            return self.responses.pop(0)
        def close(self):
            pass

    checked = []
    def public(url):
        from urllib.parse import urlsplit
        parsed = urlsplit(url)
        checked.append(url)
        return parsed, parsed.hostname, '93.184.216.34'

    Pool.calls, Pool.responses = [], [WireResponse(302, {'Location': 'https://cdn.example/story'}),
                                      WireResponse(200, {'Content-Type': 'text/html'}, b'<article>story</article>')]
    with patch.object(mod, '_public_endpoint', side_effect=public), \
            patch.object(mod.urllib3, 'HTTPSConnectionPool', Pool):
        status, final_url, body, http_hops = mod._fetch_pinned('https://publisher.example/story', 5)
    assert status == 200
    assert final_url == 'https://cdn.example/story'
    assert body == '<article>story</article>'
    assert len(Pool.calls) == 2
    assert http_hops == 2
    assert all(call[2]['redirect'] is False for call in Pool.calls)
    assert 'https://cdn.example/story' in checked


def test_fetch_blocks_https_downgrade():
    class WireResponse:
        status = 302
        headers = {'Location': 'http://publisher.example/story'}
        def release_conn(self):
            pass

    class Pool:
        calls = 0
        def __init__(self, *args, **kwargs):
            pass
        def urlopen(self, *args, **kwargs):
            type(self).calls += 1
            return WireResponse()
        def close(self):
            pass

    from urllib.parse import urlsplit
    with patch.object(mod, '_public_endpoint', side_effect=lambda url: (urlsplit(url), 'publisher.example', '93.184.216.34')), \
            patch.object(mod.urllib3, 'HTTPSConnectionPool', Pool):
        status, destination, _, http_hops = mod._fetch_pinned('https://publisher.example/story', 5)
    assert status == 311
    assert destination == 'http://publisher.example/story'
    assert Pool.calls == 1
    assert http_hops == 1
