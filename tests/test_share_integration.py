import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"collectors"))
import gzip,json,tempfile,time,unittest
from pathlib import Path
from datetime import date
import pandas as pd
from sec_share_snapshots import apply_share_exceptions
ROOT=Path(__file__).parent/"fixtures"
class HTTP:
    def __init__(self):self.calls=[]
    def get(self,url,headers,timeout):
        self.calls.append(url)
        ticker='WTTR' if '/1693256/' in url else 'CRCT'
        body=json.loads((ROOT/'sec_share_excerpts.json').read_text())[ticker].encode()
        class Response:
            content=body;text=body.decode();status_code=200
            def raise_for_status(self):pass
        return Response()
class Client:
    def __init__(self,root):
        self.cache_dir=Path(root)/'cache';self.out=Path(root)/'evidence';self.out.mkdir(exist_ok=True)
        self.http=HTTP();self.deadline=time.monotonic()+60;self.cutoff='2026-10-01T07:53:00+00:00';self.target=date(2026,9,30);self.errors=[];self.calls=[];self.fields={}
    def request(self,url,headers,name):
        self.calls.append(url);ticker='WTTR' if '1693256' in url else 'CRCT'
        payload=json.loads((ROOT/'sec_share_submissions.json').read_text())[ticker]
        return payload,{'source_url':url,'fetched_at':'2026-10-03T12:00:00+00:00'}
    def reference(self,p):return str(p)
    def replace(self,frame,index,ticker,field,value,meta,definition,**kwargs):
        old=frame.at[index,field] if field in frame else None
        frame.loc[index,field]=value
        self.fields.setdefault(ticker,{})[field]={'previous_value':old,'metadata':meta,'used_candidate':True}
        return {'used_candidate':True}
class Integration(unittest.TestCase):
    def frame(self):return pd.DataFrame([{'Ticker':'WTTR','Price':19.79,'Shares Float':118.04e6,'Shares Outstanding':40e6,'Market Cap':798e6,'Float %':295}, {'Ticker':'CRCT','Price':6.38,'Shares Float':44.92e6,'Shares Outstanding':55e6,'Market Cap':351e6,'Float %':81.67},{'Ticker':'ZZZ','Price':5,'Shares Float':10e6,'Shares Outstanding':12e6,'Market Cap':60e6,'Float %':83.33}])
    def test_bounded_fetch_cache_and_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            c=Client(folder);f=self.frame();apply_share_exceptions(f,c)
            self.assertEqual(c.errors,[]);self.assertEqual(len(c.calls),2);self.assertEqual(len(c.http.calls),2)
            self.assertAlmostEqual(f.at[0,'Market Cap'],2551779832.68);self.assertAlmostEqual(f.at[1,'Market Cap'],1336255374.08)
            self.assertAlmostEqual(f.at[0,'Float %'],92.89114984527612);self.assertEqual(f.at[2,'Market Cap'],60e6)
            self.assertEqual(c.fields['WTTR']['Market Cap']['metadata']['accession_number'],'0001104659-26-091156')
            apply_share_exceptions(f,c);self.assertEqual(len(c.http.calls),2);self.assertEqual(len(c.calls),2)
            fresh=Client(folder);apply_share_exceptions(self.frame(),fresh)
            self.assertEqual(fresh.errors,[]);self.assertEqual(len(fresh.calls),0);self.assertEqual(len(fresh.http.calls),0)
    def test_unavailable_source_preserves_original(self):
        with tempfile.TemporaryDirectory() as folder:
            c=Client(folder);c.request=lambda *a,**k:None;f=self.frame();old=f.copy();apply_share_exceptions(f,c)
            pd.testing.assert_frame_equal(f,old)
if __name__=='__main__':unittest.main()
