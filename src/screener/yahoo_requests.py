"""Shared Yahoo HTTP pacing, bounded retries and optional research limits.

All yfinance entry points use the same browser-compatible session. The gate
runs before HTTP, including cookie/news calls, rather than after batch results.
"""
from __future__ import annotations

from contextlib import contextmanager
from concurrent.futures import wait
import math
import threading
import time

import pandas as pd
from curl_cffi.requests import Session


class YahooRequestsStopped(RuntimeError):
    pass


class YahooRequestGate:
    def __init__(self, *, max_inflight=2, spacing_seconds=1.0,
                 cooldown_seconds=60.0, optional_request_limit=1000,
                 clock=time.monotonic, sleep=time.sleep, deadline=None):
        if type(max_inflight) is not int or not 1 <= max_inflight <= 2:
            raise ValueError("Yahoo concurrency must be one or two")
        if type(optional_request_limit) is not int or optional_request_limit < 0:
            raise ValueError("Invalid optional Yahoo request limit")
        for value in (spacing_seconds, cooldown_seconds):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError("Yahoo delays must be finite and positive")
        self.spacing = spacing_seconds
        self.cooldown = cooldown_seconds
        self.optional_limit = optional_request_limit
        self.clock, self.sleep = clock, sleep
        self.deadline = deadline
        self._slots = threading.BoundedSemaphore(max_inflight)
        self._lock = threading.Lock()
        self._context = threading.local()
        self._next_start = float("-inf")
        self._cooldown_until = float("-inf")
        self._rate_limits = 0
        self._requests = 0
        self._optional_requests = 0
        self._optional_stops = 0
        self._active = 0
        self._peak = 0
        self._last_start = None
        self._minimum_spacing = None
        self._status_counts = {}

    @contextmanager
    def scope(self, optional=False):
        previous = getattr(self._context, "optional", None)
        self._context.optional = optional
        try:
            yield
        finally:
            if previous is None:
                del self._context.optional
            else:
                self._context.optional = previous

    def execute(self, send):
        optional = getattr(self._context, "optional", False)
        for attempt in range(2):
            with self._slots:
                # Holding this lock during the start delay prevents independent
                # workers from reserving identical times or bypassing cooldown.
                with self._lock:
                    if self._rate_limits >= 4:
                        raise YahooRequestsStopped("Yahoo stopped after repeated rate limits")
                    if optional and (self._rate_limits >= 2 or self._optional_requests >= self.optional_limit):
                        self._optional_stops += 1
                        raise YahooRequestsStopped("Optional Yahoo research deferred: request budget or rate limit")
                    delay = max(self._next_start, self._cooldown_until) - self.clock()
                    if self.deadline is not None and self.clock() + max(0., delay) >= self.deadline:
                        raise YahooRequestsStopped("Yahoo request deadline reached")
                    if delay > 0:
                        self.sleep(delay)
                    now = self.clock()
                    if self._last_start is not None:
                        gap = now - self._last_start
                        self._minimum_spacing = gap if self._minimum_spacing is None else min(self._minimum_spacing, gap)
                    self._last_start = now
                    self._next_start = now + self.spacing
                    self._requests += 1
                    self._optional_requests += int(optional)
                    self._active += 1
                    self._peak = max(self._peak, self._active)
                response = None
                try:
                    response = send()
                finally:
                    with self._lock:
                        self._active -= 1
                        code = str(getattr(response, "status_code", "REQUEST_ERROR"))
                        self._status_counts[code] = self._status_counts.get(code, 0) + 1
                        if code == "429":
                            self._rate_limits += 1
                            self._cooldown_until = max(self._cooldown_until,
                                                       self.clock() + self.cooldown)
                if getattr(response, "status_code", None) != 429:
                    return response
            if attempt == 1:
                return response
        return response

    def report(self):
        with self._lock:
            return {"requests": self._requests, "optional_requests": self._optional_requests,
                    "rate_limit_responses": self._rate_limits, "optional_stops": self._optional_stops,
                    "optional_request_limit": self.optional_limit,
                    "maximum_inflight_observed": self._peak,
                    "minimum_start_spacing_seconds": self._minimum_spacing,
                    "http_status_counts": dict(self._status_counts),
                    "spacing_seconds": self.spacing, "cooldown_seconds": self.cooldown}


