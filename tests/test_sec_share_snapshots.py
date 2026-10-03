import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"collectors"))
import gzip,json,unittest
from pathlib import Path
from sec_share_snapshots import extract_share_snapshots,share_candidates
ROOT=Path(__file__).parent/"fixtures"
class ShareChecks(unittest.TestCase):
    def parsed(self,ticker,cutoff='2026-10-01'):
        return extract_share_snapshots(json.loads((ROOT/'sec_share_excerpts.json').read_text())[ticker],cutoff)
    def test_numdotdecimal_ltrx(self):
        d=self.parsed('LTRX');c=share_candidates(d,7.21,44.85e6)
        self.assertEqual(c['listed_shares']['shares'],46705312)
        self.assertEqual(c['float_denominator']['shares'],46594283)
    def test_nested_crct_totals(self):
        d=self.parsed('CRCT');q=[r for r in d['snapshots'] if r['as_of']=='2026-06-30' and r['tag']=='us-gaap:CommonStockSharesOutstanding']
        self.assertEqual(sorted(r['shares'] for r in q),[54587044,154782316,209369360])
    def test_future_cover_excluded(self):
        d=self.parsed('WTTR','2026-07-31')
        self.assertTrue(all(r['as_of']<='2026-07-31' for r in d['snapshots']))
        c=share_candidates(d,19.79,118.04e6,listed_member='us-gaap:CommonClassAMember')
        self.assertNotIn('market_cap',c)
    def test_wttr_no_double_count(self):
        d=self.parsed('WTTR');c=share_candidates(d,19.79,118.04e6,listed_member='us-gaap:CommonClassAMember')
        self.assertAlmostEqual(c['market_cap'],2551779832.68)
        self.assertAlmostEqual(c['float_pct'],92.89114984527612)
    def test_missing_member_not_substituted(self):
        d=self.parsed('CRCT');c=share_candidates(d,6.38,44.92e6,listed_member='unknown:ClassC')
        self.assertIsNone(c['float_pct']);self.assertNotIn('market_cap',c)
    def test_nonshare_segment_rejected(self):
        h='<xbrli:context id="c"><xbrli:instant>2026-06-30</xbrli:instant><xbrldi:explicitMember dimension="gaap:BusinessSegmentAxis">x:Foo</xbrldi:explicitMember></xbrli:context><xbrli:unit id="s"><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unit><ix:nonFraction name="dei:EntityCommonStockSharesOutstanding" contextRef="c" unitRef="s">100</ix:nonFraction>'
        self.assertEqual(extract_share_snapshots(h,'2026-10-01')['status'],'NO_USABLE_SHARE_FACTS')
if __name__=='__main__':unittest.main()
