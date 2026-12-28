"""Monthly source-tag reconciliation, adapted from V34 exact-key/90-day title and fanout review.
Input: candidate Parquet(s) already SHA-verified, actual V33 title/key projections kept by V34,
V34 event assignments and final official-event patch. Output is staged disposition, never master mutation.
Run across complete selected inputs for real production; a pilot is not a release."""
import argparse, pathlib, datetime as dt, json, hashlib, re, duckdb, pyarrow.parquet as pq
p=argparse.ArgumentParser();p.add_argument('--input',nargs='+',required=True);p.add_argument('--month',required=True);p.add_argument('--out',required=True);p.add_argument('--refs',default='/tmp/bt-master-merge');p.add_argument('--official',default='/tmp/bt-corrected/Fenrix_Official_New_Events_Staged.json');a=p.parse_args()
out=pathlib.Path(a.out);out.mkdir(exist_ok=True,parents=True);root=pathlib.Path(a.refs)
first=dt.date.fromisoformat(a.month+'-01');end=(first.replace(day=28)+dt.timedelta(days=4)).replace(day=1)-dt.timedelta(days=1)
cfg=json.load(open(root/'v33_config.json'))
def months(st,en):
 d=st.replace(day=1);rs=[]
 while d<=en:
  rs.append(d.strftime('%Y-%m'));d=(d.replace(day=28)+dt.timedelta(days=4)).replace(day=1)
 return rs
need=months(max(dt.date(2020,5,20),first-dt.timedelta(days=90)),min(dt.date(2026,5,19),end+dt.timedelta(days=90)))
def refs(kind):
 return [str(root/'news_reference'/(pathlib.Path(f['name']).stem+'_'+kind+'.parquet')) for m in need for f in cfg[m]]
k=refs('keys');t=refs('titles');assert all(pathlib.Path(x).exists() for x in k+t)
ann=[str(root/'news_final_events'/'annual'/f'Recovery_News_Event_Assignments_{y}.parquet') for y in sorted(set(m[:4] for m in need))];assert all(pathlib.Path(x).exists() for x in ann)
identity=str(root/'missing_identity'/'Recovery_Historical_Identity_Overlay.parquet')
c=duckdb.connect();c.execute("SET threads=2; SET memory_limit='1000MB'; SET preserve_insertion_order=false; SET temp_directory='/tmp/multisource_recovery/spill'")
# Keep exact source provenance, but normalize punctuation/spaces for duplicate key.
orig_expr="original_publication_date" if "original_publication_date" in pq.ParquetFile(a.input[0]).schema_arrow.names else "publication_date"
c.execute("""CREATE TEMP TABLE raw AS SELECT *,CAST(publication_date AS DATE) pub, """+orig_expr+""" original_pub, trim(regexp_replace(lower(title),'[^a-z0-9]+',' ','g')) normtitle FROM read_parquet(?,union_by_name=true) WHERE substr(publication_date,1,7)=?""",[a.input,a.month])
n=c.execute("SELECT count(*) FROM raw").fetchone()[0]
c.execute("""CREATE TEMP TABLE agg AS SELECT ticker,pub,normtitle, first(title ORDER BY source,source_file,event_key) title,first(publication_raw ORDER BY source,source_file,event_key) publication_raw,first(coalesce(url,'') ORDER BY CASE WHEN url IS NULL OR url='' THEN 1 ELSE 0 END, source,source_file,event_key) url,first(coalesce(publisher,'') ORDER BY CASE WHEN publisher IS NULL OR publisher='' THEN 1 ELSE 0 END,source,source_file,event_key) publisher,count(*) source_association_count, to_json(list(DISTINCT struct_pack(source:=source,revision:=revision,source_file:=source_file,event_key:=event_key,original_title:=title,publication_raw:=publication_raw,original_publication_date:=original_pub,url:=url,publisher:=publisher))) provenance,sha256(ticker||'|'||CAST(pub AS VARCHAR)||'|'||normtitle) event_id FROM raw GROUP BY 1,2,3""")
assert c.execute("SELECT coalesce(sum(source_association_count),0) FROM agg").fetchone()[0]==n
c.execute("""CREATE TEMP TABLE kk AS SELECT ticker,trade_date,coalesce(nullif(sec_cik,0),nullif(recovered_sec_cik,0)) cik,k.company FROM read_parquet(?,union_by_name=true) k LEFT JOIN read_parquet(?) i USING(ticker,trade_date)""",[k,identity])
c.execute("""CREATE TEMP TABLE km AS SELECT a.event_id,min(k.trade_date) trade_date,first(k.cik ORDER BY k.trade_date) historical_cik,first(k.company ORDER BY k.trade_date) historical_company,count(DISTINCT k.cik) ciks FROM agg a JOIN kk k ON a.ticker=k.ticker AND k.trade_date>a.pub AND k.trade_date<=a.pub+INTERVAL '7 days' GROUP BY a.event_id""")
# Old V33 title columns survive unchanged in baseline V34. Undated titles are only matched within observed 90-day window, dated titles require near publication day.
c.execute("""CREATE TEMP TABLE legacy AS SELECT DISTINCT a.event_id FROM agg a JOIN read_parquet(?,union_by_name=true) t ON a.ticker=t.ticker AND a.normtitle=trim(regexp_replace(lower(t.title_normalized),'[^a-z0-9]+',' ','g')) AND ((try_cast(t.actual_publication_date_if_paired AS DATE) IS NOT NULL AND abs(date_diff('day',try_cast(t.actual_publication_date_if_paired AS DATE),a.pub))<=1) OR (try_cast(t.actual_publication_date_if_paired AS DATE) IS NULL AND CAST(t.first_observed_trade_date AS DATE)<=a.pub+INTERVAL '90 days' AND CAST(t.last_observed_trade_date AS DATE)>=a.pub-INTERVAL '90 days'))""",[t])
idx=pathlib.Path('/tmp/multisource_recovery/v34_event_index')
indexfiles=[str(idx/(pathlib.Path(f).stem+'_index.parquet')) for f in ann]
assert all(pathlib.Path(f).is_file() for f in indexfiles)
c.execute("CREATE TEMP TABLE v34events AS SELECT DISTINCT ticker,pub,normtitle,url FROM read_parquet(?) WHERE pub BETWEEN ? AND ?",[indexfiles,first-dt.timedelta(days=7),end+dt.timedelta(days=7)])
# Existing final official 13 events are not in the intermediate annual assignment archive.
official=pathlib.Path(a.official)
if official.exists():
 data=json.load(open(official))
 for z in data:
  if not isinstance(z,dict) or not z.get('event'):continue
  ev=z['event'];url=''
  c.execute("INSERT INTO v34events SELECT ?,try_cast(? AS DATE),trim(regexp_replace(lower(?),'[^a-z0-9]+',' ','g')),?",[z['ticker'],z['publication_date'],ev['title'],url])
