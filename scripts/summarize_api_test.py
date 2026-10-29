"""Save every screener field's coverage and separate API gap additions."""
import csv,json,os,sys
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'src')]
from screener.compact import export_frame,INCOMPATIBLE
from collectors.priority_financials import missing

def main():
    run=os.environ['GITHUB_RUN_ID'];paths=list((ROOT/'outputs/research').glob('*/'+run))
    if len(paths)!=1:raise RuntimeError('No unique saved source directory')
    out=paths[0];frame=pd.read_csv(out/'screener.csv',keep_default_na=False)
    selected=pd.read_csv(out/'selected_basic.csv',keep_default_na=False)
    if len(frame)!=100 or frame.Ticker.tolist()!=selected.Ticker.tolist():
        # The exporter may have ordered rows by an established display rule;
        # retain that fact and require exact membership, never silently lose rows.
        if len(frame)!=100 or set(frame.Ticker)!=set(selected.Ticker):raise RuntimeError('Selected ticker count or membership changed')
    ref=json.loads((ROOT/'docs/reference/research_export_schema.json').read_text())
    beforepath=out/'before_priority_apis.csv'
    before=export_frame(pd.read_csv(beforepath),ref) if beforepath.exists() else pd.DataFrame(columns=frame.columns)
    api=json.loads((out/'priority_apis/priority_api_report.json').read_text()) if (out/'priority_apis/priority_api_report.json').exists() else {}
    mapped={(x['ticker'],x['field']):x for x in api.get('fills',[])}
    rows=[];outcomes=[]
    for field in frame.columns:
        if field=='No.':continue
        have=sum(not missing(x) for x in frame[field]);prior=sum(not missing(x) for x in before.get(field,[]))
        rows.append({'Field':field,'Tickers':len(frame),'Before priority APIs':prior,'After all sources':have,'Missing':len(frame)-have})
        for _,row in frame.iterrows():
            key=(row['Ticker'],field);e=mapped.get(key)
            if not missing(row[field]):status='FOUND';reason='Value present in saved source stage; see native field provenance' if not e else e['provider']+' '+e['source_field']
            elif field in INCOMPATIBLE:status='DEFINITION_UNCLEAR';reason=INCOMPATIBLE[field]
            elif field=='Daily Digest':status='PENDING';reason='Model summaries intentionally excluded from this API collection test'
            else:status='UNRESOLVED';reason='No accepted value after bounded source stage; endpoint failures and stage limits retained in native reports. This is not a claim of exhaustive searching.'
            outcomes.append({'Ticker':row['Ticker'],'Field':field,'Outcome':status,'Reason':reason})
    pd.DataFrame(rows).to_csv(out/'field_coverage.csv',index=False)
    pd.DataFrame(outcomes).to_csv(out/'field_outcomes.csv',index=False)
    native_news=json.loads((out/'keyed_news_discovery_report.json').read_text()) if (out/'keyed_news_discovery_report.json').exists() else {}
    bulk=json.loads((out/'bulk_prices.json').read_text()) if (out/'bulk_prices.json').exists() else {}
    report={'native_news_provider_results':native_news,'bulk_price_results':bulk,'run_id':run,'rows':len(frame),'fields':len(rows),'populated_cells':sum(r['After all sources'] for r in rows),'unpopulated_cells':sum(r['Missing'] for r in rows),
            'priority_api_added_values':len(api.get('fills',[])),'priority_api_requests':len(api.get('requests',[])),
            'selected_order_preserved':frame.Ticker.tolist()==selected.Ticker.tolist(),'selected_tickers_preserved':set(frame.Ticker)==set(selected.Ticker),
            'core_schema_fields':len([f for f in ref['columns'] if f!='No.']), 'core_populated_cells':sum(sum(not missing(v) for v in frame[f]) for f in ref['columns'] if f!='No.' and f in frame),'scope':'API source collection test only. GPT research and model summaries excluded. Unresolved fields are not certified unavailable.',
            'per_provider':{},'source_health':json.loads((out/'health.json').read_text())}
    for r in api.get('requests',[]):
        p=report['per_provider'].setdefault(r['provider'],{'requests':0,'errors':0,'gap_fills':0});p['requests']+=1;p['errors']+=r.get('status')!='OK'
    for r in api.get('fills',[]):report['per_provider'].setdefault(r['provider'],{'requests':0,'errors':0,'gap_fills':0})['gap_fills']+=1
    (out/'api_test_summary.json').write_text(json.dumps(report,indent=2))
    manifest=out/'manifest.json'
    if manifest.exists():
        import hashlib
        x={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file() and p.name!='manifest.json'}
        manifest.write_text(json.dumps(x,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='source_health'}),flush=True)

if __name__=='__main__':main()
