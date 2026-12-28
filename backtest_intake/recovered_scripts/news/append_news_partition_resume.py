"""Adapt V34 official filing patch to verified source-tagged incremental news. Never edit source file.
All prior fields except JSON extension column checked equal, all original event records unchanged."""
import argparse,collections,datetime as dt,hashlib,json,pathlib,re
import pyarrow as pa,pyarrow.compute as pc,pyarrow.parquet as pq
p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('--expected-sha',required=True);p.add_argument('--dispositions',nargs='+',required=True);p.add_argument('--output',required=True);p.add_argument('--validate-existing',action='store_true');a=p.parse_args();pa.set_cpu_count(2);pa.set_io_thread_count(2)
src=pathlib.Path(a.source);out=pathlib.Path(a.output);out.parent.mkdir(exist_ok=True,parents=True);assert out.exists() if a.validate_existing else not out.exists()
def sha(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert sha(src)==a.expected_sha
pf=pq.ParquetFile(src);name='recovery_news_events_json';assert name in pf.schema_arrow.names
dates=pf.read if False else None
# Only exact keys which physically exist in this one partition. All eligible assignments across full master must be accounted separately in final receipt.
keyset=set()
for b in pf.iter_batches(columns=['ticker','trade_date'],batch_size=65536):
 for r in zip(b['ticker'].to_pylist(),b['trade_date'].to_pylist()):
  assert r not in keyset
  keyset.add(r)
def norm(s):return re.sub('[^a-z0-9]+',' ',(s or '').lower()).strip()
def d(s):
 try:return dt.date.fromisoformat(str(s)[:10])
 except:return None
key=collections.defaultdict(list);seen_candidate=set();status=collections.Counter()
for f in a.dispositions:
 for b in pq.ParquetFile(f).iter_batches(batch_size=8192):
  for r in b.to_pylist():
   if not r['disposition'].startswith('eligible_'):continue
   k=(r['ticker'],r['trade_date'])
   if k not in keyset:continue
   assert r['pub']<r['trade_date']
   if r['event_id'] in seen_candidate:status['repeat_input_event_id']+=1;continue
   seen_candidate.add(r['event_id']);key[k].append(r)
seen=set();counts=collections.Counter();added_by_key={};field=pf.schema_arrow.field(name);ncols=pf.schema_arrow.names
def match(old,rr):
 for x in old:
  if x.get('event_id')==rr['event_id']:return True
  op=d(x.get('publication_date'));rp=rr['pub']
  if op and norm(x.get('title'))==rr['normtitle'] and abs((op-rp).days)<=1:return True
  for sr in x.get('source_records') or []:
   od=d(sr.get('publication_date') or x.get('publication_date'))
   if od and norm(sr.get('original_title') or x.get('title'))==rr['normtitle'] and (abs((od-rp).days)<=1 or (rr.get('url') and rr['url']==sr.get('url') and abs((od-rp).days)<=7)):return True
 return False
def make(r):
 p=r['pub'].isoformat();quality=r['disposition'];records=[]
 for s in json.loads(r['provenance']):
  records.append(dict(source=s['source'],event_key=s['event_key'],original_title=s['original_title'],publication_date=s.get("original_publication_date") or p,original_available_on=p,url=s.get('url') or '',publisher=s.get('publisher') or '',identity_quality='historical_CIK' if r.get('historical_cik') else 'historical_company_only',source_qualification=quality,source_provenance=dict(revision=s['revision'],source_file=s['source_file'],publication_raw=s['publication_raw']),legacy_match='not_seen_in_V34'))
 return dict(event_id=r['event_id'],publication_date=p,available_on=p,category='source_tagged_news',title=r['title'],publisher=r['publisher'] or '',source_association_quality=quality,source_records=records)
def transform(b):
 vals=b[name].to_pylist()
 for j,k in enumerate(zip(b['ticker'].to_pylist(),b['trade_date'].to_pylist())):
  if k not in key:continue
  assert k not in seen;seen.add(k)
  old=json.loads(vals[j]) if vals[j] else [];new=[]
  for r in sorted(key[k],key=lambda r:(r['pub'],r['event_id'])):
   if r.get('historical_cik'):
    ci=b['sec_cik'][j].as_py() or b['recovery_sec_cik'][j].as_py()
    if ci!=r['historical_cik']:counts['quarantine_actual_CIK_mismatch']+=1;continue
   elif r.get('historical_company'):
    if norm(b['company'][j].as_py())!=norm(r['historical_company']):counts['quarantine_actual_company_mismatch']+=1;continue
   elif not r.get('direct_evidence'):
    counts['quarantine_no_actual_identity']+=1;continue
   if match(old+new,r):counts['duplicate_actual_partition']+=1;continue
   new.append(make(r));counts['added_events']+=1
  if new:
   counts['affected_stock_dates']+=1;counts['previously_empty_recovery_news_dates']+=not bool(old);added_by_key[k]=new
   vals[j]=json.dumps(old+new,ensure_ascii=False,separators=(',',':'))
 return pa.array(vals,type=field.type)
if a.validate_existing:
 for b in pf.iter_batches(batch_size=2048,use_threads=False):transform(b)
else:
 with pq.ParquetWriter(out,pf.schema_arrow,compression='zstd',use_dictionary=True) as w:
  for b in pf.iter_batches(batch_size=2048,use_threads=False):
   arr=transform(b);cols=list(b.columns);cols[b.schema.get_field_index(name)]=arr;w.write_batch(pa.RecordBatch.from_arrays(cols,schema=b.schema))
assert len(seen)==len(key)
q=pq.ParquetFile(out);assert q.schema_arrow==pf.schema_arrow and q.metadata.num_rows==pf.metadata.num_rows
def equal(x,y):
 if x.equals(y):return True
 if pa.types.is_floating(x.type):return pc.all(pc.fill_null(pc.or_kleene(pc.or_kleene(pc.equal(x,y),pc.and_(pc.is_nan(x),pc.is_nan(y))),pc.and_(pc.is_null(x),pc.is_null(y))),False)).as_py() is True
 return False
verify=0
for b,z in zip(pf.iter_batches(batch_size=2048,use_threads=False),q.iter_batches(batch_size=2048,use_threads=False)):
 for col in ncols:
  if col!=name:assert equal(b[col],z[col]),col
 for j,k in enumerate(zip(b['ticker'].to_pylist(),b['trade_date'].to_pylist())):
  before=b[name][j].as_py();after=z[name][j].as_py()
  if k not in added_by_key:assert before==after
  else:
   old=json.loads(before) if before else [];assert json.loads(after)==old+added_by_key[k];verify+=len(added_by_key[k])
assert verify==counts['added_events'] and sha(src)==a.expected_sha
assert counts['added_events']+counts['duplicate_actual_partition']+counts['quarantine_actual_CIK_mismatch']+counts['quarantine_actual_company_mismatch']+counts['quarantine_no_actual_identity']==len(seen_candidate)
r=dict(file=src.name,prior_sha=a.expected_sha,output_sha=sha(out),output_bytes=out.stat().st_size,rows=q.metadata.num_rows,eligible_unique_target_events=len(seen_candidate),counts=dict(counts),duplicate_input=dict(status),all_unchanged_fields_equal=True,all_existing_news_events_preserved=True,original_nonnull_preserved=True,actual_key_validation=True,added_event_ids=[e['event_id'] for rs in added_by_key.values() for e in rs])
(out.parent/(out.stem+'_receipt.json')).write_text(json.dumps(r,indent=2));print({k:v for k,v in r.items() if k!='added_event_ids'},flush=True)
