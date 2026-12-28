"""Stream existing V34 event assignments into compact duplicate-evidence title/date/URL index."""
import pathlib,json,re,pyarrow as pa,pyarrow.parquet as pq,collections,hashlib
p=pathlib.Path('/tmp/bt-master-merge/news_final_events/annual');d=pathlib.Path('/tmp/multisource_recovery/v34_event_index');d.mkdir(exist_ok=True,parents=True)
schema=pa.schema([('ticker',pa.string()),('pub',pa.date32()),('normtitle',pa.string()),('url',pa.string())])
import datetime as dt
def norm(s):return re.sub(r'[^a-z0-9]+',' ',(s or '').lower()).strip()
def date(s):
 try:return dt.date.fromisoformat(str(s)[:10])
 except:return None
counts=[]
for f in sorted(p.glob('*.parquet')):
 q=d/(f.stem+'_index.parquet');w=pq.ParquetWriter(q,schema,compression='zstd');buf=[];n=0
 for batch in pq.ParquetFile(f).iter_batches(columns=['ticker','events_json'],batch_size=1024):
  for row in batch.to_pylist():
   for ev in json.loads(row['events_json'] or '[]'):
    if not ev.get('title') or not ev.get('publication_date'):continue
    keys={(date(ev['publication_date']),norm(ev['title']),'')}
    for s in ev.get('source_records') or []:
     keys.add((date(s.get('publication_date') or ev['publication_date']),norm(s.get('original_title') or ev['title']),s.get('url') or ''))
     if s.get('url'):keys.add((date(ev['publication_date']),norm(ev['title']),s['url']))
    for pub,title,url in keys:
     if pub and title:buf.append(dict(ticker=row['ticker'],pub=pub,normtitle=title,url=url));n+=1
    if len(buf)>=16384:w.write_table(pa.Table.from_pylist(buf,schema=schema));buf=[]
 if buf:w.write_table(pa.Table.from_pylist(buf,schema=schema))
 w.close();assert pq.ParquetFile(q).metadata.num_rows==n
 counts.append((f.name,n,q.stat().st_size,hashlib.file_digest(q.open('rb'),'sha256').hexdigest()));print(counts[-1][:3],flush=True)
(d/'index_manifest.json').write_text(json.dumps(counts,indent=2))
