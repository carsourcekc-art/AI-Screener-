"""One shared SEC-only request gate; waiting consumes the caller's budget.

Use a single client for the whole collector. Cached documents never call get(),
so they do not wait. No retries, background requests, or source substitution.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import threading
import time
from urllib.parse import urlsplit


class SecRequestClient:
    def __init__(self, http, *, requests_per_second=8.,
                 monotonic=time.monotonic, sleep=time.sleep):
        rate = float(requests_per_second)
        if isinstance(requests_per_second, bool) or not math.isfinite(rate) or not 0 < rate <= 8:
            raise ValueError('SEC request rate must be positive and at most eight per second')
        self.http = http
        self.monotonic = monotonic
        self.sleep = sleep
        self.interval = 1. / rate
        self._lock = threading.Lock()
        self._next_start = float('-inf')

    def with_deadline(self, deadline, *, retain_late_response=False):
        """Share the gate; document caches may validate/save an already received response.

        Retention never starts requests after the deadline. Use it only for the
        durable document cache, which saves verified XML before raising its own
        timeout. Index/direct callers keep the ordinary late-response rejection.
        """
        return _BoundSecClient(self, deadline, retain_late_response)

    def get(self, url, *, timeout, deadline=None, retain_late_response=False, **kwargs):
        if type(retain_late_response) is not bool:
            raise ValueError('SEC late-response retention must be explicit boolean')
        parsed = urlsplit(url)
        if (parsed.scheme != 'https' or parsed.hostname not in {'www.sec.gov', 'data.sec.gov'}
                or parsed.port not in {None, 443} or parsed.username or parsed.password):
            raise ValueError('Only official SEC HTTPS requests belong in this client')
        # A redirect would be an additional unpaced request. Official immutable
        # routes must succeed directly rather than silently making extra calls.
        if kwargs.get('allow_redirects', False):
            raise ValueError('Redirects are not allowed for paced SEC requests')
        kwargs['allow_redirects'] = False
        seconds = float(timeout)
        if isinstance(timeout, bool) or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError('SEC request timeout must be a finite positive number')
        started = self.monotonic()
        end = started + seconds
        if deadline is not None:
            absolute = float(deadline)
            if isinstance(deadline, bool) or not math.isfinite(absolute):
                raise ValueError('SEC absolute deadline must be finite')
            end = min(end, absolute)

        while True:
            # Do not reserve future slots. An expired waiter cannot consume a
            # later issuer's slot, and waiting happens outside the shared lock.
            with self._lock:
                now = self.monotonic()
                if now >= end:
                    raise TimeoutError('SEC request budget exhausted before network access')
                wait = max(0., self._next_start - now)
                if now + wait >= end:
                    raise TimeoutError('SEC rate wait exceeds request budget')
                if wait == 0:
                    self._next_start = now + self.interval
                    break
            self.sleep(wait)

        remaining = end - self.monotonic()
        if remaining <= 0:
            raise TimeoutError('SEC request budget exhausted before network access')
        response = self.http.get(url, timeout=min(seconds, remaining), **kwargs)
        if not retain_late_response and self.monotonic() >= end:
            raise TimeoutError('SEC request returned after its budget')
        return response


@dataclass(frozen=True)
class _BoundSecClient:
    client: SecRequestClient
    deadline: float
    retain_late_response: bool = False

    def get(self, url, *, timeout, deadline=None, **kwargs):
        absolute = self.deadline if deadline is None else min(self.deadline, deadline)
        return self.client.get(url, timeout=timeout, deadline=absolute,
                               retain_late_response=self.retain_late_response, **kwargs)
