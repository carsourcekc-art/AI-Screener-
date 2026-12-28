#!/usr/bin/env python3
"""Inventory each original AACT table and field from all available local archives.
No field or original row is discarded and no new archive downloads are needed.
Compare with prior deliberately narrow screening projection. Archive availability date
is separate from every date value contained in a record.
"""
import csv,io,json,pathlib,zipfile,collections,hashlib,sys,re
from extract_snapshot import FIELDS
from extract_postgres_snapshot import entries
D=pathlib.Path(__file__).resolve().parent;OUT=D/'availability_audit';OUT.mkdir(exist_ok=True)
RAW=pathlib.Path('/opt/codex/downloads/d8066243-1398-47e4-a526-bcc87acc06f6')
rows=[];stats=[];missing=[];all_tables=set();all_fields=set()
for x in csv.DictReader((D/'download_manifest.csv').open()):
 p=RAW/x['raw_filename'];date=x['snapshot_date'];fields=0;tables=0
 with zipfile.ZipFile(p) as z:
  if x['format']=='postgres':
   member=next(f for f in z.namelist() if f.endswith('.dmp'));d=entries(z,member)
   for e in d.entries:
    if e.desc!='TABLE DATA':continue
    match=re.search(r'COPY\s+.*?\((.*?)\)\s+FROM\s+stdin',e.copy_stmt or '',flags=re.S|re.I)
    if not match:continue
    table=e.tag if e.namespace=='ctgov' else f'{e.namespace}.{e.tag}';tables+=1;all_tables.add(table);header=[c.strip().strip('"') for c in match.group(1).split(',')]
    for idx,col in enumerate(header):
     fields+=1;all_fields.add((table,col));projected=table in FIELDS and col in FIELDS[table]
     rows.append((date,x['snapshot_id'],table,idx+1,col,'retained_in_prior_projection' if projected else 'not_projected_original_archive_preserved','',''))
    if table in FIELDS:
     for col in FIELDS[table]:
      if col not in header:missing.append((date,table,col))
   d._handle.close()
  for f in z.infolist():
   if not f.filename.endswith('.txt'):continue
   table=pathlib.Path(f.filename).stem;tables+=1;all_tables.add(table)
   with z.open(f) as raw:
    header=next(csv.reader(io.TextIOWrapper(raw,encoding='utf-8-sig',newline=''),delimiter='|'),[])
   if not header:raise RuntimeError(f'{date} {table} empty header')
   for idx,col in enumerate(header):
    fields+=1;all_fields.add((table,col)); projected=table in FIELDS and col in FIELDS[table]
    rows.append((date,x['snapshot_id'],table,idx+1,col,'retained_in_prior_projection' if projected else 'not_projected_original_archive_preserved',f.file_size,f.compress_size))
   if table in FIELDS:
    for col in FIELDS[table]:
     if col not in header:missing.append((date,table,col))
 assert tables>0, f'No readable table schemas: {date}'
 stats.append((date,x['snapshot_id'],tables,fields,p.stat().st_size))
 print(date,tables,fields,flush=True)
def write(name,head,rs):
 with (OUT/name).open('w',newline='',encoding='utf-8') as f:w=csv.writer(f);w.writerow(head);w.writerows(rs)
write('AACT_42_Snapshot_Original_Field_Audit.csv',['snapshot_date','snapshot_id','table','ordinal','field','prior_projection_disposition','table_uncompressed_bytes','table_compressed_bytes'],rows)
write('AACT_42_Snapshot_Table_Field_Totals.csv',['snapshot_date','snapshot_id','original_tables','original_field_occurrences','original_archive_bytes'],stats)
write('AACT_Prior_Projection_Fields_Absent_In_Source.csv',['snapshot_date','table','field'],missing)
union=collections.defaultdict(lambda:{'snapshots':set(),'projected':0,'not_projected':0})
for date,sid,t,ordinal,f,d,*_ in rows:
 a=union[(t,f)];a['snapshots'].add(date);a['projected' if d.startswith('retained') else 'not_projected']+=1
write('AACT_Original_Field_Union_Audit.csv',['table','field','snapshots_present','prior_projection_count','not_projected_count'],[(t,f,len(a['snapshots']),a['projected'],a['not_projected']) for (t,f),a in sorted(union.items())])
report={'snapshots':len(stats),'raw_archives_bytes':sum(s[-1] for s in stats),'distinct_original_tables':len(all_tables),'distinct_table_field_pairs':len(all_fields),'field_occurrences':len(rows),'prior_projected_occurrences':sum(r[5].startswith('retained') for r in rows),'prior_unprojected_occurrences':sum(r[5].startswith('not_projected') for r in rows),'prior_projected_distinct':sum(any(a['projected'] for a in [v]) for v in union.values()),'original_archive_preservation':'Full raw records retained in original ZIPs; progressive byte-verified transfer to private Drive. Inventory counts columns, not populated cells. Screening recovery is separate.'}
(OUT/'AACT_42_Schema_Audit_Summary.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
