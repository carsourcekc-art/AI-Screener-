import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"collectors"))
import unittest,json,copy
from pathlib import Path
from sec_fiscal_eps import sec_fiscal_transition_eps
class FiscalEPSChecks(unittest.TestCase):
 def setUp(self):self.p=json.loads((Path(__file__).parent/'fixtures/lfcr_fixture.json').read_text())
 def test_real_lfcr_matches_benchmark_within_half_point(self):
  r=sec_fiscal_transition_eps(self.p,'2026-09-30','LFCR')
  self.assertEqual(r['status'],'OK');self.assertLess(abs(r['value']-(-243.04)),.5)
  self.assertTrue(r['fiscal_calendar_changed']);self.assertFalse(r['same_calendar_period'])
 def test_unvalidated_issuer_rejected(self):
  self.assertEqual(sec_fiscal_transition_eps(self.p,'2026-09-30','GYRE')['status'],'UNVALIDATED_ISSUER')
 def test_no_transition_filing_rejected(self):
  for item in self.p['facts']['us-gaap'].values():
   for unit in item['units']:item['units'][unit]=[r for r in item['units'][unit] if r.get('form')!='10-KT']
  self.assertNotEqual(sec_fiscal_transition_eps(self.p,'2026-09-30','LFCR')['status'],'OK')
 def test_mismatched_filing_shares_rejected(self):
  for r in self.p['facts']['us-gaap']['WeightedAverageNumberOfDilutedSharesOutstanding']['units']['shares']:
   if r['end']=='2025-05-25':r['accn']='wrong'
  self.assertNotEqual(sec_fiscal_transition_eps(self.p,'2026-09-30','LFCR')['status'],'OK')
 def test_future_filing_rejected(self):
  self.assertNotEqual(sec_fiscal_transition_eps(self.p,'2026-07-30','LFCR')['status'],'OK')
if __name__=='__main__':unittest.main()
