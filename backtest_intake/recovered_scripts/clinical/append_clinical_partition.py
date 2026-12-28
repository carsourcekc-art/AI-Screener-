#!/usr/bin/env python3
"""Verified additive clinical event patch of an immutable V35 Parquet partition.
No price, cap, existing event, existing field, market group or row changes."""
import argparse,collections,datetime as dt,hashlib,json,pathlib,re
import pyarrow as pa,pyarrow.compute as pc,pyarrow.parquet as pq
p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('--expected-sha',required=True);p.add_argument('--candidates',required=True);p.add_argument('--output',required=True);p.add_argument('--validate-existing',action='store_true');a=p.parse_args()
pa.set_cpu_count(2);pa.set_io_thread_count(2)
src=pathlib.Path(a.source);out=pathlib.Path(a.output);out.parent.mkdir(exist_ok=True,parents=True)
assert out.exists() if a.validate_existing else not out.exists()
def sha(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert sha(src)==a.expected_sha
pf=pq.ParquetFile(src);name='recovery_news_events_json';assert name in pf.schema_arrow.names
ncols=pf.schema_arrow.names;field=pf.schema_arrow.field(name)
legacy=[x for x in ('latest_news_title','baseline_latest_news_title','pre_tickertick_latest_news_title','supplemental_news_titles','defeatbeta_latest_news_title') if x in ncols]
def norm(s):return re.sub('[^a-z0-9]+',' ',str(s or '').lower()).strip()
def date(s):
 try:return dt.date.fromisoformat(str(s)[:10])
 except:return None
def exact_legacy(v,normalized):
 if isinstance(v,(list,tuple)):return any(exact_legacy(x,normalized) for x in v)
 if isinstance(v,dict):return exact_legacy(v.get('title'),normalized)
 if not isinstance(v,str) or not v:return False
 if norm(v)==normalized:return True
 if v[0] in '[{':
  try:return exact_legacy(json.loads(v),normalized)
  except:pass
 return False
keyset=set()
for b in pf.iter_batches(columns=['ticker','trade_date'],batch_size=65536,use_threads=False):
 for k in zip(b['ticker'].to_pylist(),b['trade_date'].to_pylist()):
  assert k not in keyset;keyset.add(k)
key=collections.defaultdict(list);ids=set()
for r in pq.read_table(a.candidates).to_pylist():
 k=(r['ticker'],r['trade_date']);assert k in keyset and r['available_on']<r['trade_date']
 assert r['event_id'] not in ids;ids.add(r['event_id']);key[k].append(r)
def dup(old,r):
 for e in old:
  if e.get('event_id')==r['event_id']:return True
  rg=e.get('clinical_registry') or {}
  if rg.get('nct_id')==r['nct_id'] and rg.get('event_kind')==r['event_kind']:
   if r['event_kind']=='registry_results_first_posted' and rg.get('registry_results_first_posted')==json.loads(r['registry_json']).get('registry_results_first_posted'):return True
   if str(e.get('available_on'))==str(r['available_on']):return True
  ep=date(e.get('publication_date') or e.get('available_on'))
  if ep and abs((ep-r['publication_date']).days)<=1 and norm(e.get('title'))==norm(r['title']):return True
  for s in e.get('source_records') or []:
   if s.get('event_key')==r['registry_event_id'] and s.get('source')=='AACT' and e.get('category')==r['category']:return True
 return False
def make(r):
 raw=json.loads(r['registry_json']);p=r['publication_date'].isoformat();av=r['available_on'].isoformat()
 s={'source':'AACT_ClinicalTrials.gov','event_key':r['registry_event_id'],'original_title':r['title'],'publication_date':raw.get('registry_results_first_posted') if r['event_kind']=='registry_results_first_posted' else p,'original_available_on':av,'url':r['source_url'],'publisher':r['publisher'],'identity_quality':r['identity_quality'],'source_qualification':r['evidence_quality'],'identity_evidence':json.loads(r['source_records']),'source_provenance':{'snapshot_observed_on':raw.get('observed_on'),'prior_snapshot_date':raw.get('previous_snapshot_date'),'registry_result_first_posted':raw.get('registry_results_first_posted'),'availability_basis':'official registry first posted date when historically bracketed; first observed snapshot otherwise','not_a_press_release':True}}
 z={'event_id':r['event_id'],'publication_date':p,'available_on':av,'category':r['category'],'title':r['title'],'publisher':r['publisher'],'clinical_registry':raw,'source_association_quality':r['identity_quality'],'source_records':[s]}
 if r.get('outcomes_json'):z['clinical_primary_outcomes']=json.loads(r['outcomes_json'])
 return z
seen=set();counts=collections.Counter();added_by_key={};disp=[]
def transform(b):
 vals=b[name].to_pylist()
 for j,k in enumerate(zip(b['ticker'].to_pylist(),b['trade_date'].to_pylist())):
  if k not in key:continue
  assert k not in seen;seen.add(k)
  old=json.loads(vals[j]) if vals[j] else [];new=[]
  for r in sorted(key[k],key=lambda r:(r['available_on'],r['event_id'])):
   status='added_events'
   if r.get('historical_cik') is not None:
    ci=b['sec_cik'][j].as_py() or b['recovery_sec_cik'][j].as_py()
    if ci!=r['historical_cik']:status='quarantine_historical_cik_mismatch'
   if status=='added_events' and (r.get('historical_cik') is None or r.get('identity_quality')=='verified_dated_SEC_sponsor_relationship'):
    if norm(b['company'][j].as_py())!=norm(r.get('historical_company')):status='quarantine_historical_company_mismatch'
   if status=='added_events' and (dup(old+new,r) or any(exact_legacy(b[c][j].as_py(),norm(r['title'])) for c in legacy)):status='duplicate_actual_partition'
   if status=='added_events':new.append(make(r))
   counts[status]+=1;disp.append({'event_id':r['event_id'],'nct_id':r['nct_id'],'event_kind':r['event_kind'],'ticker':r['ticker'],'trade_date':str(r['trade_date']),'identity_quality':r['identity_quality'],'prior_result_nct':bool(json.loads(r['registry_json']).get('prior_official_result_date')),'status':status})
  if new:
   counts['affected_stock_dates']+=1;counts['previously_empty_recovery_news_dates']+=not bool(old);added_by_key[k]=new
   vals[j]=json.dumps(old+new,ensure_ascii=False,separators=(',',':'))
 return pa.array(vals,type=field.type)
if a.validate_existing:
 for b in pf.iter_batches(batch_size=2048,use_threads=False):transform(b)
else:
 with pq.ParquetWriter(out,pf.schema_arrow,compression='zstd',use_dictionary=True) as w:
  for b in pf.iter_batches(batch_size=2048,use_threads=False):
   cols=list(b.columns);cols[b.schema.get_field_index(name)]=transform(b);w.write_batch(pa.RecordBatch.from_arrays(cols,schema=b.schema))
assert len(seen)==len(key)
q=pq.ParquetFile(out);assert q.schema_arrow==pf.schema_arrow and q.metadata.num_rows==pf.metadata.num_rows
def eq(x,y):
 if x.equals(y):return True
 if pa.types.is_floating(x.type):return pc.all(pc.fill_null(pc.or_kleene(pc.or_kleene(pc.equal(x,y),pc.and_(pc.is_nan(x),pc.is_nan(y))),pc.and_(pc.is_null(x),pc.is_null(y))),False)).as_py() is True
 return False
verify=0
for b,z in zip(pf.iter_batches(batch_size=2048,use_threads=False),q.iter_batches(batch_size=2048,use_threads=False)):
 for col in ncols:
  if col!=name:assert eq(b[col],z[col]),col
 for j,k in enumerate(zip(b['ticker'].to_pylist(),b['trade_date'].to_pylist())):
  before=b[name][j].as_py();after=z[name][j].as_py()
  if k not in added_by_key:assert before==after
  else:
   old=json.loads(before) if before else [];assert json.loads(after)==old+added_by_key[k];verify+=len(added_by_key[k])
assert verify==counts['added_events'] and sha(src)==a.expected_sha
assert len(disp)==len(ids) and sum(counts[k] for k in ('added_events','duplicate_actual_partition','quarantine_historical_company_mismatch','quarantine_historical_cik_mismatch'))==len(ids)
r=dict(prior_sha=a.expected_sha,output_sha=sha(out),output_bytes=out.stat().st_size,rows=q.metadata.num_rows,eligible_unique_target_events=len(ids),counts=dict(counts),all_unchanged_fields_equal=True,all_existing_news_events_preserved=True,original_nonnull_preserved=True,actual_key_validation=True,event_dispositions=disp)
(out.parent/(out.stem+'_receipt.json')).write_text(json.dumps(r,indent=2));print({k:v for k,v in r.items() if k!='event_dispositions'},flush=True)
