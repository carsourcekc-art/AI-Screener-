import collections,csv,datetime,glob,json,pathlib,zipfile
import pyarrow.parquet as pq
D=pathlib.Path(__file__).resolve().parent
F=D/'final';F.mkdir(exist_ok=True)
plan=json.loads((D/'v36_merge_plan.json').read_text())
base={r['partition']:r for r in plan}
receipts={p.stem:json.loads(p.read_text()) for p in (D/'v36_receipts').glob('*.json')}
assert set(base)==set(receipts) and len(receipts)==78,(len(base),len(receipts))
supp=json.loads((D/'supplement_16/master_candidates/candidate_assignment_receipt.json').read_text())
assert all(receipts[k].get('supplemental_chain_sha') for k in supp['partitions'])
tot=collections.Counter();byyear=collections.defaultdict(collections.Counter);kinds=collections.Counter();statuses=collections.Counter();dispositions=collections.defaultdict(list)
idx=[];all_event_ids=set()
for k,r in sorted(receipts.items()):
 b=base[k]; assert r['verified'] and r['prior_sha']==b['sha256'] and r['prior_id']==b['file_id'] and int(r['rows'])==int(b['rows'])
 ds=r.get('event_dispositions',[]);c=r.get('counts',{})
 assert len(ds)==int(b['eligible'])+supp['partitions'].get(k,0),(k,len(ds),b['eligible'])
 assert len(ds)==len({d['event_id'] for d in ds}) and not all_event_ids.intersection(d['event_id'] for d in ds)
 all_event_ids.update(d['event_id'] for d in ds)
 for d in ds:
  statuses[d['status']]+=1
  if d['status']=='added_events':kinds[d['event_kind']]+=1
  if d['event_kind']=='registry_results_first_posted':dispositions[d['nct_id']].append(d)
 assert sum(d['status']=='added_events' for d in ds)==c.get('added_events',0)
 assert len({(d['ticker'],d['trade_date']) for d in ds if d['status']=='added_events'})==c.get('affected_stock_dates',0)
 if not r.get('unchanged_exact_copy'):assert all(r.get(x) for x in ['all_unchanged_fields_equal','all_existing_news_events_preserved','original_nonnull_preserved','actual_key_validation'])
 else: assert r['output_sha']==b['sha256']
 tot.update(c);y=byyear[k.split('_')[1]];y.update(c);y['rows']+=r['rows']
 idx.append(dict(partition=k,file=r['file'],file_id=r['id'],rows=r['rows'],size_bytes=r['output_bytes'],sha256=r['output_sha'],prior_id=r['prior_id'],prior_sha256=r['prior_sha'],prior_events=b['final_events'],new_events=c.get('added_events',0),final_events=int(b['final_events'])+c.get('added_events',0),affected_stock_dates=c.get('affected_stock_dates',0),new_recovery_news_stock_dates=c.get('previously_empty_recovery_news_dates',0),unchanged_exact_copy=r['unchanged_exact_copy'],validation='PASS'))
assert len({x['file_id'] for x in idx})==78 and len({x['file'] for x in idx})==78
assert sum(x['rows'] for x in idx)==8962397
assert len(all_event_ids)==25995+14 and sum(statuses.values())==len(all_event_ids)
assert sum(kinds.values())==tot['added_events']
def write_csv(path,rows):
 with path.open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
write_csv(F/'V36_Physical_Master_Index.csv',idx)
# Trace all previously downloaded official results, distinguishing archive gaps, unmatched, and actual writes.
registry=collections.defaultdict(list);matches=collections.defaultdict(list)
for path in sorted(D.glob('AACT_20*_Semantic_v3_Candidates.parquet'))+[D/'supplement_16/AACT_2020_Semantic_v3_Candidates.parquet']:
 for e in pq.read_table(path,columns=['nct_id','event_kind','industry_leads','previous_industry_leads','evidence_quality','observed_on','available_on']).to_pylist():
  if e['event_kind']=='registry_results_first_posted':registry[e['nct_id']].append(e)
