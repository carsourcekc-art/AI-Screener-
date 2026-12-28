#!/usr/bin/env python3
"""Targeted extraction of the actual primary result details from already
downloaded authorized monthly archives. No source redownload, no full restore,
no outcome inference, no future data, no personally identifying contact fields."""
import argparse, collections, concurrent.futures, csv, hashlib, io, json, pathlib, re, zipfile
import pyarrow as pa, pyarrow.parquet as pq
from extract_postgres_snapshot import entries,lines
from pgdumplib import converters
csv.field_size_limit(100*1024*1024)
D=pathlib.Path(__file__).resolve().parent
RAW=pathlib.Path('/opt/codex/downloads/d8066243-1398-47e4-a526-bcc87acc06f6')
O=D/'result_details';O.mkdir(exist_ok=True)
F={
 'outcomes':['id','nct_id','outcome_type','title','time_frame','description','units','units_analyzed','param_type','dispersion_type'],
 'outcome_analyses':['nct_id','outcome_id','non_inferiority_type','param_type','param_value','dispersion_type','dispersion_value','p_value_modifier','p_value','ci_percent','ci_lower_limit','ci_upper_limit','method','estimate_description','groups_description'],
 'outcome_measurements':['nct_id','outcome_id','result_group_id','classification','category','param_type','param_value','dispersion_type','dispersion_value','units','param_value_num','dispersion_value_num'],
 'result_groups':['id','nct_id','result_type','ctgov_group_code','title','description']
}
def reader(z,fmt):
 if fmt=='flat':
  members={pathlib.Path(x.filename).name.removesuffix('.txt'):x for x in z.infolist() if x.filename.endswith('.txt')}
  def rows(t):
   if t not in members:return
   with z.open(members[t]) as raw,io.TextIOWrapper(raw,encoding='utf-8-sig',newline='') as src:
    r=csv.DictReader(src,delimiter='|',quotechar='"')
    for x in r:
     if None in x:raise ValueError('Malformed flat row '+t)
     yield x
  return rows
 d=entries(z,next(x for x in z.namelist() if x.endswith('.dmp')))
 tables={e.tag:e for e in d.entries if e.desc=='TABLE DATA' and e.tag in F and e.namespace=='ctgov'}
 def rows(t):
  if t not in tables:return
  e=tables[t];m=re.search(r'COPY\s+.*?\((.*?)\)\s+FROM\s+stdin',e.copy_stmt or '',flags=re.S|re.I);assert m
  headers=[x.strip().strip('"') for x in m.group(1).split(',')]
  for line in lines(d,e):
   q=converters.DataConverter.convert(line);assert len(q)==len(headers)
   yield dict(zip(headers,q))
 return rows
def work(task):
 r,targets=task;m=r['snapshot_date'][:7].replace('-','');dest=O/f'{m}_primary_details.json';receipt=O/f'{m}_receipt.json'
 if dest.exists() and receipt.exists():
  v=json.loads(receipt.read_text())
  if v.get('status')=='PASS' and set(v['target_nct_ids'])==set(targets) and hashlib.file_digest(dest.open('rb'),'sha256').hexdigest()==v['sha256']:return m,'already verified'
 targets=set(targets);raw=RAW/r['raw_filename'];data={n:{'primary_outcomes':[],'primary_analyses':[],'primary_measurements':[],'result_groups':[]} for n in targets};counts=collections.Counter()
 with zipfile.ZipFile(raw) as z:
  rows=reader(z,r['format']);primary=set();groups=set()
  for x in rows('outcomes'):
   counts['outcomes_scanned']+=1;n=x.get('nct_id')
   if n not in targets:continue
   counts['target_outcomes']+=1
   if str(x.get('outcome_type') or '').lower()!='primary':continue
   primary.add((n,str(x.get('id'))));data[n]['primary_outcomes'].append({k:x.get(k) for k in F['outcomes']});counts['primary_outcomes']+=1
  for t in ('outcome_analyses','outcome_measurements'):
   for x in rows(t):
    counts[t+'_scanned']+=1;n=x.get('nct_id')
    if (n,str(x.get('outcome_id'))) not in primary:continue
    group=x.get('result_group_id')
    if group:groups.add((n,str(group)))
    data[n]['primary_analyses' if t=='outcome_analyses' else 'primary_measurements'].append({k:x.get(k) for k in F[t]});counts[t+'_retained']+=1
  for x in rows('result_groups'):
   counts['result_groups_scanned']+=1;n=x.get('nct_id')
   if n not in targets or (n,str(x.get('id'))) not in groups:continue
   data[n]['result_groups'].append({k:x.get(k) for k in F['result_groups']});counts['result_groups_retained']+=1
 dest.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
 rec={'snapshot_date':r['snapshot_date'],'snapshot_id':r['snapshot_id'],'target_nct_ids':sorted(targets),'targets':len(targets),'with_primary_outcomes':sum(bool(x['primary_outcomes']) for x in data.values()),'with_primary_analyses':sum(bool(x['primary_analyses']) for x in data.values()),'with_primary_measurements':sum(bool(x['primary_measurements']) for x in data.values()),'counts':dict(counts),'sha256':hashlib.file_digest(dest.open('rb'),'sha256').hexdigest(),'status':'PASS'}
 receipt.write_text(json.dumps(rec,indent=2));return m,rec['targets'],rec['with_primary_outcomes'],rec['with_primary_analyses']
def main():
 groups=collections.defaultdict(set)
 for p in (D/'issuer_stage').glob('*_Combined_Issuer_Candidates.parquet'):
  for r in pq.read_table(p,columns=['observed_on','nct_id','event_kind']).to_pylist():
   if r['event_kind']=='registry_results_first_posted':groups[str(r['observed_on'])].add(r['nct_id'])
 sources={r['snapshot_date']:r for r in csv.DictReader((D/'download_manifest.csv').open())}
 assert set(groups)<=set(sources)
 tasks=[(sources[d],sorted(v)) for d,v in sorted(groups.items())]
 with concurrent.futures.ProcessPoolExecutor(max_workers=4) as pool:
  for v in pool.map(work,tasks):print(v,flush=True)
 recs=[json.loads((O/(d[:7].replace('-','')+'_receipt.json')).read_text()) for d in sorted(groups)]
 print(json.dumps({'snapshots':len(recs),'target_snapshot_nct_pairs':sum(x['targets'] for x in recs),'primary_outcomes':sum(x['with_primary_outcomes'] for x in recs),'primary_analyses':sum(x['with_primary_analyses'] for x in recs),'primary_measurements':sum(x['with_primary_measurements'] for x in recs),'unique_nct_ids':len(set().union(*groups.values()))}),flush=True)
if __name__=='__main__':main()
