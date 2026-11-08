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
_MAX_REDIRECTS = 3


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
        self.maximum = max(1, min(600, int(settings.get('max_requests', 30))))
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

    def peek(self, key):
        with self._locked() as state:
            return state['items'].get(key)

    def reserve(self, key, before_attempt=None):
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
                    if before_attempt is not None:
                        denied = before_attempt()
                        if denied:
                            return {'status': denied}, False
                    state['request_attempts'] += 1
                    state['last_request'] = time.time()
                    state['items'][key] = {'status': 'REQUEST_OUTCOME_UNKNOWN'}
                    return None, True
            time.sleep(min(wait, 5))

    def finish(self, key, status, text='', extra=None):
        with self._locked() as state:
            state['items'][key] = {'status': status, 'text': text, **(extra or {})}
            http_status = int(status[5:]) if re.fullmatch(r'HTTP_\d{3}', status) else 0
            if self.name == 'summarize' and (
                status == 'QUOTA_EXHAUSTED' or http_status in {401, 402, 403, 429} or http_status >= 500
            ):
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
                     usage={'requests': attempts, 'url_fetch_attempts': attempts,
                            'http_hops': sum(int(item.get('http_hops', 0) or 0)
                                             for item in details.values())})
    result['details'] = details
    return result


class SummarizeFreeProvider:
    """One URL request per field. No retries after a request may have started."""
    def __init__(self, settings, output_directory, session=None, *, before_attempt=None, after_attempt=None):
        self.ledger = _Ledger('summarize', settings, output_directory)
        self.session = session or requests.Session()
        self.session.trust_env = False
        self.before_attempt = before_attempt
        self.after_attempt = after_attempt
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
            if not _public_url_shape(url):
                failures[field] = 'INVALID_ARTICLE_URL'
                continue
            key = hashlib.sha256(('url:' + url).encode()).hexdigest()
            try:
                cached, allowed = self.ledger.reserve(key, self.before_attempt)
                if allowed:
                    attempts += 1
                    status_code = None
                    headers = {}
                    try:
                        response = self.session.post(ENDPOINT, headers={'Authorization': 'Bearer ' + token,
                                                     'Content-Type': 'application/json'},
                            json={'kind': 'url', 'mode': 'tldr', 'lang': 'en', 'input': url},
                            timeout=self.ledger.timeout, allow_redirects=False)
                        status_code = response.status_code
                        headers = getattr(response, 'headers', {})
                        if status_code != 200:
                            status = 'QUOTA_EXHAUSTED' if status_code == 429 else f'HTTP_{status_code}'
                            self.ledger.finish(key, status)
                            cached = {'status': status}
                        else:
                            raw = response.json()
                            summary = raw.get('summary') if isinstance(raw, dict) and raw.get('ok') is True else ''
                            summary = _short(summary, max(1, 598 - len(evidence_id)))
                            if not summary:
                                self.ledger.finish(key, 'EMPTY_RESPONSE')
                                cached = {'status': 'EMPTY_RESPONSE'}
                            else:
                                self.ledger.finish(key, 'OK', summary)
                                cached = {'status': 'OK', 'text': summary}
                    except (requests.RequestException, ValueError, TypeError):
                        self.ledger.finish(key, 'REQUEST_OUTCOME_UNKNOWN')
                        cached = {'status': 'REQUEST_OUTCOME_UNKNOWN'}
                    finally:
                        if self.after_attempt:
                            self.after_attempt(status_code, headers)
                details[field]['status'] = cached.get('status', 'REQUEST_ERROR')
                if cached.get('status') != 'OK':
                    failures[field] = cached.get('status', 'REQUEST_ERROR')
                    continue
                summary = _short(cached.get('text', ''), max(1, 598 - len(evidence_id)))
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
    _BLOCKED = {'script', 'style', 'noscript', 'nav', 'header', 'footer', 'aside', 'form', 'svg', 'template'}
    _CONTENT_MARKERS = ('article-body', 'article-content', 'story-body', 'story-content',
                        'post-content', 'entry-content', 'article__body', 'story__body')

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocked = 0
        self.article_depth = 0
        self.semantic_depth = 0
        self.title_depth = 0
        self.blocked_tags = []
        self.element_stack = []
        self.article = []
        self.semantic = []
        self.body = []
        self.title = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in self._BLOCKED:
            self.blocked += 1
            self.blocked_tags.append(tag)
        if tag in {'article', 'main'}:
            self.article_depth += 1
        marker = ' '.join((attrs.get('class', ''), attrs.get('id', ''))).lower()
        marked = any(value in marker for value in self._CONTENT_MARKERS)
        if marked:
            self.semantic_depth += 1
        if tag not in {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link',
                       'meta', 'param', 'source', 'track', 'wbr'}:
            self.element_stack.append((tag, marked))
        if tag == 'title':
            self.title_depth += 1
        if tag in {'p', 'br', 'li', 'h1', 'h2', 'h3'}:
            self.body.append(' ')
            if self.article_depth:
                self.article.append(' ')
            if self.semantic_depth:
                self.semantic.append(' ')

    def handle_endtag(self, tag):
        if tag in self._BLOCKED and tag in self.blocked_tags:
            self.blocked_tags.remove(tag)
            self.blocked -= 1
        if tag in {'article', 'main'} and self.article_depth:
            self.article_depth -= 1
        if tag == 'title' and self.title_depth:
            self.title_depth -= 1
        for index in range(len(self.element_stack) - 1, -1, -1):
            if self.element_stack[index][0] == tag:
                removed = self.element_stack[index:]
                self.semantic_depth = max(0, self.semantic_depth - sum(marked for _, marked in removed))
                del self.element_stack[index:]
                break

    def handle_data(self, data):
        if self.title_depth:
            self.title.append(data)
        if not self.blocked and not self.title_depth:
            self.body.append(data + ' ')
            if self.article_depth:
                self.article.append(data + ' ')
            if self.semantic_depth:
                self.semantic.append(data + ' ')


