import csv,datetime as dt,io,json,collections,pathlib,zipfile,pyarrow.parquet as pq
D=pathlib.Path('aact_recovery');raw=pathlib.Path('/opt/codex/downloads/d8066243-1398-47e4-a526-bcc87acc06f6')
targets={x['nct_id']:x for x in pq.read_table(D/'AACT_Missing_30_Prior_Result_IDs.parquet').to_pylist() if x['registry_results_first_posted']<'2023-12-01'}
assert len(targets)==16
results=collections.defaultdict(list);csv.field_size_limit(100*1024*1024)
for r in csv.DictReader((D/'download_manifest.csv').open()):
 if not r['snapshot_date'].startswith('2020'):continue
 with zipfile.ZipFile(raw/r['raw_filename']) as z:
  members={pathlib.Path(n).name:n for n in z.namelist()}
  studies={};sponsors=collections.defaultdict(list)
  with z.open(members['studies.txt']) as s,io.TextIOWrapper(s,encoding='utf-8-sig',newline='') as h:
   for x in csv.DictReader(h,delimiter='|',quotechar='"'):
    if x['nct_id'] in targets:studies[x['nct_id']]={k:x.get(k) for k in ('brief_title','phase','results_first_posted_date','study_first_posted_date','overall_status')}
  with z.open(members['sponsors.txt']) as s,io.TextIOWrapper(s,encoding='utf-8-sig',newline='') as h:
   for x in csv.DictReader(h,delimiter='|',quotechar='"'):
    if x['nct_id'] in targets and x['lead_or_collaborator'].lower()=='lead':sponsors[x['nct_id']].append({k:x.get(k) for k in ('name','agency_class')})
  for n,x in studies.items():results[n].append(dict(snapshot=r['snapshot_date'],**x,sponsors=sponsors[n]))
(D/'AACT_16_Early_Missing_Result_Review.json').write_text(json.dumps({'targets':targets,'observations':results},indent=2))
for n,r in targets.items():
 q=[(x['snapshot'],x['results_first_posted_date'],[(a['name'],a['agency_class']) for a in x['sponsors']]) for x in results[n]]
 print(n,r['registry_results_first_posted'],q,flush=True)
