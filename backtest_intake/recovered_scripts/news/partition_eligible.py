import pathlib,json,glob,duckdb,hashlib,collections
root=pathlib.Path('/tmp/multisource_recovery');out=root/'by_partition';out.mkdir(exist_ok=True);assert not any(out.glob('part_key=*'))
ds=sorted(glob.glob(str(root/'dispositions/*_dispositions.parquet')));keys=sorted(glob.glob('/tmp/bt-master-merge/news_reference/*_keys.parquet'));assert len(keys)==78
c=duckdb.connect();c.execute("SET threads=2;SET memory_limit='1400MB';SET preserve_insertion_order=false;SET temp_directory='/tmp/multisource_recovery/spill'")
c.execute("CREATE TEMP TABLE eligible AS SELECT * FROM read_parquet(?) WHERE starts_with(disposition,'eligible_')",[ds])
n,uniq=c.execute("SELECT count(*),count(DISTINCT event_id) FROM eligible").fetchone();assert n==uniq
c.execute("""CREATE TEMP TABLE assignments AS SELECT a.*,regexp_extract(k.filename,'([^/]+)_keys.parquet$',1) AS part_key FROM eligible a JOIN read_parquet(?,filename=true,union_by_name=true) k ON a.ticker=k.ticker AND a.trade_date=k.trade_date""",[keys])
assert c.execute("SELECT count(*),count(DISTINCT event_id) FROM assignments").fetchone()==(n,n)
counts=c.execute("SELECT part_key,count(*) FROM assignments GROUP BY 1 ORDER BY 1").fetchall();assert sum(v for _,v in counts)==n
c.execute("COPY (SELECT * FROM assignments ORDER BY part_key,ticker,trade_date,event_id) TO ? (FORMAT PARQUET,PARTITION_BY(part_key),COMPRESSION ZSTD)",[str(out)])
r=dict(eligible=n,unique_events=uniq,partition_counts=dict(counts),affected_partitions=len(counts),input_disposition_files=len(ds),full_baseline_partitions=len(keys),note='Exact ticker/date mapping from unchanged V34 inherited 78 keys; final actual baseline SHA and value/event validation still required. No missing or duplicate assignment.')
(out/'partition_receipt.json').write_text(json.dumps(r,indent=2));print(r)