def _words(text):
    return set(re.findall(r'[a-z0-9]{4,}', str(text or '').lower()))


def _looks_matching(expected, title):
    a, b = _words(expected), _words(title)
    if not a or not b:
        return False
    return len(a & b) >= min(3, len(a)) and len(a & b) >= min(2, len(b))


def _public_endpoint(url):
    if not isinstance(url, str) or len(url) > 4096 or any(ord(ch) < 32 for ch in url):
        raise ValueError('INVALID_URL')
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


def _public_url_shape(url):
    if not isinstance(url, str) or len(url) > 4096 or any(ord(ch) < 32 for ch in url):
        return False
    try:
        parts = urlsplit(url)
        host = (parts.hostname or '').lower().rstrip('.')
        if (parts.scheme not in {'http', 'https'} or not host or parts.username or parts.password
                or parts.port not in (None, 80 if parts.scheme == 'http' else 443)):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return '.' in host and not host.endswith(('.local', '.localhost', '.internal'))
    except ValueError:
        return False


def _fetch_pinned(url, timeout):
    current = url
    seen = set()
    http_hops = 0
    deadline = time.monotonic() + timeout
    for hop in range(_MAX_REDIRECTS + 1):
        if current in seen:
            return 310, current, '', http_hops
        seen.add(current)
        parsed, host, ip = _public_endpoint(current)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return 408, current, '', http_hops
        port = parsed.port or (443 if parsed.scheme == 'https' else 80)
        options = {'timeout': urllib3.Timeout(total=remaining, connect=min(remaining, 5)), 'retries': False}
        if parsed.scheme == 'https':
            pool = urllib3.HTTPSConnectionPool(ip, port, cert_reqs='CERT_REQUIRED', ca_certs=certifi.where(),
                                             assert_hostname=host, server_hostname=host, **options)
        else:
            pool = urllib3.HTTPConnectionPool(ip, port, **options)
        path = parsed.path or '/'
        if parsed.query:
            path += '?' + parsed.query
        try:
            http_hops += 1
            response = pool.urlopen('GET', path, headers={'Host': host, 'User-Agent': 'AI-Screener/1.0',
                                      'Accept': 'text/html', 'Accept-Encoding': 'identity'},
                                    redirect=False, preload_content=False, retries=False)
            try:
                status = response.status
                if status in {301, 302, 303, 307, 308}:
                    location = response.headers.get('Location', '')
                    if not location:
                        return status, '', '', http_hops
                    destination = urljoin(current, location)
                    try:
                        target = urlsplit(destination)
                        if target.scheme not in {'http', 'https'} or not target.hostname or target.username or target.password:
                            return 310, destination, '', http_hops
                        if parsed.scheme == 'https' and target.scheme != 'https':
                            return 311, destination, '', http_hops
                        # The next hop resolves DNS and pins the public IP before its request.
                    except (ValueError, UnicodeError):
                        return 310, destination, '', http_hops
                    if hop >= _MAX_REDIRECTS:
                        return 312, destination, '', http_hops
                    current = destination
                    continue
                if status != 200:
                    return status, current, '', http_hops
                content_type = response.headers.get('Content-Type', '').lower()
                if 'text/html' not in content_type and 'application/xhtml+xml' not in content_type:
                    return 415, current, '', http_hops
                chunks, size = [], 0
                while True:
                    if time.monotonic() >= deadline:
                        return 408, current, '', http_hops
                    chunk = response.read(65536, decode_content=True)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > _MAX_BYTES:
                        return 413, current, '', http_hops
                    chunks.append(chunk)
                return status, current, b''.join(chunks).decode('utf-8', errors='replace'), http_hops
            finally:
                response.release_conn()
        finally:
            pool.close()


