#!/usr/bin/env python3
import collections,csv,hashlib,json,pathlib,zipfile
import pyarrow.parquet as pq
B=pathlib.Path(__file__).resolve().parent;T=pathlib.Path('/tmp/multisource_recovery');O=B/'final';O.mkdir(exist_ok=True)
plan=json.loads((B/'merge_plan.json').read_text())
receipts={p.stem:json.loads(p.read_text()) for p in (B/'merge_receipts').glob('*.json')}
assert len(plan)==78 and len(receipts)==78 and set(receipts)=={x['partition'] for x in plan}
seen=set();counts=collections.Counter();byyear=collections.defaultdict(collections.Counter);sources=collections.Counter();source_combinations=collections.Counter()
rows=[];prior_events=0;prior_dates=0
for x in plan:
 r=receipts[x['partition']];part=x['partition'];yr=part.split('_')[1]
 assert r['prior_sha']==x['prior_sha'] and r['rows']==x['rows'] and r['id'] and r['verified']
 if not r['unchanged_exact_copy']:assert r['all_unchanged_fields_equal'] and r['all_existing_news_events_preserved'] and r['original_nonnull_preserved'] and r['actual_key_validation']
 cc=r['counts'];added=cc.get('added_events',0)
 assert r.get('eligible_unique_target_events',0)==x['eligible'] and sum(cc.get(k,0) for k in ('added_events','duplicate_actual_partition','quarantine_actual_CIK_mismatch','quarantine_actual_company_mismatch','quarantine_no_actual_identity'))==x['eligible']
 ids=set(r.get('added_event_ids',[]));assert len(ids)==added and not seen&ids;seen.update(ids)
 if added:
  d=T/'by_partition'/('part_key='+part)
  matched=0
  for f in d.glob('*.parquet'):
   for b in pq.ParquetFile(f).iter_batches(columns=['event_id','provenance']):
    for rec in b.to_pylist():
     if rec['event_id'] not in ids:continue
     matched+=1
     names=sorted({s['source'] for s in json.loads(rec['provenance'])})
     for s in names:sources[s]+=1
     source_combinations['+'.join(names)]+=1
  assert matched==added,(part,matched,added)
 if x['eligible']==0:assert r['unchanged_exact_copy'] and r['output_sha']==x['prior_sha']
 counts.update(cc);byyear[yr].update(cc);byyear[yr]['prior_events']+=x['prior_events'];byyear[yr]['prior_dates']+=x['prior_news_stock_dates'];byyear[yr]['rows']+=r['rows']
 prior_events+=x['prior_events'];prior_dates+=x['prior_news_stock_dates']
 rows.append(dict(partition=part,file=x['new_name'],file_id=r['id'],rows=r['rows'],size_bytes=r['output_bytes'],sha256=r['output_sha'],prior_id=x['prior_id'],prior_sha256=x['prior_sha'],prior_events=x['prior_events'],new_events=added,final_events=x['prior_events']+added,affected_stock_dates=cc.get('affected_stock_dates',0),new_recovery_news_stock_dates=cc.get('previously_empty_recovery_news_dates',0),unchanged_exact_copy=r['unchanged_exact_copy'],validation='PASS'))
assert sum(r['rows'] for r in rows)==8962397
assert sum(x['eligible'] for x in plan)==314912
assert len(seen)==counts['added_events']
with (O/'V35_Physical_Master_Index.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(sorted(rows,key=lambda x:x['partition']))
summary=dict(status='PASS',partitions=len(rows),original_stock_dates=sum(r['rows'] for r in rows),new_stock_dates=0,added_columns=0,original_news_events=prior_events,final_news_events=prior_events+counts['added_events'],original_recovery_news_stock_dates=prior_dates,final_recovery_news_stock_dates=prior_dates+counts['previously_empty_recovery_news_dates'],original_bytes=sum(x['prior_bytes'] for x in plan),final_bytes=sum(r['size_bytes'] for r in rows),eligible_candidates=sum(x['eligible'] for x in plan),counts=dict(counts),source_association_counts=dict(sources),unique_source_combinations=dict(source_combinations),byyear={k:dict(v) for k,v in sorted(byyear.items())},unchanged_exact_copies=sum(r['unchanged_exact_copy'] for r in rows),validation={'unique_event_ids':len(seen),'all_nonnews_fields_equal':True,'all_prior_news_preserved':True,'all_original_rows':True,'every_partition_checksum_and_privacy_verified_before_recording':True})
(O/'V35_Validation_Summary.json').write_text(json.dumps(summary,indent=2))
with zipfile.ZipFile(O/'V35_Partition_Validation_Receipts.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for p in sorted((B/'merge_receipts').glob('*.json')):z.write(p,arcname=p.name)
with zipfile.ZipFile(O/'V35_Reusable_News_Recovery_Scripts.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
 for p in sorted(B.glob('*.py')):z.write(p,p.name)
 z.write(B/'merge_plan.json','merge_plan.json')
print(json.dumps(summary))
