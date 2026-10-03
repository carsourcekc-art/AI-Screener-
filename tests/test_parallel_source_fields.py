import sys,json,tempfile,unittest,types,os
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'collectors'))
from market_fields import summarize_sip_after_hours,apply_sip_after_hours
from short_history_fields import apply_short_history
from field_enrichment import TestedEnrichment
ROOT=Path(__file__).parent/'fixtures'
class SourceChecks(unittest.TestCase):
 def test_ten_actual_afterhours_snapshots(self):
  data=json.loads((ROOT/'ah_trades.json').read_text());prices=volumes=changes=0
  for ticker,row in data.items():
   out=summarize_sip_after_hours(row['trades'],datetime(2026,9,30,20,tzinfo=timezone.utc),datetime(2026,10,1,tzinfo=timezone.utc),row['price'],True)
   prices+=abs(out['close']-row['close'])<=.01000001
   volumes+=abs(out['volume']/row['volume']-1)<=.01
   changes+=abs(out['change_pct']-row['change'])<=.5
  self.assertEqual((prices,volumes,changes),(9,10,10))
 def test_market_real_integration_and_incomplete_download_preserves(self):
  data=json.loads((ROOT/'ah_trades.json').read_text())
  with tempfile.TemporaryDirectory() as folder:
   client=TestedEnrichment('2026-09-30','2026-10-01T07:53:00Z',folder,folder)
   client.request=lambda *a,**k:({'trades':{t:v['trades'] for t,v in data.items()},'next_page_token':None},{'fetched_at':'test'})
   frame=pd.DataFrame([{'Ticker':t,'Price':v['price']} for t,v in data.items()])
   with patch.dict(os.environ,{'ALPACA_API_KEY':'test','ALPACA_SECRET_KEY':'test'}):apply_sip_after_hours(frame,client)
   self.assertEqual(frame['After-Hours Volume'].notna().sum(),10)
   self.assertTrue(client.fields['WTTR']['After-Hours Volume']['complete_pagination'])
   prior=frame.copy();client.request=lambda *a,**k:None
   with patch.dict(os.environ,{'ALPACA_API_KEY':'test','ALPACA_SECRET_KEY':'test'}):apply_sip_after_hours(frame,client)
   pd.testing.assert_frame_equal(frame,prior)
 def test_actual_monthly_shorts_are_not_previous_report_cycle(self):
  data=json.loads((ROOT/'short_history.json').read_text())
  raw='symbolCode,currentShortPositionQuantity\n'+''.join(t+','+str(r['previous_month'])+'\n' for t,r in data.items())
  def get(url,**kwargs):
   if 'files' in url:
    self.assertEqual(kwargs['params']['custom_month[month]'],'08')
    return types.SimpleNamespace(text='<a href="https://cdn.finra.org/equity/otcmarket/biweekly/shrt20260831.csv">end</a><a href="https://cdn.finra.org/equity/otcmarket/biweekly/shrt20260814.csv">mid</a>',raise_for_status=lambda:None)
   self.assertIn('20260814',url)
   return types.SimpleNamespace(content=raw.encode(),raise_for_status=lambda:None)
  with tempfile.TemporaryDirectory() as folder:
   client=TestedEnrichment('2026-09-30','2026-10-01T07:53:00Z',folder,folder,session=types.SimpleNamespace(get=get))
   client.short={t:{'currentShortPositionQuantity':r['current']} for t,r in data.items()};client.short_meta={'source_asof':'2026-09-15'}
   frame=pd.DataFrame([{'Ticker':t,'Short Interest Previous Month':1.,'Short Interest Change %':0.} for t in data])
   apply_short_history(frame,client)
   self.assertEqual(client.errors,[])
   for _,row in frame.iterrows():
    reference=data[row.Ticker];self.assertEqual(row['Short Interest Previous Month'],reference['previous_month']);self.assertAlmostEqual(row['Short Interest Change %'],reference['change_pct'])
   self.assertEqual(client.fields['WTTR']['Short Interest Previous Month']['source_asof'],'2026-08-14')
 def test_missing_history_keeps_existing_fields(self):
  with tempfile.TemporaryDirectory() as folder:
   client=TestedEnrichment('2026-09-30','2026-10-01T07:53:00Z',folder,folder)
   frame=pd.DataFrame([{'Ticker':'WTTR','Short Interest Previous Month':12.}]);original=frame.copy();apply_short_history(frame,client);pd.testing.assert_frame_equal(frame,original)
if __name__=='__main__':unittest.main()