class LocalSummaryProvider:
    """Get article text with bounded public requests, otherwise use saved source text."""
    ledger_name = 'github'

    def __init__(self, settings, output_directory, *, allow_source_fallback=True, prior_fetches=None,
                 before_attempt=None, simple_tokenizer=False):
        self.ledger = _Ledger(self.ledger_name, settings, output_directory)
        self.engine = 'sentence_extractive'
        self.allow_source_fallback = allow_source_fallback
        self.prior_fetches = prior_fetches
        self.before_attempt = before_attempt
        self.simple_tokenizer = simple_tokenizer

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
            extraction_method, redirect_location, final_url = '', '', ''
            response_status, article_title, article_characters = None, '', 0
            article_text_excerpt = ''
            http_hops = 0
            try:
                previous = self.prior_fetches.peek(key) if self.prior_fetches else None
                if previous is not None:
                    cached, allowed = previous, False
                    if previous.get('status') in {'OK', 'SUMMARIZER_UNAVAILABLE'}:
                        source_text = previous.get('article_text_excerpt', '')
                        summary = self._summarize_text(source_text) if source_text else ''
                        cached = {**previous, 'status': 'OK' if summary else 'SUMMARIZER_UNAVAILABLE',
                                  'text': summary, 'http_hops': 0}
                else:
                    cached, allowed = self.ledger.reserve(key, self.before_attempt)
                if allowed:
                    attempts += 1
                    # Each bounded redirect gets fresh validation and is counted as an HTTP hop.
                    try:
                        fetch_result = _fetch_pinned(url, self.ledger.timeout)
                        if len(fetch_result) == 4:
                            code, location, html, http_hops = fetch_result
                        else:  # compatibility with injected three-value test adapters
                            code, location, html = fetch_result
                            http_hops = 1
                        response_status = code
                        if code in {301, 302, 303, 307, 308}:
                            status = 'REDIRECT_NO_LOCATION'
                            # Record the advertised destination for review only;
                            # it is never fetched or trusted as article evidence.
                            redirect_location = urljoin(url, location)
                        elif code == 310:
                            status = 'REDIRECT_DESTINATION_REJECTED'
                            redirect_location = location
                        elif code == 311:
                            status = 'HTTPS_DOWNGRADE_BLOCKED'
                            redirect_location = location
                        elif code == 312:
                            status = 'REDIRECT_LIMIT_EXCEEDED'
                            redirect_location = location
                        elif code != 200:
                            status = f'HTTP_{code}'
                            final_url = location or url
                        else:
                            final_url = location or url
                            parser = _ArticleParser()
                            parser.feed(html)
                            actual_title = ' '.join(parser.title)
                            article_title = _short(actual_title, 240)
                            # Publisher templates often expose the story in a
                            # named content container instead of <article>.
                            # Prefer that, then semantic article/main, then the
                            # page body after chrome has been removed.
                            extracted = ''.join(parser.semantic).strip()
                            extraction = 'NAMED_CONTENT'
                            if len(extracted) < 120:
                                extracted = ''.join(parser.article).strip()
                                extraction = 'ARTICLE_OR_MAIN'
                            if len(extracted) < 120:
                                extracted = ''.join(parser.body).strip()
                                extraction = 'CLEAN_BODY'
                            article_characters = len(extracted)
                            article_text_excerpt = _short(extracted, 5000)
                            if not _looks_matching(item.get('title'), actual_title):
                                status = 'TITLE_MISMATCH'
                            elif len(extracted.strip()) < 120:
                                status = 'ARTICLE_TEXT_UNAVAILABLE'
                            else:
                                summary = self._summarize_text(extracted)
                                status = 'OK' if summary else 'SUMMARIZER_UNAVAILABLE'
                        extra = {'extraction_method': extraction if code == 200 else '',
                                 'redirect_location_not_followed': redirect_location,
                                 'final_url': final_url,
                                 'response_status': response_status,
                                 'article_title': article_title,
                                 'article_characters': article_characters,
                                 'article_text_excerpt': article_text_excerpt,
                                 'http_hops': http_hops}
                        self.ledger.finish(key, status, summary, extra)
                        cached = {'status': status, 'text': summary, **extra}
                    except (ValueError, OSError, urllib3.exceptions.HTTPError, socket.gaierror):
                        http_hops = 1
                        self.ledger.finish(key, 'ARTICLE_FETCH_FAILED', extra={'http_hops': http_hops})
                        cached = {'status': 'ARTICLE_FETCH_FAILED', 'http_hops': http_hops}
                if cached.get('status') == 'OK':
                    summary, method = cached.get('text', ''), 'ARTICLE_TEXT'
                extraction_method = cached.get('extraction_method', '')
                redirect_location = cached.get('redirect_location_not_followed', redirect_location)
                final_url = cached.get('final_url', '')
                response_status = cached.get('response_status')
                article_title = cached.get('article_title', '')
                article_characters = cached.get('article_characters', 0)
                article_text_excerpt = cached.get('article_text_excerpt', '')
                http_hops = cached.get('http_hops', http_hops)
            except (ValueError, OSError, TypeError):
                cached = {'status': 'LEDGER_INVALID'}
            if not summary and self.allow_source_fallback:
                summary = str(item.get('source_summary') or '').strip()
                method = 'SOURCE_SNIPPET' if summary else 'HEADLINE_ONLY'
                if not summary:
                    summary = str(item.get('title') or '').strip()
            fallback_text = summary if method in {'SOURCE_SNIPPET', 'HEADLINE_ONLY'} else ''
            details[field] = {'evidence_id': evidence_id, 'url': url, 'method': method,
                              'fetch_status': cached.get('status', 'REQUEST_ERROR'),
                              'extraction_method': extraction_method,
                              'redirect_location_not_followed': redirect_location,
                              'final_url': final_url,
                              'response_status': response_status,
                              'article_title': article_title,
                              'article_characters': article_characters,
                              'article_text_excerpt': article_text_excerpt,
                              'fallback_text': fallback_text,
                              'http_hops': http_hops,
                              'summarizer': self.engine,
                              'summarizer_available': getattr(self, 'sumy_available', True)}
            summary = _short(summary, max(1, 598 - len(evidence_id)))
            if summary:
                values.append({'ticker': data['ticker'], 'field': field,
                               'digest': f'{summary} [{evidence_id}]'})
                counts[method] = counts.get(method, 0) + 1
            else:
                failures[field] = 'NO_USABLE_TEXT'
        return _wrap(data['ticker'], values, failures, started, attempts, counts, details)


