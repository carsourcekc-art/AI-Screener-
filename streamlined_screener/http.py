"""Paced requests, bounded retries, source circuits and a shared deadline."""
import gzip
import json
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone


def utcnow():
    return datetime.now(timezone.utc).isoformat()


class SourceError(RuntimeError):
    def __init__(self, message, *, status_code=None, provider_message=None):
        super().__init__(message)
        self.status_code = status_code
        self.provider_message = provider_message


class Client:
    def __init__(self, out, config):
        self.out, self.config = out, config
        self.deadline = time.monotonic() + config['runtime_seconds']
        self.lock = threading.Lock()
        self.next_at, self.counts, self.failures, self.disabled = {}, {}, {}, {}
        self.errors = []
        self.rejected_symbols = []
        self.request_limit = 1500
        self.budget_exhausted = False

    def fail(self, source, reason, immediate=False):
        with self.lock:
            self.failures[source] = self.failures.get(source, 0) + 1
            self.errors.append({'source': source, 'at': utcnow(), 'reason': reason})
            if immediate or self.failures[source] >= self.config['source_failure_limit']:
                self.disabled[source] = reason

    def record_rejected(self, ticker, provider_symbol, reason):
        with self.lock:
            self.rejected_symbols.append({'ticker': ticker, 'provider_symbol': provider_symbol,
                                          'reason': reason, 'at': utcnow()})

    def get(self, source, url, payload=None, headers=None, *, _attempt=0):
        # Lock covers reservation, not waiting or network I/O.
        with self.lock:
            if source in self.disabled:
                raise SourceError(source + ' stopped: ' + self.disabled[source])
            now = time.monotonic()
            # RSS has its own failure circuit but shares Yahoo's request pacing.
            rate_source = 'Yahoo' if source == 'Yahoo News' else source
            start = max(now, self.next_at.get(rate_source, now))
            if start >= self.deadline or sum(self.counts.values()) >= self.request_limit:
                self.budget_exhausted = True
                raise SourceError('Runtime or request budget reached')
            self.next_at[rate_source] = start + self.config['request_spacing_seconds'][rate_source]
            self.counts[source] = self.counts.get(source, 0) + 1
            serial = self.counts[source]
        if start > now:
            time.sleep(start - now)
        with self.lock:
            if source in self.disabled:
                raise SourceError(source + ' stopped')
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            self.budget_exhausted = True
            raise SourceError('Runtime budget reached')
        request_headers = {'User-Agent': 'Mozilla/5.0 (compatible; PersonalStockResearch/2.0)',
                           'Accept': 'application/json,text/html,application/rss+xml'}
        request_headers.update(headers or {})
        data = None
        if payload is not None:
            data = json.dumps(payload).encode()
            request_headers['Content-Type'] = 'application/json'
        try:
            req = urllib.request.Request(url, data=data, headers=request_headers)
            with urllib.request.urlopen(req, timeout=min(remaining, self.config['timeout_seconds'])) as response:
                body = response.read(12_000_001)
                if len(body) > 12_000_000:
                    raise SourceError('Response exceeds size budget')
            stamp = utcnow()
            folder = self.out / 'raw'
            folder.mkdir(parents=True, exist_ok=True)
            with gzip.open(folder / f'{source.lower()}_{serial:04d}.json.gz', 'wt', encoding='utf-8') as handle:
                # Credentials are only HTTP headers and are never saved.
                json.dump({'url': url, 'observed_at': stamp, 'body': body.decode('utf-8')}, handle)
            decoded = body.decode('utf-8')
            with self.lock:
                # Count consecutive failed requests, not unrelated errors over a run.
                self.failures[source] = 0
            return decoded, stamp
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read(4096).decode('utf-8', errors='replace')
            except (AttributeError, OSError):
                body = ''
            for value in (headers or {}).values():
                if value:
                    body = body.replace(str(value), '[REDACTED]')
            try:
                parsed = json.loads(body)
                detail = str(parsed.get('message') or parsed.get('error') or body) if isinstance(parsed, dict) else body
            except ValueError:
                detail = body
            detail = detail[:500]
            reason = 'HTTP ' + str(exc.code) + (': ' + detail if detail else '')
            folder = self.out / 'raw'
            folder.mkdir(parents=True, exist_ok=True)
            with gzip.open(folder / f'{source.lower()}_error_{serial:04d}.json.gz', 'wt', encoding='utf-8') as handle:
                json.dump({'url': url, 'observed_at': utcnow(), 'status_code': exc.code, 'provider_message': detail}, handle)
            symbol_error = source == 'Alpaca' and exc.code == 400 and re.search(r'invalid\s+symbol\s*:', detail, re.I)
            retry = exc.code in (500, 502, 503, 504) and _attempt == 0
            symbol_unavailable = source == 'Yahoo News' and exc.code in (400, 404, 410)
            if symbol_error or symbol_unavailable or retry:
                # A single rejected symbol is not a provider-wide failure.
                with self.lock:
                    kind = 'TRANSIENT_RETRY' if retry else 'SYMBOL_REJECTION' if symbol_error else 'SYMBOL_UNAVAILABLE'
                    self.errors.append({'source': source, 'at': utcnow(), 'reason': reason, 'kind': kind})
            else:
                self.fail(source, reason, immediate=exc.code in (401, 403, 429))
            # Honor rate limits by stopping this source for the run, never retrying a block.
            if retry:
                return self.get(source, url, payload, headers, _attempt=1)
            raise SourceError(source + ': ' + reason, status_code=exc.code, provider_message=detail) from None
        except (urllib.error.URLError, TimeoutError, OSError, UnicodeError) as exc:
            self.fail(source, type(exc).__name__)
            raise SourceError(source + ': ' + type(exc).__name__) from None

    def report(self):
        with self.lock:
            return {'requests': dict(self.counts), 'source_stops': dict(self.disabled),
                    'errors': list(self.errors), 'rejected_symbols': list(self.rejected_symbols),
                    'budget_exhausted': self.budget_exhausted}
