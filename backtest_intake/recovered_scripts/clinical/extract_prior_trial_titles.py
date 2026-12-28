"""Recover historical titles from the archive observed before a registry
result's publication date, never from later snapshots for earlier screens."""
import concurrent.futures,csv,io,json,pathlib,re,zipfile,collections
import pyarrow.parquet as pq
from extract_postgres_snapshot import entries,lines
from pgdumplib import converters
csv.field_size_limit(100*1024*1024)
D=pathlib.Path(__file__).resolve().parent;RAW=pathlib.Path('/opt/codex/downloads/d8066243-1398-47e4-a526-bcc87acc06f6');O=D/'prior_titles';O.mkdir(exist_ok=True)
def work(task):
 r,targets=task;date=r['snapshot_date'];out=O/(date+'.json');targets=set(targets)
 if out.exists():
  prior=json.loads(out.read_text())
  if set(prior['target_ids'])==targets:return date,len(prior['matched'])
 found={}
 with zipfile.ZipFile(RAW/r['raw_filename']) as z:
  if r['format']=='flat':
   member=next(s for s in z.namelist() if s.endswith('studies.txt'))
   with z.open(member) as a,io.TextIOWrapper(a,encoding='utf-8-sig',newline='') as src:
    for x in csv.DictReader(src,delimiter='|',quotechar='"'):
     n=x.get('nct_id')
     if n in targets:
      assert n not in found;found[n]={k:x.get(k) for k in ('brief_title','official_title','phase','study_type','study_first_posted_date')}
  else:
   d=entries(z,next(x for x in z.namelist() if x.endswith('.dmp')))
   e=next(x for x in d.entries if x.desc=='TABLE DATA' and x.namespace=='ctgov' and x.tag=='studies')
   m=re.search(r'COPY\s+.*?\((.*?)\)\s+FROM\s+stdin',e.copy_stmt,flags=re.S|re.I);hdr=[s.strip().strip('"') for s in m.group(1).split(',')];ni=hdr.index('nct_id')
   for line in lines(d,e):
    raw=line.split('\t',ni+1)
    if raw[ni] not in targets:continue
    row=converters.DataConverter.convert(line);assert len(row)==len(hdr);x=dict(zip(hdr,row));n=x['nct_id'];assert n not in found;found[n]={k:x.get(k) for k in ('brief_title','official_title','phase','study_type','study_first_posted_date')}
 out.write_text(json.dumps({'date':date,'target_ids':sorted(targets),'matched':found},ensure_ascii=False));return date,len(found)
groups=collections.defaultdict(set)
for p in (D/'issuer_stage').glob('*_Combined_Issuer_Candidates.parquet'):
 for r in pq.read_table(p,columns=['nct_id','available_on','observed_on','previous_snapshot_date','event_kind']).to_pylist():
  if r['event_kind']=='registry_results_first_posted' and r['available_on']<r['observed_on']:
   assert r['previous_snapshot_date']<=r['available_on'];groups[str(r['previous_snapshot_date'])].add(r['nct_id'])
src={r['snapshot_date']:r for r in csv.DictReader((D/'download_manifest.csv').open())}
assert set(groups)<=set(src)
with concurrent.futures.ProcessPoolExecutor(max_workers=2) as pool:
 for a in pool.map(work,[(src[d],v) for d,v in sorted(groups.items())]):print(a,flush=True)
print('Prior-title snapshots',len(groups))