class _SimpleEnglishTokenizer:
    def to_sentences(self, text):
        return tuple(value for value in re.split(r'(?<=[.!?])\s+', text.strip()) if value)

    def to_words(self, text):
        return tuple(re.findall(r"[^\W_]+(?:['’-][^\W_]+)*", text, flags=re.UNICODE))


class SumySummaryProvider(LocalSummaryProvider):
    """Local extractive summarizer; no external API or credential is used."""
    ledger_name = 'sumy'

    def __init__(self, settings, output_directory, **options):
        super().__init__(settings, output_directory, **options)
        self.engine = 'sumy_lexrank'
        self.sumy_available = True

    def _summarize_text(self, text):
        try:
            from sumy.parsers.plaintext import PlaintextParser
            from sumy.summarizers.lex_rank import LexRankSummarizer
            if self.simple_tokenizer:
                tokenizer = _SimpleEnglishTokenizer()
            else:
                from sumy.nlp.tokenizers import Tokenizer
                tokenizer = Tokenizer('english')
            parser = PlaintextParser.from_string(text, tokenizer)
            sentences = list(LexRankSummarizer()(parser.document, 3))
            return _short(' '.join(str(sentence) for sentence in sentences), 1200)
        except (ImportError, LookupError, ValueError):
            # Missing Sumy or tokenizer data is recorded in the receipt while the
            # normal source snippet/headline fallback remains available.
            self.sumy_available = False
            return ''
