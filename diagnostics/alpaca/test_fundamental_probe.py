"""Short parser/availability tests. Filing snippets are saved SEC evidence."""
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).with_name('fundamental_probe.py')
spec = importlib.util.spec_from_file_location('fundamental_probe_fixture', path)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

class FundamentalProbeTests(unittest.TestCase):
    def test_wttr_class_a_market_cap(self):
        # SEC 10-Q filed2026-08-05, accession0001104659-26-091156.
        html = '<p>As of August 3, 2026, the registrant had 128,942,892 shares of Class A common stock and 9,537,941 shares of Class B common stock outstanding.</p>'
        r = probe.parse_share_cover(html, 'WTTR')
        self.assertEqual(r['class_a'],128942892)
        self.assertAlmostEqual(r['derived_market_cap'],2493755531.28,places=2)
        self.assertLess(abs(r['relative_error_pct']),0.001)
        self.assertIn('not float',r['float_status'])
    def test_crct_two_economic_classes(self):
        # SEC 10-Q filed2026-08-05, accession0001828962-26-000049.
        html = '<p>As of July 29, 2026, the registrant had 54,662,100 shares of Class A Common Stock, and 154,782,316 shares of Class B Common Stock, outstanding.</p>'
        r = probe.parse_share_cover(html, 'CRCT')
        self.assertEqual(r['class_a']+r['class_b'],209444416)
        self.assertAlmostEqual(r['derived_market_cap'],1342538706.56,places=2)
        self.assertLess(abs(r['relative_error_pct']),0.001)
    def test_unknown_or_late_same_day_acceptance_rejected(self):
        cutoff=probe.datetime.fromisoformat(probe.DEFAULT_CUTOFF)
        self.assertFalse(probe._before_cutoff({'filingDate':'2026-09-29'},cutoff))
        self.assertFalse(probe._before_cutoff({'filingDate':'2026-09-29','acceptanceDateTime':'2026-09-30T00:00:00Z'},cutoff))
        self.assertTrue(probe._before_cutoff({'filingDate':'2026-09-29','acceptanceDateTime':'2026-09-29T22:00:00Z'},cutoff))
    def test_purchase_sale_codes_keep_footnotes(self):
        xml='<ownershipDocument><issuer><issuerTradingSymbol>SAIC</issuerTradingSymbol></issuer><nonDerivativeTable><nonDerivativeTransaction><transactionCoding><transactionCode>S</transactionCode></transactionCoding><transactionAmounts><transactionShares><value>10</value><footnoteId id="F1"/></transactionShares><transactionPricePerShare><value>100</value></transactionPricePerShare><transactionAcquiredDisposedCode><value>D</value></transactionAcquiredDisposedCode></transactionAmounts></nonDerivativeTransaction></nonDerivativeTable><footnotes><footnote id="F1">Sale under a trading plan.</footnote></footnotes></ownershipDocument>'
        r=probe.parse_form4(xml);t=r['transactions'][0]
        self.assertEqual(t['signed_purchase_sale_shares'],-10)
        self.assertEqual(t['signed_purchase_sale_value'],-1000)
        self.assertEqual(t['footnote_ids'],['F1'])
        self.assertEqual(r['footnotes'][0]['text'],'Sale under a trading plan.')
        self.assertIsNone(probe.parse_form4(xml.replace('<transactionCode>S','<transactionCode>F'))['transactions'][0]['signed_purchase_sale_shares'])
        self.assertIsNone(probe.parse_form4(xml.replace('<value>D','<value>A'))['transactions'][0]['signed_purchase_sale_shares'])

if __name__=='__main__':unittest.main()
