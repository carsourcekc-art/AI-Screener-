"""Bounded article summary adapters for the isolated field comparison.

The local route pins each request to a checked public IP and strips page chrome.
All outputs retain their source evidence IDs and remain pending factual review.
"""
from __future__ import annotations

from contextlib import contextmanager
from html import unescape
from html.parser import HTMLParser
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import tempfile
import time
from urllib.parse import urljoin, urlsplit

import certifi
import requests
import urllib3

ENDPOINT = 'https://summarize.free/api/v1/summarize/'
_MARKER = '\n\nEvidence JSON:\n'
_MAX_BYTES = 1024 * 1024


def _payload(prompt):
    if not isinstance(prompt, str) or _MARKER not in prompt:
        raise ValueError('Missing pinned evidence')
    obj = json.loads(prompt.split(_MARKER, 1)[1])
    if not isinstance(obj, dict) or not isinstance(obj.get('windows'), list):
        raise ValueError('Invalid pinned evidence')
    return obj


def _short(text, limit):
    text = re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]*>', ' ', str(text or '')))).strip()
    if not text:
        return ''
    # Preserve whole sentences when practical. Never cut a source ID.
    sentences = re.split(r'(?<=[.!?])\s+', text)
    kept = ''
    for sentence in sentences:
        candidate = (kept + ' ' + sentence).strip()
        if len(candidate) > limit:
            break
        kept = candidate
        if len(kept) >= 90:
            break
    if kept:
        return kept
    return text[:limit].rsplit(' ', 1)[0].rstrip(' ,;:') + '…' if len(text) > limit else text


def _result(text='', status='OK', attempts=0, started=None, error='', usage=None):
    return {'status': status, 'text': text, 'attempts': attempts,
            'seconds': round(time.monotonic() - started, 3) if started else 0,
            'usage': usage or {}, 'rate_limits': {}, 'error': error}


class _Ledger:
    def __init__(self, name, settings, output_directory):
        self.name = name
        self.path = Path(output_directory) / f'provider_usage_{name}.json'
        self.lock = self.path.with_suffix('.lock')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.maximum = max(1, min(100, int(settings.get('max_requests', 30))))
        self.delay = max(0, float(settings.get('min_interval_seconds', 1)))
        self.timeout = max(1, min(180, float(settings.get('timeout_seconds', 45))))
        self.deadline = max(1, min(1800, float(settings.get('provider_deadline_seconds', 1800))))

    @contextmanager
    def _locked(self):
        with self.lock.open('a+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.path.exists():
                try:
                    state = json.loads(self.path.read_text(encoding='utf-8'))
                    if not isinstance(state, dict) or not isinstance(state.get('items'), dict) or not isinstance(state.get('request_attempts'), int):
                        raise ValueError('bad ledger')
                except (ValueError, OSError, TypeError):
                    raise ValueError('LEDGER_INVALID')
            else:
                state = {'version': 1, 'provider': self.name, 'request_attempts': 0,
                         'reserved_token_upper_bound': 0, 'actual_usage_tokens': 0,
                         'effective_local_caps': {'max_requests': self.maximum},
                         'last_request': 0, 'started_epoch': time.time(), 'items': {}}
            yield state
            fd, tmp = tempfile.mkstemp(prefix='.summary-ledger-', dir=str(self.path.parent))
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as out:
                    json.dump(state, out, ensure_ascii=False)
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(tmp, self.path)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)

    def reserve(self, key):
        while True:
            with self._locked() as state:
                previous = state['items'].get(key)
                if previous is not None:
                    return previous, False
                if state.get('blocked_status'):
                    return {'status': state['blocked_status']}, False
                if time.time() - state.get('started_epoch', time.time()) >= self.deadline:
                    return {'status': 'PROVIDER_DEADLINE_EXCEEDED'}, False
                if state['request_attempts'] >= min(self.maximum, int(state.get('effective_local_caps', {}).get('max_requests', self.maximum))):
                    return {'status': 'REQUEST_BUDGET_EXHAUSTED'}, False
                wait = max(0, float(state.get('last_request', 0)) + self.delay - time.time())
                if wait <= 0:
                    state['request_attempts'] += 1
                    state['last_request'] = time.time()
                    state['items'][key] = {'status': 'REQUEST_OUTCOME_UNKNOWN'}
                    return None, True
            time.sleep(min(wait, 5))

    def finish(self, key, status, text='', extra=None):
        with self._locked() as state:
            state['items'][key] = {'status': status, 'text': text, **(extra or {})}
            if status in {'QUOTA_EXHAUSTED', 'HTTP_401', 'HTTP_403'} and self.name == 'summarize':
                state['blocked_status'] = status


