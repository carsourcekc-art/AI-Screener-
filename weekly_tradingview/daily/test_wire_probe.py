import unittest
from datetime import date, datetime, timezone
from urllib.parse import urlsplit, parse_qs
from urllib.error import HTTPError
from wire_probe import collect_bulk, compare, BW, inside, stamp, url_key

DAY=date(2026,12,30)
CUTOFF=datetime(2026,12,31,6,tzinfo=timezone.utc)


def row(i, source="business",dt="2026-12-30T20:00:00Z"):
    return {"id":str(i),"publisher":{"slug":source},"title":f"Test Therapeutics announcement {i}",
            "url":f"https://www.businesswire.com/news/home/{2026000000+i}/en/Original",
            "published_at":dt,"company":"Test Therapeutics Inc.","tickers":["TEST"]}


class Fake:
    def __init__(self,broken=False):
        self.broken=broken
        self.calls=[]
    def json(self,url):
        self.calls.append(url)
        if url.endswith("/publishers"):
            return {"data":[{"slug":"business","name":"Business Wire"},{"slug":"pr","name":"PR Newswire"},
                            {"slug":"access","name":"ACCESS Newswire"},{"slug":"globe","name":"GlobeNewswire"}]}
        q=parse_qs(urlsplit(url).query)
        page=int(q["page"][0])
        data=[row(i) for i in range(100)] if page==1 else [row(0 if self.broken else 100)]
        return {"data":data,"meta":{"total":101,"page":page,"per_page":100}}


class WireTests(unittest.TestCase):
    def test_pagination_no_ticker_filter(self):
        client=Fake()
        records,status=collect_bulk(client,DAY,CUTOFF)
        self.assertEqual(len(records),101)
        self.assertEqual(status["status"],"complete_query")
        self.assertEqual(len(client.calls),3)
        self.assertNotIn("ticker=",client.calls[1])
        self.assertNotIn("companies=",client.calls[1])
        self.assertIn("since=",client.calls[1])
        self.assertIn("until=",client.calls[1])

    def test_cutoff_uses_utc_seconds_and_filters_fractional_boundary(self):
        cutoff = datetime(2026,12,30,20,0,0,500000,tzinfo=timezone.utc)
        class Boundary(Fake):
            def json(self,url):
                if url.endswith("/publishers"):
                    return super().json(url)
                self.calls.append(url)
                q=parse_qs(urlsplit(url).query)
                assert q["since"] == ["2026-12-30T06:00:00Z"]
                assert q["until"] == ["2026-12-30T20:00:01Z"]
                return {"data":[row(1,dt="2026-12-30T20:00:00.400Z"),
                                row(2,dt="2026-12-30T20:00:00.600Z")],
                        "meta":{"total":2,"page":1,"per_page":100}}
        records, status = collect_bulk(Boundary(),DAY,cutoff)
        self.assertEqual([x["id"] for x in records],["1"])
        self.assertEqual(status["status"],"complete_query")

    def test_combined_400_isolates_publishers_without_repeating_denial(self):
        class Filter(Fake):
            def json(self,url):
                if url.endswith("/publishers"):
                    return super().json(url)
                self.calls.append(url)
                slug=parse_qs(urlsplit(url).query)["publisher"][0]
                if "," in slug:
                    raise HTTPError(url,400,"invalid query",{},None)
                if slug == "globe":
                    raise HTTPError(url,403,"denied",{},None)
                return {"data":[row(len(self.calls),source=slug)],
                        "meta":{"total":1,"page":1,"per_page":100}}
        client=Filter()
        records,status=collect_bulk(client,DAY,CUTOFF)
        self.assertEqual(len(records),2)
        self.assertEqual(status["status"],"partial")
        self.assertEqual(status["publisher_results"]["globe"]["http_status"],403)
        self.assertEqual(len(client.calls),5)

    def test_duplicate_page_is_partial(self):
        records,status=collect_bulk(Fake(True),DAY,CUTOFF)
        self.assertEqual(status["status"],"partial")
        self.assertEqual(len(records),100)

    def test_date_exact(self):
        self.assertTrue(inside(stamp("2026-12-31T05:59:59Z"),DAY,CUTOFF))
        self.assertFalse(inside(stamp("2026-12-31T06:00:00Z"),DAY,CUTOFF))
        self.assertFalse(inside(stamp("2026-12-30T05:59:59Z"),DAY,CUTOFF))

    def test_comparison_url_and_missing(self):
        records,_=collect_bulk(Fake(),DAY,CUTOFF)
        direct=[dict(records[0],url=records[0]["url"].replace("Original","Changed")),
                dict(records[1],title="Unmatched announcement",url="https://businesswire.com/news/home/999/en/Other")]
        report=compare(records,direct,{"TEST":"Test Therapeutics Inc."})
        self.assertEqual(report["match_count"],1)
        self.assertEqual(report["sample_recall_percent"],50)
        self.assertEqual(report["direct_missing"],1)
        self.assertEqual(report["bulk_nano_mid_tickers"],["TEST"])
        self.assertEqual(url_key(direct[0]["url"]),url_key(records[0]["url"]))

    def test_empty_sample_not_success(self):
        self.assertIsNone(compare([],[],{})["sample_recall_percent"])


if __name__=="__main__":
    unittest.main()
