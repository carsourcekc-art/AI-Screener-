"""Bounded public-source HTTP requests with no hidden retries.

Each actual HTTP hop runs in a fresh process. A slow socket, DNS lookup, or
parser cannot hold the collector beyond the caller's wall-clock budget.
"""
from __future__ import annotations

import os
import sys

# An absolute script launch must not put this package directory ahead of the
# standard library (screener/calendar.py otherwise shadows stdlib calendar).
if __name__ == '__main__':
    _script_directory = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [entry for entry in sys.path
                   if os.path.abspath(entry or os.getcwd()) != _script_directory]


def _guarded_entry():
    """Install parent-death cleanup before requests/imports, without preexec."""
    if __name__ != '__main__':
        return
    if len(sys.argv) == 3 and sys.argv[1] == '--parent-watchdog':
        import signal
        import time
        parent = int(sys.argv[2])
        # Own session: survive the original parent's kill so a fork-in-flight
        # descendant cannot escape the first group signal.
        while os.getppid() == parent:
            time.sleep(.02)
        try:
            os.killpg(parent, signal.SIGKILL)
        except ProcessLookupError:
            pass
        raise SystemExit(0)
    if len(sys.argv) >= 4 and sys.argv[1] == '--guarded-worker':
        import signal
        import subprocess
        expected_parent = int(sys.argv[2])
        if sys.platform.startswith('linux'):
            import ctypes
            # Kernel kill covers blocked native calls too. The helper then
            # kills remaining descendants in the worker's separate group.
            if ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) != 0:
                raise SystemExit('Source parent-death guard unavailable')
            if os.getppid() != expected_parent:
                raise SystemExit(1)
            subprocess.Popen([sys.executable, os.path.abspath(__file__),
                              '--parent-watchdog', str(os.getpid())],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        os.execvpe(sys.argv[3], sys.argv[3:], os.environ)


_guarded_entry()

import base64
import ipaddress
import json
import math
from pathlib import Path
import signal
import socket
import subprocess
import threading
import time
from urllib.parse import urljoin, urlsplit

import requests


class RequestsStopped(requests.RequestException):
    """The request or source budget is exhausted; do not retry this run."""


class SourceRuntimeError(requests.RequestException):
    """A bounded worker failed without disclosing its request credentials."""


class SourceWallTimeout(requests.Timeout):
    """The worker exceeded its actual wall-clock budget and was killed."""


def _positive(value, name):
    if isinstance(value, bool):
        raise ValueError(f'{name} must be a finite positive number')
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f'{name} must be a finite positive number')
    return value


def _public_url(url):
    parsed = urlsplit(url)
    if (parsed.scheme not in {'http', 'https'} or not parsed.hostname
            or parsed.username or parsed.password or parsed.hostname.lower() == 'localhost'):
        raise ValueError('Only public HTTP URLs without embedded credentials are allowed')
    try:
        address = ipaddress.ip_address(parsed.hostname)
    except ValueError:
        pass
    else:
        if not address.is_global:
            raise ValueError('Private network URLs are not allowed')
    # Accessing port validates invalid/out-of-range values too.
    parsed.port
    return parsed


def _kill_group(process):
    if os.name == 'posix':
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif process.poll() is None:
        process.kill()
    process.communicate()


