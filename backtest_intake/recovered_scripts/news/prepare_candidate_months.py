"""Cross-source exact URL/title dedup staging with conservative publication bound.
No original source row removed here; normalize dates only for exact URL + normalized title within 7 days.
Outputs monthly partitioned immutable stage, preserves raw pub/time and source identity."""
import argparse,pathlib,duckdb,hashlib,json
p=argparse.ArgumentParser();p.add_argument('--input',nargs='+',required=True);p.add_argument('--out',required=True);a=p.parse_args();out=pathlib.Path(a.out);out.mkdir(exist_ok=True,parents=True);assert not any(out.glob('month_key=*'))
c=duckdb.connect();c.execute("SET threads=2;SET memory_limit='1600MB';SET preserve_insertion_order=false;SET temp_directory='/tmp/multisource_recovery/spill'")
c.execute("""CREATE TEMP TABLE candidates AS SELECT *,try_cast(publication_date AS DATE) pub,trim(regexp_replace(lower(title),'[^a-z0-9]+',' ','g')) normtitle FROM read_parquet(?,union_by_name=true)""",[a.input])
n=c.execute("SELECT count(*) FROM candidates").fetchone()[0]
assert c.execute("SELECT count(*) FROM candidates WHERE pub IS NULL OR pub<'2020-05-20' OR pub>'2026-05-19' OR ticker IS NULL OR title IS NULL").fetchone()[0]==0
# Group only exact URL and normalized title, per ticker. Raw publication and source event key remain provenance.
c.execute("""CREATE TEMP TABLE canon AS WITH u AS (SELECT ticker, normtitle,url,pub,lag(pub) OVER(PARTITION BY ticker,normtitle,url ORDER BY pub) prev FROM (SELECT DISTINCT ticker,normtitle,url,pub FROM candidates WHERE url IS NOT NULL AND url<>'' AND normtitle<>'')),v AS (SELECT *,sum(CASE WHEN prev IS NULL OR date_diff('day',prev,pub)>7 THEN 1 ELSE 0 END) OVER(PARTITION BY ticker,normtitle,url ORDER BY pub ROWS UNBOUNDED PRECEDING) cluster FROM u) SELECT ticker,normtitle,url,pub,max(pub) OVER(PARTITION BY ticker,normtitle,url,cluster) safe_pub FROM v""")
c.execute("""CREATE TEMP TABLE prepared AS SELECT a.* EXCLUDE(pub,normtitle,publication_date),CAST(coalesce(k.safe_pub,a.pub) AS VARCHAR) publication_date,CAST(a.pub AS VARCHAR) original_publication_date,strftime(coalesce(k.safe_pub,a.pub),'%Y-%m') AS month_key FROM candidates a LEFT JOIN canon k ON a.ticker=k.ticker AND a.normtitle=k.normtitle AND a.url=k.url AND a.pub=k.pub""")
assert c.execute("SELECT count(*) FROM prepared").fetchone()[0]==n
counts=c.execute("SELECT month_key,count(*) FROM prepared GROUP BY 1 ORDER BY 1").fetchall()
c.execute("COPY (SELECT * FROM prepared ORDER BY month_key,ticker,publication_date,event_key) TO ? (FORMAT PARQUET,PARTITION_BY(month_key),COMPRESSION ZSTD)",[str(out)])
r=dict(input_rows=n,output_rows=sum(v for _,v in counts),dates_adjusted=c.execute("SELECT count(*) FROM prepared WHERE publication_date<>original_publication_date").fetchone()[0],months=dict(counts),input_files=[dict(file=str(f),sha=hashlib.file_digest(open(f,'rb'),'sha256').hexdigest()) for f in a.input],note='No candidate associations dropped at staging. Conflicting exact URL/title dates are conservatively grouped at latest source date. Original date and raw text date retained; no full article or pricing columns.')
(out/'prepare_receipt.json').write_text(json.dumps(r,indent=2));print({k:v for k,v in r.items() if k!='input_files'})