def _id_for(item):
    value = item.get('evidence_id', '')
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,79}', value):
        raise ValueError('Invalid source ID')
    return value


def _wrap(ticker, values, failures, started, attempts, method_counts, details):
    result = _result(json.dumps({'digests': values, 'field_failures': failures}, ensure_ascii=False),
                     attempts=attempts, started=started,
                     error='; '.join(f'{k}:{v}' for k, v in method_counts.items())[:950],
                     usage={'requests': attempts})
    result['details'] = details
    return result


class SummarizeFreeProvider:
    """One URL request per field. No retries after a request may have started."""
    def __init__(self, settings, output_directory, session=None):
        self.ledger = _Ledger('summarize', settings, output_directory)
        self.session = session or requests.Session()
        self.session.trust_env = False
        self.key_env = settings.get('key_env', 'SUMMARIZE_API_KEY')
        if self.key_env != 'SUMMARIZE_API_KEY' or settings.get('endpoint', ENDPOINT) != ENDPOINT:
            raise ValueError('Unexpected summary provider configuration')

    def call(self, prompt, label):
        started = time.monotonic()
        data = _payload(prompt)
        token = os.getenv(self.key_env, '').strip()
        if not token:
            return _result(status='MISSING_CREDENTIAL', started=started)
        values, failures, attempts, counts, details = [], {}, 0, {}, {}
        for window in data['windows']:
            evidence = window.get('evidence') or []
            if not evidence:
                continue
            item = evidence[0]
            field = window['field']
            evidence_id = _id_for(item)
            url = item.get('url', '')
            details[field] = {'evidence_id': evidence_id, 'url': url, 'method': 'URL_SUMMARY_UNVERIFIED'}
            if not isinstance(url, str) or urlsplit(url).scheme not in ('http', 'https') or not urlsplit(url).hostname:
                failures[field] = 'INVALID_ARTICLE_URL'
                continue
            key = hashlib.sha256(('url:' + url).encode()).hexdigest()
            try:
                cached, allowed = self.ledger.reserve(key)
                if allowed:
                    attempts += 1
                    try:
                        response = self.session.post(ENDPOINT, headers={'Authorization': 'Bearer ' + token,
                                                     'Content-Type': 'application/json'},
                            json={'kind': 'url', 'mode': 'tldr', 'lang': 'en', 'input': url},
                            timeout=self.ledger.timeout, allow_redirects=False)
                        status_code = response.status_code
                        if status_code != 200:
                            status = 'QUOTA_EXHAUSTED' if status_code == 429 else f'HTTP_{status_code}'
                            self.ledger.finish(key, status)
                            cached = {'status': status}
                        else:
                            raw = response.json()
                            summary = raw.get('summary') if isinstance(raw, dict) and raw.get('ok') is True else ''
                            summary = _short(summary, max(1, 298 - len(evidence_id)))
                            if not summary:
                                self.ledger.finish(key, 'EMPTY_RESPONSE')
                                cached = {'status': 'EMPTY_RESPONSE'}
                            else:
                                self.ledger.finish(key, 'OK', summary)
                                cached = {'status': 'OK', 'text': summary}
                    except (requests.RequestException, ValueError, TypeError):
                        self.ledger.finish(key, 'REQUEST_OUTCOME_UNKNOWN')
                        cached = {'status': 'REQUEST_OUTCOME_UNKNOWN'}
                details[field]['status'] = cached.get('status', 'REQUEST_ERROR')
                if cached.get('status') != 'OK':
                    failures[field] = cached.get('status', 'REQUEST_ERROR')
                    continue
                summary = _short(cached.get('text', ''), max(1, 298 - len(evidence_id)))
                if summary:
                    values.append({'ticker': data['ticker'], 'field': field,
                                   'digest': f'{summary} [{evidence_id}]'})
                    counts['URL_SUMMARY_UNVERIFIED'] = counts.get('URL_SUMMARY_UNVERIFIED', 0) + 1
                else:
                    failures[field] = 'EMPTY_RESPONSE'
            except (ValueError, OSError, TypeError):
                failures[field] = 'LEDGER_INVALID'
        return _wrap(data['ticker'], values, failures, started, attempts, counts, details)


