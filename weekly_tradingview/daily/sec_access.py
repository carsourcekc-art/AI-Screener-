"""Bounded, single-client SEC access for TradingView A's daily catalysts."""
import json
import os
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    # Do not permit hidden, unpaced extra requests.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def retry_after(value, now):
    if not value:
        return 0
    try:
        return max(0, int(value))
    except (ValueError, TypeError):
        try:
            return max(0, (parsedate_to_datetime(value) - now).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return 0


class SecBudget:
    """One sequential gate for the whole SEC collection; no runner duplication."""

    def __init__(self, seconds=180):
        self.deadline = time.monotonic() + seconds
        self.next_request = float("-inf")
        self.interval = .2
        self.requests = self.retries = self.pauses = 0
        self.last_http_status = None
        self.stopped = False
        self.opener = build_opener(_NoRedirect())

    def _wait(self, seconds):
        seconds = max(0, seconds)
        if time.monotonic() + seconds >= self.deadline:
            raise TimeoutError("SEC collection time budget exhausted")
        if seconds:
            time.sleep(seconds)

    def get(self, url):
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.hostname not in {"www.sec.gov", "data.sec.gov"}
                or parsed.username or parsed.password or parsed.port not in (None, 443)):
            raise ValueError("SEC client accepts official SEC HTTPS URLs only")
        if self.stopped:
            raise TimeoutError("SEC collection stopped after access failure")
        # Preserve the existing public repository identity. A designated SEC
        # contact can be supplied without embedding an email address in code.
        agent = os.environ.get("SEC_USER_AGENT") or "Daily Screener research (https://github.com/carsourcekc-art/AI-Screener-)"
        for attempt in range(3):
            pause = 2 if self.requests and self.requests % 25 == 0 else 0
            self._wait(max(pause, self.next_request - time.monotonic()))
            if pause:
                self.pauses += 1
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("SEC collection time budget exhausted")
            self.next_request = time.monotonic() + self.interval
            self.requests += 1
            try:
                with self.opener.open(Request(url, headers={"User-Agent": agent, "Accept": "*/*"}),
                                      timeout=min(8, remaining)) as response:
                    data = response.read(12_000_001)
                if time.monotonic() >= self.deadline:
                    raise TimeoutError("SEC response exceeded collection time budget")
                if len(data) > 12_000_000:
                    raise ValueError("source response exceeded size limit")
                return data
            except HTTPError as exc:
                self.last_http_status = exc.code
                delay = retry_after(exc.headers.get("Retry-After") if exc.headers else None,
                                    datetime.now(timezone.utc))
                exc.close()
                if exc.code in {401, 403}:
                    self.stopped = True
                    raise
                if exc.code not in {429, 500, 502, 503, 504}:
                    raise
                if exc.code == 429:
                    # Reduce throughput for all following requests in this run.
                    self.interval = 1
                delay = max(delay, (15 if exc.code == 429 else 5) * 2 ** attempt)
                if attempt == 2 or time.monotonic() + delay >= self.deadline:
                    self.stopped = True
                    raise
            except (URLError, TimeoutError):
                delay = 5 * 2 ** attempt
                if attempt == 2 or time.monotonic() + delay >= self.deadline:
                    self.stopped = True
                    raise
            self.retries += 1
            self._wait(delay)
        raise AssertionError("unreachable")

    def json(self, url):
        return json.loads(self.get(url))

    def stats(self):
        return {"requests": self.requests, "retries": self.retries,
                "batch_pauses": self.pauses, "last_http_status": self.last_http_status,
                "final_requests_per_second": 1 / self.interval, "stopped": self.stopped}
