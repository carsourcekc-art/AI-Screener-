import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"collectors"))
import unittest
from datetime import datetime,timezone
from market_fields import summarize_sip_after_hours
class TestAfterHours(unittest.TestCase):
 def test_auction_administrative_duplicates_and_late_reference_prices(self):
  def row(time,price,size,conditions):return {'t':f'2026-09-30T{time}Z','p':price,'s':size,'c':conditions}
  rows=[row('20:00:00',10,1000,['@','6','X']),row('20:00:01',10,1000,['@','M']),row('20:01:00',11,100,['@','T']),row('20:02:00',50,5,['@','T','I']),row('20:03:00',70,30,['@','T','P']),row('20:04:00',80,50,['@','U']),row('19:59:59',9,900,['@']),row('00:00:00',20,900,['@','T'])]
  # Last row same date midnight precedes session and must be excluded.
  x=summarize_sip_after_hours(rows,datetime(2026,9,30,20,tzinfo=timezone.utc),datetime(2026,10,1,tzinfo=timezone.utc),10,True)
  self.assertEqual(x['close'],50);self.assertEqual(x['volume'],1185);self.assertEqual(x['extended_volume'],185);self.assertAlmostEqual(x['change_pct'],400)
 def test_incomplete_never_looks_complete(self):
  x=summarize_sip_after_hours([],datetime(2026,9,30,20,tzinfo=timezone.utc),datetime(2026,10,1,tzinfo=timezone.utc),10,False)
  self.assertIsNone(x['volume']);self.assertEqual(x['status'],'INCOMPLETE_PAGINATION')
 def test_no_real_extended_price_not_carried_forward(self):
  x=summarize_sip_after_hours([],datetime(2026,9,30,20,tzinfo=timezone.utc),datetime(2026,10,1,tzinfo=timezone.utc),10,True)
  self.assertIsNone(x['close']);self.assertEqual(x['volume'],0)
if __name__=='__main__':unittest.main()