class BoundedHttpClient:
    """One shared request budget and pacing gate for a collector stage.

    ``progress`` receives a safe statistics dictionary; it never receives a
    URL, headers, body, contact identity, or worker stderr. HTTP error responses
    remain responses, so callers can distinguish missing data from failures.
    """
    def __init__(self, *, source=None, request_limit=100, deadline_seconds=300,
                 min_interval_seconds=1., timeout_seconds=8., max_body_bytes=5_000_000,
                 failure_threshold=3, progress=None, _worker_command=None):
        if type(request_limit) is not int or request_limit < 0:
            raise ValueError('request_limit must be a nonnegative integer')
        if type(max_body_bytes) is not int or max_body_bytes <= 0:
            raise ValueError('max_body_bytes must be a positive integer')
        if type(failure_threshold) is not int or failure_threshold <= 0:
            raise ValueError('failure_threshold must be a positive integer')
        self.source = source
        self.request_limit = request_limit
        self.deadline = time.monotonic() + _positive(deadline_seconds, 'deadline_seconds')
        self.timeout = min(8., _positive(timeout_seconds, 'timeout_seconds'))
        interval = float(min_interval_seconds)
        if isinstance(min_interval_seconds, bool) or not math.isfinite(interval) or interval < 0:
            raise ValueError('min_interval_seconds must be finite and nonnegative')
        self.interval = interval
        self.max_body_bytes = max_body_bytes
        self.failure_threshold = failure_threshold
        self.progress = progress
        self._command = _worker_command or [sys.executable, str(Path(__file__).resolve()), '--http-worker']
        self._lock = threading.Lock()
        self._next_start = 0.
        self._stats = {'requests': 0, 'completed': 0, 'http_errors': 0,
                       'timeouts': 0, 'worker_errors': 0, 'bytes': 0}
        self._failures = {}
        self._stopped = set()

    def report(self):
        with self._lock:
            return dict(self._stats, stopped_sources=sorted(self._stopped),
                        remaining_requests=max(0, self.request_limit - self._stats['requests']),
                        remaining_seconds=max(0., self.deadline - time.monotonic()))

    def _notify(self):
        if self.progress is not None:
            try:
                self.progress(self.report())
            except Exception:
                # A display callback cannot break or restart source collection.
                pass

    def _reserve(self, source, end):
        while True:
            with self._lock:
                now = time.monotonic()
                if source in self._stopped:
                    raise RequestsStopped('Source circuit stopped for this run')
                if self._stats['requests'] >= self.request_limit:
                    raise RequestsStopped('Source request budget exhausted')
                wait = max(0., self._next_start - now)
                if now + wait >= end:
                    raise RequestsStopped('Source deadline exhausted before network access')
                if not wait:
                    self._next_start = now + self.interval
                    self._stats['requests'] += 1
                    return
            time.sleep(wait)

    def _record(self, source, *, response=None, timeout=False, error=False):
        with self._lock:
            failed = timeout or error or (response is not None and response.status_code >= 400)
            if timeout:
                self._stats['timeouts'] += 1
            if error:
                self._stats['worker_errors'] += 1
            if response is not None:
                self._stats['completed'] += 1
                self._stats['bytes'] += len(response.content)
                self._stats['http_errors'] += int(response.status_code >= 400)
            self._failures[source] = self._failures.get(source, 0) + 1 if failed else 0
            if ((response is not None and response.status_code == 429)
                    or self._failures[source] >= self.failure_threshold):
                self._stopped.add(source)
        self._notify()

    def get(self, url, **kwargs):
        return self.request('GET', url, **kwargs)

    def post(self, url, *, json=None, **kwargs):
        return self.request('POST', url, json_body=json, **kwargs)

    def request(self, method, url, *, timeout=None, headers=None,
                allow_redirects=False, json_body=None, **kwargs):
        if method not in {'GET', 'POST'}:
            raise ValueError('Unsupported HTTP method')
        if method == 'POST' and allow_redirects:
            raise ValueError('Authenticated POST redirects are not supported')
        parsed = _public_url(url)
        # Full buffering is intentional and bounded; stream=False compatibility
        # does not permit callers to hold an unbounded live socket.
        kwargs.pop('stream', None)
        params = kwargs.pop('params', None)
        if params:
            url = requests.Request(method, url, params=params).prepare().url
        if kwargs:
            raise ValueError('Unsupported HTTP options: ' + ', '.join(sorted(kwargs)))
        seconds = self.timeout if timeout is None else min(self.timeout, _positive(timeout, 'timeout'))
        end = min(self.deadline, time.monotonic() + seconds)
        for hop in range(4):
            parsed = _public_url(url)
            hop_source = self.source or parsed.hostname.lower()
            self._reserve(hop_source, end)
            remaining = end - time.monotonic()
            if remaining <= 0:
                self._record(hop_source, timeout=True)
                raise SourceWallTimeout('Source wall deadline exhausted')
            payload = {'url': url, 'headers': dict(headers or {}), 'timeout': remaining,
                       'max_body_bytes': self.max_body_bytes}
            if method == 'POST':
                payload.update(method=method, json=json_body)
            try:
                guarded_command = [sys.executable, str(Path(__file__).resolve()),
                                   '--guarded-worker', str(os.getpid()), *self._command]
                process = subprocess.Popen(guarded_command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, text=True,
                                           start_new_session=(os.name == 'posix'))
            except OSError:
                self._record(hop_source, error=True)
                raise SourceRuntimeError('Source worker could not start') from None
            try:
                stdout, _ = process.communicate(json.dumps(payload), timeout=remaining)
            except subprocess.TimeoutExpired:
                _kill_group(process)
                self._record(hop_source, timeout=True)
                raise SourceWallTimeout('Source worker exceeded wall deadline') from None
            except BaseException:
                _kill_group(process)
                raise
            try:
                data = json.loads(stdout)
                if not isinstance(data, dict):
                    raise ValueError('Invalid worker response')
                if data.get('error') == 'timeout':
                    self._record(hop_source, timeout=True)
                    raise SourceWallTimeout('Source network timeout')
                if process.returncode != 0 or data.get('error'):
                    raise ValueError('Worker failed')
                body = base64.b64decode(data['body'], validate=True)
                if len(body) > self.max_body_bytes:
                    raise ValueError('Response body exceeded cap')
                response = requests.Response()
                response.status_code = int(data['status_code'])
                if not 100 <= response.status_code <= 599:
                    raise ValueError('Invalid HTTP status')
                response.url = data['url']
                response.headers.update(data.get('headers', {}))
                response.encoding = data.get('encoding')
                response._content = body
                response._content_consumed = True
            except (ValueError, KeyError, TypeError):
                self._record(hop_source, error=True)
                raise SourceRuntimeError('Source worker failed or response exceeded cap') from None
            if time.monotonic() >= end:
                self._record(hop_source, timeout=True)
                raise SourceWallTimeout('Source response exceeded wall deadline')
            self._record(hop_source, response=response)
            if not allow_redirects or not response.is_redirect:
                return response
            if hop == 3:
                raise requests.TooManyRedirects('Source redirect limit reached')
            next_url = urljoin(url, response.headers['Location'])
            if urlsplit(next_url).hostname != parsed.hostname:
                # Never forward identifying/auth headers to a different host.
                headers = {}
            url = next_url
        raise requests.TooManyRedirects('Source redirect limit reached')


