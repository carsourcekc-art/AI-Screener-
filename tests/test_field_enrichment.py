"""Offline source-backed integration checks; no full collector or long backtest."""
import ast
import csv
import io
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'collectors'))
import field_enrichment as enrichment

SAMPLE = json.loads((ROOT/'tests/fixtures/enrichment_samples.json').read_text())


class EnrichmentChecks(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.client = enrichment.TestedEnrichment(SAMPLE['asof'],SAMPLE['cutoff'],self.temp.name,self.temp.name,
                                                session=types.SimpleNamespace())
        self.client.tv=SAMPLE['tradingview']
        self.client.tv_loaded=True

    def frame(self):
        return pd.DataFrame([{'Ticker':t,'Sector':b['Sector'],'Industry':b['Industry']}
                             for t,b in SAMPLE['benchmark'].items()])

    def test_sixty_source_values_and_benchmark_comparisons(self):
        frame=self.client.apply_tradingview(self.frame())
        expected={'Shares Float':(60,60),'EPS Next Q':(56,58),
                  'EPS Growth Quarter Over Quarter':(51,52),'Gross Margin':(56,56),
                  'Operating Margin':(58,58),'EV/EBITDA':(42,45)}
        for field,(passes,compared) in expected.items():
            close=total=0
            for _,row in frame.iterrows():
                reference=SAMPLE['benchmark'][row['Ticker']].get(field)
                ref=enrichment.number(str(reference).replace('%',''))
                value=enrichment.number(row.get(field))
                if value is None or ref is None:
                    continue
                if field=='Shares Float': ref*=1e6
                total+=1
                close+=not enrichment.differs(field,value,ref)
            self.assertEqual((close,total),(passes,compared),field)
        self.assertEqual(len(frame),60)
        for _,row in frame.iterrows():
            self.assertEqual(row['Float Source'],'TradingView float shares')
        self.assertEqual(self.client.fields['PFBC']['Operating Margin']['status'],'NONCOMPARABLE_FINANCIAL')

    def test_missing_and_conflicting_sources_preserve_evidence(self):
        frame=pd.DataFrame([{'Ticker':'WTTR','EPS Next Q':9.0,'Gross Margin':np.nan},
                            {'Ticker':'NO_SUCH_TICKER','EPS Next Q':.5,'Gross Margin':10.0}])
        frame=self.client.apply_tradingview(frame)
        frame=self.client.finalize(frame)
        self.assertNotEqual(frame.iloc[0]['EPS Next Q'],9.0)
        self.assertIn('EPS Next Q',frame.iloc[0]['Enrichment Conflict Fields'])
        self.assertEqual(frame.iloc[1]['EPS Next Q'],.5)
        self.assertEqual(frame.iloc[1]['Gross Margin'],10.0)
        evidence=json.loads((self.client.out/'field_provenance.json').read_text())
        self.assertEqual(evidence['fields']['WTTR']['EPS Next Q']['previous_value'],9.0)
        self.assertFalse(evidence['fields']['NO_SUCH_TICKER']['EPS Next Q']['used_candidate'])
        self.assertIsNone(enrichment.annual_growth(0,1))
        self.assertAlmostEqual(enrichment.annual_growth(-.09,1.23),1466.6666666666667)

    def test_new_float_is_used_before_actual_collector_filter(self):
        source=(ROOT/'collectors/smcolab_extended.py').read_text()
        start=source.index('# Tested float shares must be applied')
        end=source.index('# FINAL U.S. SMALL-CAP FILTER',start)
        # Execute the collector's actual pre-filter enrichment and mask.
        frame=pd.DataFrame([{'Ticker':'WTTR','Yahoo Ticker':'WTTR','Shares Float':5_000_000.,
                             'Foreign Issuer Flag':False}])
        ns={'result_df':frame,'TARGET_DATE':pd.Timestamp(SAMPLE['asof']),
            'fundamental_cache':{}, 'sec_cache':{},
            'NOW_ET':pd.Timestamp(SAMPLE['cutoff']),'CACHE_DIR':Path(self.temp.name),
            'RESULTS_DIR':Path(self.temp.name),'os':__import__('os'),
            'MARKET_CLOSE_ET':pd.Timestamp(SAMPLE['asof']+' 16:00',tz='America/New_York')}
        with patch.object(enrichment,'TestedEnrichment',return_value=self.client):
            exec(source[start:end].rsplit('# ============================================================',1)[0],ns)
        ns.update(MIN_FLOAT=7_500_000,MAX_FLOAT=140_000_000,market_cap_in_range=pd.Series([True]))
        # Extract actual statements regardless of their enclosing branch.
        tree=ast.parse(source)
        selected=[]
        for node in ast.walk(tree):
            if isinstance(node,ast.Assign):
                if any(isinstance(t,ast.Name) and t.id in {'float_in_range_or_missing','final_mask'} for t in node.targets):
                    selected.append(node)
                elif isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Attribute) and isinstance(node.value.func.value,ast.Subscript):
                    part=node.value.func.value
                    if isinstance(part.slice,ast.Name) and part.slice.id=='final_mask': selected.append(node)
        exec(compile(ast.Module(body=sorted(selected,key=lambda n:n.lineno),type_ignores=[]),'<collector actual mask>','exec'),ns)
        self.assertEqual(ns['result_df']['Ticker'].tolist(),['WTTR'])
        self.assertGreater(ns['result_df']['Shares Float'].iloc[0],7_500_000)

    def test_finra_sixty_short_float_and_five_sourced_volume_windows(self):
        frame=self.client.apply_tradingview(self.frame())
        self.client.load_finra=lambda:None
        self.client.short=SAMPLE['finra']
        self.client.short_meta={'source':'FINRA','source_asof':'2026-09-15'}
        volumes={t:enrichment.summarize_volume(bars,pd.Timestamp(SAMPLE['asof']).date(),pd.Timestamp(SAMPLE['cutoff']))
                 for t,bars in SAMPLE['bars'].items()}
        self.client.alpaca_volume=lambda tickers:volumes
        frame=self.client.apply_short_interest(frame)
        close=0
        for _,row in frame.iterrows():
            reference=float(SAMPLE['benchmark'][row['Ticker']]['Short Float'].rstrip('%'))
            close+=abs(row['Short Float']-reference)<=.5
            self.assertEqual(row['Short Interest'],float(SAMPLE['finra'][row['Ticker']]['currentShortPositionQuantity']))
            if row['Ticker'] in volumes:
                self.assertFalse(enrichment.differs('Short Ratio',row['Short Ratio'],SAMPLE['benchmark'][row['Ticker']]['Short Ratio']))
        self.assertEqual(close,60)
        self.assertTrue(all(v['session_count']==63 for v in volumes.values()))

    def test_incomplete_pagination_never_produces_a_ratio(self):
        data=SAMPLE['bars']['WTTR'][-63:]
        replies=iter([({'bars':{'WTTR':data},'next_page_token':'more'},{'fetched_at':'test'}),None])
        self.client.request=lambda *a,**k:next(replies)
        with patch.dict('os.environ',{'ALPACA_API_KEY':'offline-key','ALPACA_SECRET_KEY':'offline-secret'}):
            self.assertEqual(self.client.alpaca_volume(['WTTR']),{})

    def test_short_volume_rejects_future_missing_and_partial_sessions(self):
        bars=SAMPLE['bars']['WTTR'][-63:]
        cutoff=pd.Timestamp(SAMPLE['cutoff']); day=pd.Timestamp(SAMPLE['asof']).date()
        self.assertIsNone(enrichment.summarize_volume(bars[:-1],day,cutoff))
        self.assertIsNone(enrichment.summarize_volume(bars[:62],day,cutoff))
        self.assertIsNone(enrichment.summarize_volume(bars,day,cutoff-pd.Timedelta(days=1)))

    def test_delayed_sip_does_not_use_an_unfinished_regular_session(self):
        self.client.cutoff=pd.Timestamp(SAMPLE['asof']+' 15:54',tz='America/New_York').tz_convert('UTC')
        self.client.request=lambda *a,**k: self.fail('Partial session must not be requested')
        with patch.dict('os.environ',{'ALPACA_API_KEY':'offline-key','ALPACA_SECRET_KEY':'offline-secret'}):
            self.assertEqual(self.client.alpaca_volume(['WTTR']),{})

    def test_finra_published_link_csv_parser_and_exchange_listings(self):
        buf=io.StringIO(); writer=csv.DictWriter(buf,fieldnames=list(SAMPLE['finra']['WTTR']))
        writer.writeheader();writer.writerow(SAMPLE['finra']['WTTR'])
        payload=buf.getvalue().encode()
        def get(url,**kwargs):
            return types.SimpleNamespace(raise_for_status=lambda:None,
                text='<a href="https://cdn.finra.org/equity/otcmarket/biweekly/shrt20260915.csv">file</a><a href="https://cdn.finra.org/equity/otcmarket/biweekly/shrt20261015.csv">future file</a>',content=payload)
        self.client.http=types.SimpleNamespace(get=get)
        self.client.load_finra()
        self.assertEqual(self.client.short['WTTR']['marketClassCode'],SAMPLE['finra']['WTTR']['marketClassCode'])
        self.assertEqual(self.client.short_meta['source_asof'],'2026-09-15')
        self.assertTrue((self.client.root/'finra/shrt20260915.csv.gz').exists())

    def test_real_three_ticker_year_returns_in_actual_collector(self):
        # Reuse the AST loader; it executes actual functions without the full screener.
        sys.path.insert(0,str(ROOT/'tests'))
        from test_collector_fields import functions
        ns=functions()
        expected={'LTRX':60.80,'FEIM':162.23,'SAIC':31.20}
        for ticker,value in expected.items():
            bars=SAMPLE['bars'][ticker]
            frame=pd.DataFrame({k.title():[b[k[0].lower()] for b in bars] for k in ['Open','High','Low','Close','Volume']},
                               index=pd.to_datetime([b['t'] for b in bars],utc=True).tz_convert('America/New_York'))
            actual=ns['technical_snapshot'](frame,ticker)['Performance (Year)']
            self.assertEqual(round(actual,2),value,ticker)


if __name__=='__main__': unittest.main()