c.execute("""CREATE TEMP TABLE v34matches AS SELECT DISTINCT a.event_id FROM agg a JOIN v34events e ON a.ticker=e.ticker AND a.normtitle=e.normtitle AND (abs(date_diff('day',e.pub,a.pub))<=1 OR (a.url<>'' AND a.url=e.url AND abs(date_diff('day',e.pub,a.pub))<=7))""")
c.execute("""CREATE TEMP TABLE titlefan AS SELECT pub,normtitle,count(DISTINCT ticker) fan FROM agg GROUP BY 1,2""")
c.execute("""CREATE TEMP TABLE urlfan AS SELECT pub,url,count(DISTINCT ticker) fan FROM agg WHERE url<>'' GROUP BY 1,2""")
c.execute("""CREATE TEMP TABLE d AS WITH a AS (SELECT a.*, k.trade_date,k.historical_cik,k.historical_company,k.ciks,greatest(f.fan,coalesce(u.fan,0)) fanout, l.event_id IS NOT NULL AS prior_title, v.event_id IS NOT NULL AS prior_recovery, trim(regexp_replace(regexp_replace(lower(coalesce(k.historical_company,'')),'[^a-z0-9]+',' ','g'),'( (incorporated|corporation|limited|inc|corp|ltd|plc|co|holdings|holding|group))+$','','g')) company_phrase FROM agg a LEFT JOIN km k USING(event_id) JOIN titlefan f USING(pub,normtitle) LEFT JOIN urlfan u USING(pub,url) LEFT JOIN legacy l USING(event_id) LEFT JOIN v34matches v USING(event_id)),
b AS (SELECT *, (length(company_phrase)>=5 AND contains(' '||normtitle||' ',' '||company_phrase||' ')) OR (length(ticker)>=3 AND regexp_matches(title,'(^|[^A-Za-z0-9])'||regexp_escape(ticker)||'([^A-Za-z0-9]|$)')) OR regexp_matches(title,'[$(]'||regexp_escape(ticker)||'([^A-Za-z0-9]|$)') AS direct_evidence FROM a)
SELECT * EXCLUDE(company_phrase), CASE WHEN prior_recovery THEN 'existing_v34_recovery_event' WHEN prior_title THEN 'existing_v34_inherited_title' WHEN ticker IN ('NAN','NULL','NONE','TEST') OR normtitle='' THEN 'quarantine_invalid_key' WHEN trade_date IS NULL THEN 'no_eligible_historical_session' WHEN ciks>1 THEN 'quarantine_ambiguous_issuer' WHEN fanout>=10 AND NOT direct_evidence THEN 'quarantine_high_fanout' WHEN direct_evidence THEN 'eligible_direct_issuer_evidence' WHEN historical_cik>0 THEN 'eligible_exact_historical_CIK' WHEN length(trim(coalesce(historical_company,'')))>=3 THEN 'eligible_historical_company_only' ELSE 'quarantine_missing_historical_identity' END disposition FROM b""")
assert c.execute("SELECT count(*) FROM d WHERE trade_date<=pub").fetchone()[0]==0
assert c.execute("SELECT count(*),count(DISTINCT event_id) FROM d").fetchone()[0]==c.execute("SELECT count(DISTINCT event_id) FROM d").fetchone()[0]
r=c.execute("SELECT disposition,count(*),sum(source_association_count) FROM d GROUP BY 1 ORDER BY 1").fetchall()
output=out/(a.month+'_dispositions.parquet');c.execute("COPY (SELECT * FROM d ORDER BY pub,ticker,event_id) TO ? (FORMAT PARQUET,COMPRESSION ZSTD)",[str(output)])
rec=dict(month=a.month,input_associations=n,unique_groups=sum(x[1] for x in r),dispositions=[dict(status=x[0],unique_events=x[1],input_associations=x[2]) for x in r],sha256=hashlib.file_digest(output.open('rb'),'sha256').hexdigest(),note='Candidate staging only; production must include every successful shard and cross-month same URL/title dedup before verified patch. Prior V34 events retained. No lookahead, no materiality asserted.')
assert sum(x[2] for x in r)==n
(out/(a.month+'_receipt.json')).write_text(json.dumps(rec,indent=2));print(json.dumps(rec))