class _ArticleParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocked = 0
        self.article_depth = 0
        self.title_depth = 0
        self.article = []
        self.body = []
        self.title = []

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style', 'noscript', 'nav', 'header', 'footer', 'aside', 'form', 'svg'}:
            self.blocked += 1
        if tag in {'article', 'main'}:
            self.article_depth += 1
        if tag == 'title':
            self.title_depth += 1
        if tag in {'p', 'br', 'li', 'h1', 'h2', 'h3'}:
            self.body.append(' ')
            if self.article_depth:
                self.article.append(' ')

    def handle_endtag(self, tag):
        if tag in {'script', 'style', 'noscript', 'nav', 'header', 'footer', 'aside', 'form', 'svg'} and self.blocked:
            self.blocked -= 1
        if tag in {'article', 'main'} and self.article_depth:
            self.article_depth -= 1
        if tag == 'title' and self.title_depth:
            self.title_depth -= 1

    def handle_data(self, data):
        if self.title_depth:
            self.title.append(data)
        if not self.blocked and not self.title_depth:
            self.body.append(data + ' ')
            if self.article_depth:
                self.article.append(data + ' ')


def _words(text):
    return set(re.findall(r'[a-z0-9]{4,}', str(text or '').lower()))


def _looks_matching(expected, title):
    a, b = _words(expected), _words(title)
    if not a or not b:
        return False
    return len(a & b) >= min(3, len(a)) and len(a & b) >= min(2, len(b))


def _public_endpoint(url):
    parsed = urlsplit(url)
    if parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('INVALID_URL')
    if parsed.port not in (None, 80 if parsed.scheme == 'http' else 443):
        raise ValueError('INVALID_PORT')
    host = parsed.hostname.encode('idna').decode('ascii')
    addresses = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == 'https' else 80),
                                   type=socket.SOCK_STREAM)
    ips = []
    for entry in addresses:
        ip = ipaddress.ip_address(entry[4][0])
        if not ip.is_global:
            raise ValueError('NONPUBLIC_ADDRESS')
        if str(ip) not in ips:
            ips.append(str(ip))
    if not ips:
        raise ValueError('NO_PUBLIC_ADDRESS')
    return parsed, host, ips[0]


def _fetch_pinned(url, timeout):
    parsed, host, ip = _public_endpoint(url)
    port = parsed.port or (443 if parsed.scheme == 'https' else 80)
    options = {'timeout': urllib3.Timeout(connect=min(timeout, 5), read=timeout), 'retries': False}
    if parsed.scheme == 'https':
        pool = urllib3.HTTPSConnectionPool(ip, port, cert_reqs='CERT_REQUIRED', ca_certs=certifi.where(),
                                         assert_hostname=host, server_hostname=host, **options)
    else:
        pool = urllib3.HTTPConnectionPool(ip, port, **options)
    path = parsed.path or '/'
    if parsed.query:
        path += '?' + parsed.query
    try:
        response = pool.urlopen('GET', path, headers={'Host': host, 'User-Agent': 'AI-Screener/1.0',
                                  'Accept': 'text/html', 'Accept-Encoding': 'identity'},
                                redirect=False, preload_content=False, retries=False)
        try:
            status = response.status
            if status in {301, 302, 303, 307, 308}:
                return status, response.headers.get('Location', ''), ''
            if status != 200:
                return status, '', ''
            content_type = response.headers.get('Content-Type', '').lower()
            if 'text/html' not in content_type and 'application/xhtml+xml' not in content_type:
                return 415, '', ''
            chunks, size = [], 0
            while True:
                chunk = response.read(65536, decode_content=True)
                if not chunk:
                    break
                size += len(chunk)
                if size > _MAX_BYTES:
                    return 413, '', ''
                chunks.append(chunk)
            return status, '', b''.join(chunks).decode('utf-8', errors='replace')
        finally:
            response.release_conn()
    finally:
        pool.close()


