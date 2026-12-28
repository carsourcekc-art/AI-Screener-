#!/usr/bin/env python3
"""Lossless study-record revisions from original AACT archives. The date a record
is first observed is distinct from all referenced dates including future dates.
No filtering by sponsor, forecast event date, status or missing title. All raw
archive fields remain retained; archive-ingestion metadata can change without a
public registry revision and is not treated as a new catalyst on its own.
"""
import csv,io,zipfile,pathlib,json,gzip,hashlib,re,datetime,collections,argparse
from extract_postgres_snapshot import entries,lines,converters
D=pathlib.Path(__file__).resolve().parent;RAW=pathlib.Path('/opt/codex/downloads/d8066243-1398-47e4-a526-bcc87acc06f6')
INGESTION={'created_at','updated_at','nlm_download_date_description'}
TIMELINE=('start_date','primary_completion_date','completion_date')

def read_studies(p,fmt):
 with zipfile.ZipFile(p) as z:
  if fmt=='flat':
   member=next(x for x in z.namelist() if pathlib.Path(x).name=='studies.txt')
   with z.open(member) as f:
    reader=csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig',newline=''),delimiter='|')
    for r in reader:
     if None in r or not (r.get('nct_id') or '').startswith('NCT'):raise ValueError('invalid study row')
     yield r
  elif fmt=='postgres':
   member=next(f for f in z.namelist() if f.endswith('.dmp'));d=entries(z,member);e=next(e for e in d.entries if e.desc=='TABLE DATA' and e.tag=='studies' and e.namespace=='ctgov');m=re.search(r'COPY\s+.*?\((.*?)\)\s+FROM\s+stdin',e.copy_stmt or '',flags=re.S|re.I);header=[c.strip().strip('"') for c in m.group(1).split(',')]
   for l in lines(d,e):
    vals=converters.DataConverter.convert(l);assert len(vals)==len(header);r=dict(zip(header,vals));assert str(r.get('nct_id')).startswith('NCT');yield r
   d._handle.close()
  else:raise ValueError(fmt)
def norm(r): return {k:None if v in (None,'') else str(v) for k,v in r.items()}
def digest(row):return hashlib.sha256(json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--end',default='2023-12-01');p.add_argument('--out',required=True);a=p.parse_args();out=pathlib.Path(a.out);out.mkdir(parents=True,exist_ok=True)
 inv=sorted(csv.DictReader((D/'download_manifest.csv').open()),key=lambda r:r['snapshot_date']);prev={};prevdate=None
 for x in inv:
  date=x['snapshot_date']
  if date>a.end:break
  current={};n=0;counts=collections.Counter();revisions=out/f'{date}_study_revisions.csv.gz';temp=revisions.with_suffix('.partial');receipt=out/f'{date}_receipt.json'
  if receipt.exists() and revisions.exists():
   rec=json.loads(receipt.read_text());assert rec['status']=='PASS' and rec['previous_snapshot_date']==prevdate and rec['snapshot_id']==x['snapshot_id'] and hashlib.file_digest(revisions.open('rb'),'sha256').hexdigest()==rec['sha256']
   count=0
   with gzip.open(revisions,'rt',encoding='utf8',newline='') as h:
    for rr in csv.DictReader(h):
     full=json.loads(rr['study_json']);public={k:v for k,v in full.items() if k not in INGESTION};assert digest(full)==rr['study_sha256']
     prev[rr['nct_id']]=(digest(public),json.loads(rr['current_timeline_json']));count+=1
   miss=out/f'{date}_not_observed.csv.gz'
   if miss.exists():
    with gzip.open(miss,'rt',encoding='utf8',newline='') as h:
     for rr in csv.DictReader(h):prev.pop(rr['nct_id'])
   assert count==rec['revision_rows'] and len(prev)==rec['total_studies'];prevdate=date;print('Restored verified revision checkpoint',date,flush=True);continue
  with gzip.open(temp,'wt',encoding='utf8',newline='',compresslevel=3) as h:
   w=csv.writer(h);w.writerow(['available_on','previous_observed_on','snapshot_id','nct_id','revision_kind','changed_fields_json','previous_timeline_json','current_timeline_json','study_json','study_sha256'])
   for raw in read_studies(RAW/x['raw_filename'],x['format']):
    r=norm(raw);n+=1;id=r['nct_id'];assert id not in current
    public={k:v for k,v in r.items() if k not in INGESTION};hsh=digest(public)
    timeline={k:r.get(k) for k in r if 'date' in k or 'month_year' in k or 'duration' in k or 'time_frame' in k}; old=prev.get(id); oldhash,oldtimeline=old if old else (None,{})
    current[id]=(hsh,timeline)
    for k in TIMELINE:
     v=r.get(k);typ=(r.get(k+'_type') or '').upper()
     if v and str(v)[:10]>date:
      counts[k+'_future']+=1
      if typ in ('ANTICIPATED','ESTIMATED'):counts[k+'_future_estimated']+=1
    if oldhash==hsh:counts['unchanged_public_study_rows']+=1;continue
    changed_dates=[k for k in sorted(set(timeline)|set(oldtimeline)) if oldtimeline.get(k)!=timeline.get(k)]
    counts['new_or_changed_public_study_rows']+=1
    counts['first_observed_study_rows' if old is None else 'changed_existing_study_rows']+=1
    if any(k in changed_dates for k in TIMELINE):counts['timeline_changed_or_first_observed']+=1
    for k in TIMELINE:
     if k in changed_dates:counts[k+'_change_or_first_seen']+=1
    w.writerow([date,prevdate or '',x['snapshot_id'],id,'first_observed' if old is None else 'public_record_changed',json.dumps(changed_dates,ensure_ascii=False,separators=(',',':')),json.dumps(oldtimeline,ensure_ascii=False,separators=(',',':')),json.dumps(timeline,ensure_ascii=False,separators=(',',':')),json.dumps(r,ensure_ascii=False,separators=(',',':')),digest(r)])
  vanished=set(prev)-set(current);counts['previous_study_not_observed_current_snapshot']=len(vanished)
  if vanished:
   with gzip.open(out/f'{date}_not_observed.csv.gz','wt',encoding='utf8',newline='') as h:
    w=csv.writer(h);w.writerow(['snapshot_date','previous_snapshot_date','nct_id','prior_public_record_sha256']);w.writerows((date,prevdate,id,prev[id][0]) for id in sorted(vanished))
  assert n==counts['new_or_changed_public_study_rows']+counts['unchanged_public_study_rows'];temp.replace(revisions)
  result={'snapshot_date':date,'snapshot_id':x['snapshot_id'],'previous_snapshot_date':prevdate,'total_studies':n,'counts':dict(counts),'revision_rows':counts['new_or_changed_public_study_rows'],'bytes':revisions.stat().st_size,'sha256':hashlib.file_digest(revisions.open('rb'),'sha256').hexdigest(),'availability_basis':'first observed monthly archive; referenced event dates retained regardless of whether in future; original publication/update fields retained; raw full archives retained; not yet issuer-matched master additions','status':'PASS'};receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
  prev=current;prevdate=date
if __name__=='__main__':main()
