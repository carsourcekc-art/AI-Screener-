"""Bounded replay of retrieved values against the dated user benchmark."""
import json
import tempfile
import unittest
from pathlib import Path
import pandas as pd
from collectors.field_enrichment import TestedEnrichment, analyst_rating, differs

class RatingChecks(unittest.TestCase):
    def test_saved_provider_values_and_real_enrichment_path(self):
        fixture=json.loads((Path(__file__).parent/'fixtures/ratings_2026_09_30.json').read_text())
        with tempfile.TemporaryDirectory() as directory:
            client=TestedEnrichment('2026-09-30','2026-10-01T07:53:00Z',directory,directory)
            client.tv_loaded=True
            frame=pd.DataFrame([{'Ticker':s} for s in fixture])
            client.tv={s:{'beta_5_year':v['beta'],'recommendation_mark':v['rating']} for s,v in fixture.items()}
            frame=client.apply_tradingview(frame)
            counts={'Beta':[0,0],'Analyst Recom':[0,0]}
            for _, row in frame.iterrows():
                symbol=row['Ticker']; values=fixture[symbol]
                for field, key in [('Beta','benchmark_beta'),('Analyst Recom','benchmark_rating')]:
                    actual=row.get(field); expected=values[key]
                    if expected is not None and pd.notna(actual):
                        counts[field][1]+=1
                        counts[field][0]+=not differs(field,actual,expected)
            self.assertEqual(counts,{'Beta':[252,266],'Analyst Recom':[256,258]})
            client.finalize(frame)
            record=client.fields['CRCT']['Analyst Recom']
            self.assertEqual(record['source_field'],'recommendation_mark')
            self.assertEqual(record['unit'],'rating_1_to_5')
            self.assertIsNone(record['period_end'])

    def test_missing_invalid_and_conflicting_values(self):
        for value in [None, float('nan'), 0, 4]:
            self.assertIsNone(analyst_rating(value))
        with tempfile.TemporaryDirectory() as directory:
            client=TestedEnrichment('2026-09-30','2026-10-01T07:53:00Z',directory,directory)
            client.tv_loaded=True
            client.tv={'YES':{'beta_5_year':1.2,'recommendation_mark':1.75},'BAD':{'recommendation_mark':4}}
            frame=pd.DataFrame([{'Ticker':'YES','Beta':9.,'Analyst Recom':5.},
                                {'Ticker':'MISSING','Beta':.8,'Analyst Recom':2.},
                                {'Ticker':'BAD','Beta':.9,'Analyst Recom':3.}])
            output=client.apply_tradingview(frame)
            self.assertEqual(output.loc[0,'Analyst Recom'],2.5)
            self.assertEqual(output.loc[1,'Beta'],.8)
            self.assertEqual(output.loc[2,'Analyst Recom'],3.)
            self.assertTrue(client.fields['YES']['Beta']['conflict'])
            self.assertTrue(client.fields['YES']['Analyst Recom']['conflict'])
            self.assertFalse(client.fields['MISSING']['Beta']['used_candidate'])

if __name__=='__main__':
    unittest.main()
