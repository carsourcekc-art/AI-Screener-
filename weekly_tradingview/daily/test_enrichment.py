import unittest
from datetime import date,datetime,timezone
from enrichment import (fill_recovery, merge_fundamentals, published_settlement,
                        tt_chunks, tt_story, run_isolated, FINRA_FIELDS, optional_source, supplement_news, enabled)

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

    def test_production_afterhours_not_analyst(self):
        stocks={"NASDAQ:A":{}}
        fill_recovery(stocks,lambda f,s:{"NASDAQ:A":{"postmarket_close":9,"AnalystRating":2}},include_analyst=False)
        self.assertEqual(stocks["NASDAQ:A"],{"postmarket_close":"9"})

    def test_optional_checkpoint_and_failure(self):
        from unittest.mock import patch
        class State:
            data={}
            def read(self,name,default): return self.data.get(name,default)
            def write(self,name,value): self.data[name]=value
        state=State();day=date(2026,12,31);now=datetime(2027,1,1,tzinfo=timezone.utc)
        with patch("enrichment.run_isolated", return_value=({"NASDAQ:A":{"short_volume_ratio":"0.2"}},{"status":"ok"})) as call:
            first=optional_source(state,"finra_volume",{},day,now,60)
            second=optional_source(state,"finra_volume",{},day,now,60)
            self.assertEqual(first[0], second[0]); self.assertTrue(second[1]["checkpoint_reused"])
            call.assert_called_once()
        with patch("enrichment.run_isolated",side_effect=OSError):
            self.assertEqual(optional_source(state,"tickertick",{},day,now,60)[1]["status"],"failed")

    def test_supplement_preserves_core_and_failures(self):
        day=date(2026,12,31); now=datetime(2027,1,1,1,tzinfo=timezone.utc)
        symbols={"A":"NASDAQ:A","B":"NASDAQ:B"}
        def story(t,id,title):
            return tt_story({"title":title,"url":"https://example.com/"+id,"site":"Example","time":int(now.timestamp()*1000),"tickers":[t],"id":id},symbols,day,now,now)[0]
        a=story("A","1","Original earnings report")
        b=story("B","2","New partnership announcement")
        news={"NASDAQ:A":{"status":"headlines","articles":[a]},"NASDAQ:B":{"status":"failed_request","articles":[]}}
        combined, patched, additions=supplement_news([a],news,[a,b],day)
        self.assertEqual(combined,[a,b]); self.assertEqual(additions,[b])
        self.assertEqual(news["NASDAQ:B"]["articles"],[])
        self.assertEqual(patched["NASDAQ:B"]["status"],"failed_request")