class LocalSummaryProvider:
    """Get article text with bounded public requests, otherwise use saved source text."""
    ledger_name = 'github'

    def __init__(self, settings, output_directory):
        self.ledger = _Ledger(self.ledger_name, settings, output_directory)
        self.engine = 'sentence_extractive'

    def _summarize_text(self, text):
        return _short(text, 1200)

    def call(self, prompt, label):
        started = time.monotonic()
        data = _payload(prompt)
        values, failures, attempts, counts, details = [], {}, 0, {}, {}
        for window in data['windows']:
            evidence = window.get('evidence') or []
            if not evidence:
                continue
            item, field = evidence[0], window['field']
            evidence_id = _id_for(item)
            url = item.get('url', '')
            key = hashlib.sha256(('fetch:' + url).encode()).hexdigest()
            summary, method = '', ''
            try:
                cached, allowed = self.ledger.reserve(key)
                if allowed:
                    attempts += 1
                    # Redirects are deliberately not followed: each new destination
                    # needs fresh validation and its own separately reserved call.
                    try:
                        code, location, html = _fetch_pinned(url, self.ledger.timeout)
                        if code in {301, 302, 303, 307, 308} and location:
                            status = 'REDIRECT_NOT_FOLLOWED'
                        elif code != 200:
                            status = f'HTTP_{code}'
                        else:
                            parser = _ArticleParser()
                            parser.feed(html)
                            actual_title = ' '.join(parser.title)
                            extracted = ''.join(parser.article)
                            if not _looks_matching(item.get('title'), actual_title):
                                status = 'TITLE_MISMATCH'
                            elif len(extracted.strip()) < 120:
                                status = 'ARTICLE_TEXT_UNAVAILABLE'
                            else:
                                summary = self._summarize_text(extracted)
                                status = 'OK' if summary else 'ARTICLE_TEXT_UNAVAILABLE'
                        self.ledger.finish(key, status, summary)
                        cached = {'status': status, 'text': summary}
                    except (ValueError, OSError, urllib3.exceptions.HTTPError, socket.gaierror):
                        self.ledger.finish(key, 'ARTICLE_FETCH_FAILED')
                        cached = {'status': 'ARTICLE_FETCH_FAILED'}
                if cached.get('status') == 'OK':
                    summary, method = cached.get('text', ''), 'ARTICLE_TEXT'
            except (ValueError, OSError, TypeError):
                cached = {'status': 'LEDGER_INVALID'}
            if not summary:
                summary = str(item.get('source_summary') or '').strip()
                method = 'SOURCE_SNIPPET' if summary else 'HEADLINE_ONLY'
                if not summary:
                    summary = str(item.get('title') or '').strip()
            details[field] = {'evidence_id': evidence_id, 'url': url, 'method': method,
                              'fetch_status': cached.get('status', 'REQUEST_ERROR'),
                              'summarizer': self.engine}
            summary = _short(summary, max(1, 298 - len(evidence_id)))
            if summary:
                values.append({'ticker': data['ticker'], 'field': field,
                               'digest': f'{summary} [{evidence_id}]'})
                counts[method] = counts.get(method, 0) + 1
            else:
                failures[field] = 'NO_USABLE_TEXT'
        return _wrap(data['ticker'], values, failures, started, attempts, counts, details)


class SumySummaryProvider(LocalSummaryProvider):
    """Local extractive summarizer; no external API or credential is used."""
    ledger_name = 'sumy'

    def __init__(self, settings, output_directory):
        super().__init__(settings, output_directory)
        self.engine = 'sumy_lexrank'
        self.sumy_available = True

    def _summarize_text(self, text):
        try:
            from sumy.nlp.tokenizers import Tokenizer
            from sumy.parsers.plaintext import PlaintextParser
            from sumy.summarizers.lex_rank import LexRankSummarizer
            parser = PlaintextParser.from_string(text, Tokenizer('english'))
            sentences = list(LexRankSummarizer()(parser.document, 3))
            return _short(' '.join(str(sentence) for sentence in sentences), 1200)
        except (ImportError, LookupError, ValueError):
            # Missing Sumy or tokenizer data is recorded in the receipt while the
            # normal source snippet/headline fallback remains available.
            self.sumy_available = False
            return ''