class PacedYahooSession(Session):
    def __init__(self, gate):
        super().__init__(impersonate="chrome")
        self.gate = gate

    def request(self, *args, **kwargs):
        send = super().request
        return self.gate.execute(lambda: send(*args, **kwargs))


class _ScopedTicker:
    def __init__(self, ticker, gate, optional):
        self._ticker, self._gate, self._optional = ticker, gate, optional

    def __getattr__(self, name):
        with self._gate.scope(self._optional):
            value = getattr(self._ticker, name)
        if not callable(value):
            return value

        def call(*args, **kwargs):
            with self._gate.scope(self._optional):
                return value(*args, **kwargs)
        return call


class PacedYahooClient:
    def __init__(self, client, policy, session=None, gate=None):
        self.client = client
        self.gate = gate or YahooRequestGate(
            max_inflight=policy["yahoo_max_inflight"], spacing_seconds=policy["yahoo_spacing_seconds"],
            cooldown_seconds=policy["yahoo_cooldown_seconds"],
            optional_request_limit=policy["yahoo_optional_request_limit"])
        self.session = session if session is not None else PacedYahooSession(self.gate)
        self.primary = None

    def set_detail_priority(self, symbols):
        self.primary = set(symbols) | {"QQQ"}

    def optional(self, symbol):
        return self.primary is not None and symbol not in self.primary

    def Ticker(self, symbol, **kwargs):
        kwargs["session"] = self.session
        return _ScopedTicker(self.client.Ticker(symbol, **kwargs), self.gate, self.optional(symbol))

    def Search(self, query, **kwargs):
        kwargs["session"] = self.session
        # Company-name searches inherit the ticker function's outer scope.
        optional = getattr(self.gate._context, "optional", self.optional(query))
        with self.gate.scope(optional):
            return self.client.Search(query, **kwargs)

    def screen(self, *args, **kwargs):
        kwargs["session"] = self.session
        with self.gate.scope(False):
            return self.client.screen(*args, **kwargs)

    def download(self, tickers, **kwargs):
        symbols = tickers.replace(",", " ").split() if isinstance(tickers, str) else list(tickers)
        symbols = list(dict.fromkeys(symbols))
        groups = [symbols] if self.primary is None else [
            [s for s in symbols if not self.optional(s)],
            [s for s in symbols if self.optional(s)]]
        kwargs["session"] = self.session
        # Keep request context on this thread and avoid nested ticker threads.
        kwargs["threads"] = False
        frames = []
        for group in groups:
            for start in range(0, len(group), 40):
                batch = group[start:start + 40]
                try:
                    with self.gate.scope(self.optional(batch[0])):
                        frame = self.client.download(tickers=batch, **kwargs)
                except YahooRequestsStopped:
                    if not self.optional(batch[0]):
                        raise
                    continue
                if frame is not None and not frame.empty:
                    frames.append(frame)
        if len(frames) == 1:
            return frames[0]
        return pd.concat(frames, axis=1) if frames else pd.DataFrame()

    def submit_details(self, executor, function, requests):
        """Complete each stage's primary jobs before starting research jobs."""
        groups = [[r for r in requests if not self.optional(r[0])],
                  [r for r in requests if self.optional(r[0])]]
        futures = {}

        def scoped(args):
            with self.gate.scope(self.optional(args[0])):
                return function(*args)

        for index, group in enumerate(groups):
            phase = {executor.submit(scoped, args): args for args in group}
            futures.update(phase)
            # Preserve the primary-before-research barrier when there is an
            # optional phase. With primary-only work, return futures promptly
            # so callers can collect results and report progress as they land.
            if index == 0 and groups[1]:
                wait(phase)
        return futures