for path in sorted((D/'issuer_stage').glob('AACT_20*_Combined_Issuer_Candidates.parquet'))+[D/'supplement_16/issuer_stage/AACT_2020_Combined_Issuer_Candidates.parquet']:
 for e in pq.read_table(path,columns=['nct_id','event_kind','ticker','identity_quality']).to_pylist():
  if e['event_kind']=='registry_results_first_posted':matches[e['nct_id']].append(e)
records=[];priorcounts=collections.Counter()
for p in pq.read_table(D/'clinical_results_prior.parquet').to_pylist():
 n=p['nct_id'];posted=p['registry_results_first_posted']; rr=registry[n];mm=matches[n];dd=dispositions[n]
 hist=sorted({s for e in rr for s in (e['industry_leads'] or [])});bracket=any(e['evidence_quality']=='historical_sponsor_bracket_and_registry_posted' for e in rr)
 processed=[d for d in dd if d['status']=='added_events'];dups=[d for d in dd if d['status']=='duplicate_actual_partition']
 if processed:status='added_to_V36'
 elif dups:status='duplicate_already_present'
 elif dd:status='quarantined_historical_identity'
 elif posted> '2023-12-01':status='pending_later_snapshot'
 elif posted=='2023-12-01' and not rr:status='pending_next_snapshot_same_day'
 elif not rr:status='unresolved_archive_result_not_observed'
 elif not hist:status='historical_industry_lead_not_observed'
 elif not mm:status='no_unique_eligible_historical_public_issuer_or_session'
 else:status='issuer_candidate_no_eligible_exact_master_row'
 priorcounts[status]+=1;priorcounts['historical_registry_result_observed']+=bool(rr);priorcounts['historical_industry_lead_observed']+=bool(hist);priorcounts['historical_sponsor_bracket_and_registry_posted']+=bracket;priorcounts['issuer_candidate_nct_ids']+=bool(mm)
 records.append(dict(nct_id=n,official_first_posted=posted,source_url=p['source_url'],historical_registry_observed=bool(rr),historical_industry_lead='; '.join(hist),historical_sponsor_bracket=bracket,historical_snapshot_dates='; '.join(sorted({str(e['observed_on']) for e in rr})),candidate_tickers='; '.join(sorted({e['ticker'] for e in mm})),actual_added_tickers='; '.join(sorted({e['ticker'] for e in processed})),duplicate_tickers='; '.join(sorted({e['ticker'] for e in dups})),actual_dispositions='; '.join(sorted({e['ticker']+':'+e['status'] for e in dd})),resolution=status))
assert len(records)==14445
write_csv(F/'AACT_Prior_14445_Result_Resolution.csv',records)
with zipfile.ZipFile(F/'V36_Partition_Receipts.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for sub in ['v36_receipts','v36_supplement_receipts']:
  for p in (D/sub).glob('*.json'):z.write(p,p.relative_to(D))
 for p in [D/'supplement_16/master_candidates/candidate_assignment_receipt.json',D/'AACT_16_Early_Missing_Result_Review.json',D/'AACT_Source_Coverage_Audit.csv']:z.write(p,p.relative_to(D))
summary=dict(status='PASS_PARTIAL_SOURCE_COVERAGE',partitions=78,original_stock_dates=8962397,new_stock_dates=0,added_columns=0,original_recovery_news_events=1206665,final_recovery_news_events=1206665+tot['added_events'],original_recovery_news_stock_dates=602024,final_recovery_news_stock_dates=602024+tot['previously_empty_recovery_news_dates'],counts=dict(tot),candidate_associations=len(all_event_ids),event_types=dict(kinds),disposition_counts=dict(statuses),by_year={k:dict(v) for k,v in sorted(byyear.items())},source_snapshot_coverage=dict(requested=73,available=71,extracted_verified=42,pending=29,unavailable=['2021-07','2022-08'],last_snapshot='2023-12-01'),prior_official_results=dict(total=14445,**dict(priorcounts)),source_bytes=sum(int(b['size_bytes']) for b in plan),final_bytes=sum(x['size_bytes'] for x in idx),unchanged_exact_copies=sum(x['unchanged_exact_copy'] for x in idx),original_fields_and_events_preserved=True,source_and_partition_end_to_end_verified=True,remaining_blocker='29 available official snapshots January 2024 through May 2026 require approved AACT API access or writable streaming storage; no full six-year AACT completion claim.')
(F/'V36_Validation_Summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
