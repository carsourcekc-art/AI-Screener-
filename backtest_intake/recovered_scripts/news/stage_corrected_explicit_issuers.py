"""Prepare exact historical-key news candidates with original mismatched source tags
retained, not publish. This validates explicit ticker/company evidence candidates and
keeps all original article provenance. Master merge must independently verify V36.
"""
import pathlib,glob,json,hashlib,duckdb,pyarrow as pa,pyarrow.parquet as pq,collections
D=pathlib.Path(__file__).resolve().parent;src=D/'reports/V35_Corrected_Explicit_Issuer_Candidates.parquet';out=pathlib.Path('/tmp/multisource_recovery/corrected_issuer_by_partition');out.mkdir(exist_ok=True);assert not list(out.glob('part_key=*'))
keys=glob.glob('/tmp/bt-master-merge/news_reference/*_keys.parquet');c=duckdb.connect();c.execute("SET threads=2;SET memory_limit='700MB'")
t=pq.read_table(src);c.register('cand',t)
r=c.execute("""SELECT a.*,k.ticker canonical_ticker,replace(regexp_extract(k.filename,'([^/]+)_keys.parquet$',1),'_V33','') part_key FROM cand a JOIN read_parquet(?,filename=true,union_by_name=true) k ON replace(k.ticker,'.','-')=replace(a.explicit_ticker,'.','-') AND k.trade_date=a.trade_date""",[keys]).to_arrow_table();rows=r.to_pylist();assert len(rows)==t.num_rows
seen=set();new=[];counts=collections.Counter()
for x in rows:
 assert x['pub']<x['trade_date']
 proven=[];seen_src=set()
 for s in json.loads(x['source_provenance']):
  for p in (json.loads(s) if isinstance(s,str) else s):
   key=(p.get('source'),p.get('revision'),p.get('source_file'),p.get('event_key'))
   if key not in seen_src:seen_src.add(key);proven.append(p)
 id=hashlib.sha256((x['canonical_ticker']+'|'+str(x['pub'])+'|'+x['normtitle']).encode()).hexdigest()
 if id in seen:counts['duplicate_corrected_group']+=1;continue
 seen.add(id);counts[x['correction_disposition']]+=1
 new.append(dict(ticker=x['canonical_ticker'],pub=x['pub'],normtitle=x['normtitle'],title=x['title'],publication_raw=next((p.get('publication_raw') for p in proven if p.get('publication_raw')),str(x['pub'])),url=x['url'] or '',publisher=x['publisher'] or '',source_association_count=len(proven),provenance=json.dumps(proven,ensure_ascii=False),event_id=id,trade_date=x['trade_date'],historical_cik=x['historical_cik'],historical_company=x['historical_company'],disposition='eligible_corrected_explicit_issuer_with_historical_key',direct_evidence=True,original_source_tickers=x['original_source_tickers'],attribution_correction=x['correction_disposition'],part_key=x['part_key']))
assert len(rows)==len(new)+counts['duplicate_corrected_group'];c.register('corrected',pa.Table.from_pylist(new));c.execute('COPY (SELECT * FROM corrected ORDER BY part_key,ticker,trade_date,event_id) TO ? (FORMAT PARQUET,PARTITION_BY(part_key),COMPRESSION ZSTD)',[str(out)])
pcounts=dict(c.execute('SELECT part_key,count(*) FROM corrected GROUP BY 1').fetchall());report={'status':'PASS_STAGED_NOT_MERGED','input_explicit_candidates':len(rows),'unique_corrected_candidate_keys':len(new),'counts':dict(counts),'partitions':pcounts};(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n');p=D/'reports/V35_Corrected_Explicit_Issuer_Exact_Key_Assignments.parquet';pq.write_table(pa.Table.from_pylist(new),p,compression='zstd');print(json.dumps({**report,'output':str(p),'sha256':hashlib.file_digest(p.open('rb'),'sha256').hexdigest()}))
