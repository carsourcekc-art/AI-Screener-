import io
import unittest
from datetime import datetime, timezone
from email.message import Message
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

from sec_access import SecBudget, _NoRedirect, retry_after

URL = "https://www.sec.gov/files/company_tickers.json"


class Clock:
    now = 0.0

    def sleep(self, seconds):
        self.now += seconds


class SecAccessTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.start_times = []
        self.addCleanup(patch.stopall)
        patch.dict("os.environ", {"SEC_USER_AGENT": "Daily Screener test"}).start()
        patch("sec_access.time.monotonic", side_effect=lambda: self.clock.now).start()
        patch("sec_access.time.sleep", side_effect=self.clock.sleep).start()
        self.client = SecBudget()
        self.outcomes = []
        self.client.opener.open = self.open

    def open(self, request, timeout):
        self.start_times.append(self.clock.now)
        self.assertIn("Daily Screener", request.get_header("User-agent"))
        self.assertGreater(timeout, 0)
        result = self.outcomes.pop(0) if self.outcomes else b"{}"
        if isinstance(result, Exception):
            raise result
        return io.BytesIO(result)

    def error(self, status, wait=None):
        headers = Message()
        if wait is not None:
            headers["Retry-After"] = str(wait)
        return HTTPError(URL, status, "test", headers, io.BytesIO(b""))

    def test_pacing_and_periodic_pause(self):
        for _ in range(27):
            self.client.get(URL)
        intervals = [b-a for a,b in zip(self.start_times, self.start_times[1:])]
        self.assertTrue(all(x >= .2-1e-9 for x in intervals))
        self.assertGreaterEqual(intervals[24], 2)
        self.assertEqual(self.client.stats()["batch_pauses"], 1)
        self.assertEqual(self.client.stats()["requests"], 27)

    def test_429_honors_retry_after_and_slows_rest(self):
        self.outcomes = [self.error(429, 22), b"{}"]
        self.client.get(URL)
        self.client.get(URL)
        self.assertEqual(self.start_times, [0, 22, 23])
        self.assertEqual(self.client.stats()["final_requests_per_second"], 1)
        self.assertEqual(self.client.stats()["retries"], 1)

    def test_403_stops_without_retry(self):
        self.outcomes = [self.error(403)]
        with self.assertRaises(HTTPError):
            self.client.get(URL)
        with self.assertRaises(TimeoutError):
            self.client.get(URL)
        self.assertEqual(self.start_times, [0])

    def test_503_retries_are_bounded(self):
        self.outcomes = [self.error(503) for _ in range(3)]
        with self.assertRaises(HTTPError):
            self.client.get(URL)
        self.assertEqual(self.start_times, [0, 5, 15])
        self.assertTrue(self.client.stopped)

    def test_retry_after_cannot_exceed_budget(self):
        self.outcomes = [self.error(429, 300)]
        with self.assertRaises(HTTPError):
            self.client.get(URL)
        self.assertEqual(self.start_times, [0])
        self.assertTrue(self.client.stopped)

    def test_http_date_and_no_redirect(self):
        self.assertEqual(retry_after("Thu, 31 Dec 2026 12:00:30 GMT",
                                    datetime(2026,12,31,12,tzinfo=timezone.utc)), 30)
        self.assertIsNone(_NoRedirect().redirect_request(Request(URL), None, 302, "", {}, URL))
        with self.assertRaises(ValueError):
            self.client.get("https://example.com/")
        self.assertEqual(self.start_times, [])


if __name__ == "__main__":
    unittest.main()
