"""Offline checks of the live integration, with no network or output writes."""
from collections import defaultdict
from datetime import date, datetime, timezone
from email.message import Message
from io import BytesIO
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import daily_events as daily
from wire_probe import Client, provider, apply_bulk_events

DAY = date(2026,12,30)
CUTOFF = datetime(2026,12,31,6,tzinfo=timezone.utc)
SYMBOL = "NASDAQ:TEST"
STOCKS = {SYMBOL: {"description":"Test Therapeutics Inc."}}
POSTED = "2026-12-30T20:00:00Z"
TITLE = "Test Therapeutics announces strategic partnership"
URL = "https://www.businesswire.com/news/home/202612300001/en/Original"


def release(**kwargs):
    return dict({"id":"bulk-001","source":"Business Wire","posted":POSTED,
                 "title":TITLE,"url":URL,"company":"Test Therapeutics Inc.",
                 "summary":"","tickers":[]}, **kwargs)


class WireActivationTests(unittest.TestCase):
    def test_catalog_aliases(self):
        self.assertEqual(provider("PR Newswire US"),"PR Newswire")
        self.assertEqual(provider("globenewswire-us"),"GlobeNewswire")
        self.assertEqual(provider("access-newswire"),"ACCESS Newswire")
        self.assertIsNone(provider("unrelated newswire"))

    def test_bulk_same_day_and_dedup_stable_wire_id(self):
        names,tickers = daily.identities(STOCKS)
        output = defaultdict(dict)
        daily.add(output,SYMBOL,"partnerships",daily.event(POSTED,"Different direct headline",URL,"Business Wire"))
        rows = [release(url=URL.replace("Original","Updated")),release(id="other",posted="2026-12-29T20:00:00Z"),
                release(id="access-1",source="ACCESS Newswire",title="Test Therapeutics announces commercial contract",
                        url="https://www.accessnewswire.com/123")]
        self.assertEqual(apply_bulk_events(rows,DAY,CUTOFF,names,tickers,output),1)
        self.assertEqual(len(output[SYMBOL]["partnerships"]),1)
        self.assertEqual(output[SYMBOL]["partnerships"][0]["also_reported_by"][0]["via"],"PressReleaseFeed")
        self.assertEqual(len(output[SYMBOL]["contracts_awards"]),1)

    def test_bulk_failure_does_not_remove_direct(self):
        def direct(client,url,provider,day,cutoff,names,tickers,output):
            daily.add(output,SYMBOL,"partnerships",daily.event(POSTED,TITLE,URL,"Business Wire"))
            return {"status":"sampled"}
        with patch.object(daily,"collect_clinical",return_value=({},False,set(),{})), \
             patch.object(daily,"collect_sec",return_value={}), \
             patch.object(daily,"FEEDS",{"Business Wire":("fake",)}), \
             patch.object(daily,"collect_feed",side_effect=direct), \
             patch.object(daily,"collect_bulk",side_effect=TimeoutError):
            out, report, _ = daily.collect_daily(STOCKS,{},DAY,CUTOFF,client=object())
        self.assertEqual(len(out[SYMBOL]["partnerships"]),1)
        self.assertEqual(report["PressReleaseFeed"]["status"],"unavailable_or_partial")
        self.assertEqual(report["Business Wire"]["status"],"sampled")

    def test_direct_failure_bulk_remains_and_reports_partial(self):
        row=release(source="ACCESS Newswire",url="https://www.accessnewswire.com/123")
        with patch.object(daily,"collect_clinical",return_value=({},False,set(),{})), \
             patch.object(daily,"collect_sec",return_value={}), \
             patch.object(daily,"FEEDS",{"Business Wire":("fake",)}), \
             patch.object(daily,"collect_feed",side_effect=TimeoutError), \
             patch.object(daily,"collect_bulk",return_value=([row],{"status":"partial","counts":{"ACCESS Newswire":1}})):
            out, report, _ = daily.collect_daily(STOCKS,{},DAY,CUTOFF,client=object())
        self.assertEqual(len(out[SYMBOL]["partnerships"]),1)
        self.assertEqual(report["ACCESS Newswire"]["status"],"sampled_via_bulk")
        self.assertEqual(report["PressReleaseFeed"]["status"],"partial")
        self.assertEqual(report["Business Wire"]["status"],"unavailable")

    def test_retry_after_and_access_denial(self):
        client=Client()
        headers=Message()
        headers["Retry-After"]="22"
        exc=HTTPError(URL,429,"limited",headers,BytesIO(b""))
        with patch.object(client,"_get_once",side_effect=[exc,b"{}"]) as request, patch("wire_probe.time.sleep") as wait:
            self.assertEqual(client.get(URL),b"{}")
            self.assertEqual(request.call_count,2)
            wait.assert_called_once_with(22)
        exc=HTTPError(URL,403,"denied",Message(),BytesIO(b""))
        with patch.object(client,"_get_once",side_effect=exc) as request:
            with self.assertRaises(HTTPError):
                client.get(URL)
            self.assertEqual(request.call_count,1)


if __name__=="__main__":
    unittest.main()