def _worker():
    """No redirects/retries here: every actual hop is budgeted by the parent."""
    try:
        payload = json.load(sys.stdin)
        parsed = _public_url(payload['url'])
        # A normal environment proxy resolves destination DNS remotely. Do not
        # require local destination DNS (often unavailable in hosted runners),
        # and do not change, print, rotate, or bypass that proxy. Direct sockets
        # still reject private DNS answers; URL literals are checked above in
        # both modes. Resolution itself is covered by the process wall timer.
        proxies = requests.utils.get_environ_proxies(payload['url'])
        if not requests.utils.select_proxy(payload['url'], proxies):
            for address in socket.getaddrinfo(parsed.hostname, parsed.port or
                                             (443 if parsed.scheme == 'https' else 80),
                                             type=socket.SOCK_STREAM):
                if not ipaddress.ip_address(address[4][0]).is_global:
                    raise ValueError('Public source resolved to a private address')
        send = requests.post if payload.get('method') == 'POST' else requests.get
        options = {'json': payload.get('json')} if payload.get('method') == 'POST' else {}
        with send(payload['url'], headers=payload['headers'], **options,
                          timeout=payload['timeout'], stream=True, allow_redirects=False) as response:
            pieces, size = [], 0
            for piece in response.iter_content(chunk_size=65536):
                size += len(piece)
                if size > payload['max_body_bytes']:
                    raise ValueError('Body cap exceeded')
                pieces.append(piece)
            result = {'status_code': response.status_code, 'url': response.url,
                      'headers': dict(response.headers), 'encoding': response.encoding,
                      'body': base64.b64encode(b''.join(pieces)).decode('ascii')}
        print(json.dumps(result))
        return 0
    except requests.Timeout:
        print(json.dumps({'error': 'timeout'}))
        return 1
    except Exception:
        # Never expose full request exceptions: they can contain tokens/contacts.
        print(json.dumps({'error': 'source_worker_failure'}))
        return 1


if __name__ == '__main__':
    if sys.argv[1:] == ['--http-worker']:
        raise SystemExit(_worker())
    raise SystemExit('Use the bounded HTTP client through the collector')

