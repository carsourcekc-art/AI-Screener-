#!/usr/bin/env python3
"""Bounded live check of the exact production enrichment module on 60 tickers."""
import json
from pathlib import Path
import sys
import time

import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'collectors'))
from field_enrichment import TestedEnrichment, differs, number


def main():
    started=time.monotonic()
    sample=json.loads((ROOT/'tests/fixtures/enrichment_samples.json').read_text())
    frame=pd.DataFrame([{'Ticker':t,'Sector':b['Sector'],'Industry':b['Industry']}
                        for t,b in sample['benchmark'].items()])
    out=ROOT/'outputs/enrichment-verification'
    client=TestedEnrichment(sample['asof'],sample['cutoff'],out/'cache',out/'sources',budget_seconds=120)
    frame=client.apply_tradingview(frame,float_only=True)
    frame=client.apply_tradingview(frame)
    frame=client.apply_short_interest(frame)
    frame=client.finalize(frame)
    assert len(frame)==60
    summary={}
    for field in ['Shares Float','EPS Growth This Year','EPS Next Q','EPS Growth Quarter Over Quarter',
                  'EPS Surprise','Revenue Surprise %','Gross Margin','Operating Margin','EV/EBITDA','Short Float','Short Ratio']:
        available=compared=close=0
        benchmark_field='Revenue Surprise' if field=='Revenue Surprise %' else field
        for _,row in frame.iterrows():
            a=number(row.get(field)); available+=a is not None
            b=number(str(sample['benchmark'][row['Ticker']].get(benchmark_field,'')).rstrip('%'))
            if field=='Shares Float' and b is not None: b*=1e6
            if a is not None and b is not None:
                compared+=1; close+=not differs(field,a,b)
        summary[field]={'available':available,'comparable':compared,'close':close}
    for field in ['Shares Float','EPS Next Q','Gross Margin','Short Float','Short Ratio']:
        assert summary[field]['available']>=50, f'{field}: source coverage too low'
    # Missing source fields and disagreements remain explicit; never force a match.
    report={'status':'completed','requested':60,'fields':summary,'source_errors':client.errors,
            'elapsed_seconds':round(time.monotonic()-started,3),'production_collector_executed':False,
            'benchmark_session':sample['asof'],'capture_id':client.capture_id,
            'timing_warning':'Current TradingView fields vs Sep29 benchmark; exact export time unknown.'}
    out.mkdir(parents=True,exist_ok=True)
    frame.to_csv(out/'enriched_sample.csv',index=False)
    (out/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
