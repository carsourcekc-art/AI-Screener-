#!/usr/bin/env python3
"""Build time-safe AACT event candidates with separate first-publication alerts
and later snapshot-observed primary outcome details; no master edits."""
import argparse, pathlib, json, hashlib, collections, datetime as dt, re, csv, duckdb, pyarrow as pa,pyarrow.parquet as pq
D=pathlib.Path(__file__).resolve().parent;O=D/'master_candidates';O.mkdir(exist_ok=True)
def hh(s):return hashlib.sha256(s.encode()).hexdigest()
def dr(x):return str(x) if x is not None else None
def main():
 files=sorted((D/'issuer_stage').glob('*_Combined_Issuer_Candidates.parquet'));rows=[]
 for f in files:rows.extend(pq.read_table(f).to_pylist())
 # One first-result notice per ticker/trial/registry posting date. Preserve
 # earliest demonstrably eligible observation, all later result details distinct.
 rows.sort(key=lambda r:(r['available_on'],r['observed_on'],r['ticker_event_id'] if 'ticker_event_id' in r else r['event_id']))
 seen=set();excluded=[];kept=[];details=[];detail_cache={};title_cache={}
 for r in rows:
  if r['event_kind']=='registry_results_first_posted':
   k=(r['ticker'],r['nct_id'],r['registry_results_first_posted'])
   if k in seen:excluded.append({'event_id':r['event_id'],'reason':'duplicate_nct_first_result_posting'});continue
   seen.add(k)
  p=r['publication_date'];obs=r['observed_on'];hist_company=r.get('historical_company');cik=r.get('historical_cik')
  same=(p==obs)
  event={k:dr(r.get(k)) for k in ('nct_id','event_kind','registry_results_first_posted','prior_official_result_date','observed_on','previous_snapshot_date')}
  if same:
   for k in ('phase_before','phase_after','status_before','status_after','previous_leads','observed_leads','industry_leads','study_type','enrollment','enrollment_type','why_stopped'):event[k]=r.get(k)
  else:
   # Only a dated registry first-result alert is known on the earlier publication date.
   assert r['event_kind']=='registry_results_first_posted' and r['registry_results_first_posted']==p and r['evidence_quality']=='historical_sponsor_bracket_and_registry_posted'
   event['phase_last_pre_publication_snapshot']=r.get('phase_before');event['lead_last_pre_publication_snapshot']=r.get('previous_industry_leads')
  if same:title=r['title']
  else:
   prior_title_file=D/'prior_titles'/(str(r['previous_snapshot_date'])+'.json')
   if prior_title_file not in title_cache:title_cache[prior_title_file]=json.loads(prior_title_file.read_text())['matched'] if prior_title_file.exists() else {}
   prior=title_cache[prior_title_file].get(r['nct_id'],{})
   t=(prior.get('brief_title') or prior.get('official_title') or r['nct_id']).strip()
   title=f"ClinicalTrials.gov first results publicly posted: {t} ({r['nct_id']})"
   event['historical_trial_title']=prior.get('brief_title') or prior.get('official_title')
   event['historical_trial_title_observed_on']=str(r['previous_snapshot_date']) if prior else None
  base=dict(ticker=r['ticker'],trade_date=r['trade_date'],available_on=p,publication_date=p,event_id=r['event_id'],registry_event_id=r['registry_event_id'],nct_id=r['nct_id'],event_kind=r['event_kind'],category=r['category'],title=title,publisher=r['publisher'],source_url=r['source_url'],historical_company=hist_company,historical_cik=cik,identity_quality=r['identity_quality'],evidence_quality=r['evidence_quality'],source_records=r['source_records'],registry_json=json.dumps(event,ensure_ascii=False,default=str),outcomes_json=None)
  if r['event_kind']=='registry_results_first_posted':
   m=str(obs)[:7].replace('-','');f=D/'result_details'/f'{m}_primary_details.json';rpt=D/'result_details'/f'{m}_receipt.json'
   if not f.exists() or not rpt.exists():raise RuntimeError(f'Expected result detail not ready {m}')
   if f not in detail_cache:detail_cache[f]=json.loads(f.read_text())
   v=detail_cache[f].get(r['nct_id'],{})
   if v.get('primary_outcomes'):
    data=json.dumps(v,ensure_ascii=False,separators=(',',':'))
    if same:base['outcomes_json']=data
    else:
     q=dict(base)
     q.update(available_on=obs,publication_date=obs,event_id=hh(r['event_id']+'|detail|'+str(obs)),event_kind='registry_primary_results_observed',category='clinical_registry_primary_result_details',title=f"Clinical trial primary result details observed in AACT: {r['nct_id']}",registry_json=json.dumps({**event,'detail_first_observed_on':str(obs),'phase_at_snapshot':r.get('phase_after'),'status_at_snapshot':r.get('status_after')},ensure_ascii=False,default=str),outcomes_json=data)
     q['trade_date']=None;details.append(q)
  kept.append(base)
 # Candidate original trades were historical; choose detail first eligible trade
 # from unchanged V35 key inventory, matching actual historical issuer at time.
 keyfiles=[str(x) for x in pathlib.Path('/tmp/bt-master-merge/news_reference').glob('*_keys.parquet')]
 identity='/tmp/bt-master-merge/missing_identity/Recovery_Historical_Identity_Overlay.parquet'
 c=duckdb.connect();c.execute("SET threads=2; SET memory_limit='750MB'; SET preserve_insertion_order=false")
 if details:
  c.register('detail_in',pa.Table.from_pylist(details))
  c.execute("""CREATE TEMP TABLE detail_matches AS SELECT d.event_id,min(k.trade_date) trade_date
  FROM detail_in d JOIN read_parquet(?,union_by_name=true) k ON k.ticker=d.ticker AND k.trade_date>d.available_on AND k.trade_date<=d.available_on+INTERVAL '7 days' LEFT JOIN read_parquet(?) i ON k.ticker=i.ticker AND k.trade_date=i.trade_date
  WHERE (d.historical_cik IS NOT NULL AND coalesce(nullif(k.sec_cik,0),nullif(i.recovered_sec_cik,0))=d.historical_cik) OR (d.historical_cik IS NULL AND k.company=d.historical_company)
  GROUP BY 1""",[keyfiles,identity])
  assigned=dict(c.execute("SELECT * FROM detail_matches").fetchall())
  for d in details:
   if d['event_id'] not in assigned:excluded.append({'event_id':d['event_id'],'reason':'detail_no_historical_session'});continue
   d['trade_date']=assigned[d['event_id']];kept.append(d)
 ids=[r['event_id'] for r in kept];assert len(ids)==len(set(ids)) and all(r['trade_date']>r['available_on'] for r in kept)
 # Assign every exact row to its physical immutable V35 partition.
 c.register('cl',pa.Table.from_pylist(kept))
 c.execute("""CREATE TEMP TABLE assignments AS SELECT a.*,replace(regexp_extract(k.filename,'([^/]+)_keys.parquet$',1),'_V33','') part_key FROM cl a JOIN read_parquet(?,filename=true,union_by_name=true) k ON a.ticker=k.ticker AND a.trade_date=k.trade_date""",[keyfiles])
 n,u=c.execute("SELECT count(*),count(DISTINCT event_id) FROM assignments").fetchone();assert n==u==len(kept)
 # V33 key filenames retain historical partition prefix; validate actual manifest.
 manifest={x['partition'] for x in csv.DictReader((D.parent/'multisource_recovery/final/V35_Physical_Master_Index.csv').open())}
 counts=dict(c.execute("SELECT part_key,count(*) FROM assignments GROUP BY 1 ORDER BY 1").fetchall());assert set(counts)<=manifest,(set(counts)-manifest)
 out=O/'by_partition';out.mkdir(exist_ok=True);assert not any(out.glob('part_key=*'))
 c.execute("COPY (SELECT * FROM assignments ORDER BY part_key,ticker,trade_date,event_id) TO ? (FORMAT PARQUET,PARTITION_BY(part_key),COMPRESSION ZSTD)",[str(out)])
 rep={'source_scope':'42 available AACT snapshots May 2020 through December 2023; 29 later months pending and 2 archive gaps', 'source_issuer_associations':len(rows),'exact_eligible_candidates':len(kept),'partitions':counts,'candidate_counts':dict(collections.Counter(r['event_kind'] for r in kept)),'excluded_counts':dict(collections.Counter(r['reason'] for r in excluded)),'excluded':excluded,'note':'Separate snapshot-observed primary outcome details from earlier registry first-publication notice to prevent lookahead. Final V35 actual key and event duplicate check required.'}
 (O/'candidate_assignment_receipt.json').write_text(json.dumps(rep,indent=2));print(json.dumps({k:v for k,v in rep.items() if k!='excluded'},default=str))
if __name__=='__main__':main()
