import unittest
from datetime import date,datetime,timezone
from enrichment import (fill_recovery, merge_fundamentals, published_settlement,
                        tt_chunks, tt_story, run_isolated, FINRA_FIELDS)

class CandidateTests(unittest.TestCase):
    def test_missing_only(self):
        stocks={"NASDAQ:A": {"postmarket_close":5}}
        r=fill_recovery(stocks,lambda fields,symbols:{"NASDAQ:A": {"postmarket_close":9,"postmarket_open":4,"AnalystRating":2}})
        self.assertEqual(stocks["NASDAQ:A"]["postmarket_close"],5)
        self.assertEqual(r["filled"],{"postmarket_open":1,"AnalystRating":1})
    def test_no_historical_prices(self):
        stocks={"NASDAQ:A":{}}
        fill_recovery(stocks,lambda f,s:{"NASDAQ:A":{"postmarket_close":9,"AnalystRating":2}},afterhours=False)
        self.assertNotIn("postmarket_close",stocks["NASDAQ:A"])
    def test_finra_date(self):
        html="<h2>2026 Short Interest Reporting Dates</h2><table><tr><th>Settlement Date</th><th>Due Date</th><th>Publication Date</th></tr><tr><td>December 15</td><td>December 17</td><td>December 24</td></tr><tr><td>December 31</td><td>January 5</td><td>January 12</td></tr></table>"
        self.assertEqual(published_settlement(html,datetime(2027,1,1,tzinfo=timezone.utc)),(date(2026,12,15),date(2026,12,24)))
    def test_ticker_date(self):
        stamp=int(datetime(2026,12,31,20,tzinfo=timezone.utc).timestamp()*1000)
        data={"title":"A reports earnings","url":"https://example.com/article","site":"Example","time":stamp,"tickers":["A","B"],"id":"1"}
        cutoff=datetime(2027,1,1,1,tzinfo=timezone.utc)
        self.assertEqual(len(tt_story(data,{"A":"NASDAQ:A"},date(2026,12,31),cutoff,cutoff)),1)
        self.assertEqual(tt_story(data,{"A":"NASDAQ:A"},date(2026,12,30),cutoff,cutoff),[])
    def test_chunk_limits(self):
        chunks=tt_chunks([f"A{i}" for i in range(200)])
        self.assertEqual(sum(map(len,chunks)),200)
        self.assertTrue(all(len(c)<=80 for c in chunks))
    def test_merge_preserves_existing(self):
        raw={"NASDAQ:A":{"short_interest":1}}
        merge_fundamentals(raw,{"NASDAQ:A":{"short_interest_shares":"2","short_volume_ratio":"0.4","unknown":"x"}})
        self.assertEqual(raw,{"NASDAQ:A":{"short_interest":1,"short_volume_ratio":"0.4"}})
    def test_timeout_isolation(self):
        values,result=run_isolated("finra_volume",{},date(2026,12,31),datetime(2027,1,1,tzinfo=timezone.utc),.001)
        self.assertEqual(result["status"],"timeout")
        self.assertEqual(values,{})
