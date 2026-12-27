"""Read-only source-to-master reconciliation. Versioned audit outputs only.
Conservative first session strictly after source date; no future prices.
Source originals and both masters never modified.
"""
import bisect, collections, datetime as dt, hashlib, json, os, re, sqlite3, sys, tempfile
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq
from drive_access import BacktestDrive, STAGING
from intake_runner import gate,send
from audit_three_months import titles,norm
ROOT=Path(__file__).parent
CFG=json.loads((ROOT/"RECONCILE_INPUT.json").read_text())
FIELDS=["ticker","publication_date","publication_raw","title","url","publisher","source","revision","source_file","event_key"]
def dump(path,obj):
    path.write_text(json.dumps(obj,sort_keys=True,indent=2)+"\n")
def verified_send(path):
    return send(gate(),path)
def current_folder(d):
    name="run_"+os.environ["GITHUB_RUN_ID"]
    rows=[x for x in d.list(STAGING) if x.get("name")==name]
    if len(rows)!=1:raise RuntimeError("Expected exactly one private reconciliation run folder")
    return rows[0]["id"]
def file_by_name(d,folder,name):
    rows=[x for x in d.list(folder) if x.get("name")==name]
    if len(rows)!=1:raise RuntimeError("Expected exactly one staged file "+name)
    return rows[0]
def prepare():
    if CFG.get('prepared_inputs'):
        months=sorted(CFG['prepared_inputs'])
        groups=[[m for m in months[i::8] if m not in CFG['pilot']] for i in range(8)]
        with open(os.environ['GITHUB_OUTPUT'],'a') as f:f.write('matrix='+json.dumps({'include':[{'group':i,'months':g} for i,g in enumerate(groups) if g]},separators=(',',':'))+'\n')
        print(json.dumps({'resumed_preparation':CFG['prepared_run'],'candidate_rows':sum(x['rows'] for x in CFG['prepared_inputs'].values()),'months':len(months)}),flush=True)
        return
    d=BacktestDrive()
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);db=sqlite3.connect(p/"candidate.sqlite")
        db.execute("CREATE TABLE items(event_key TEXT PRIMARY KEY, ticker TEXT NOT NULL, publication_date TEXT NOT NULL, publication_raw TEXT, title TEXT, url TEXT,publisher TEXT, source TEXT,revision TEXT,source_file TEXT)")
        db.execute("CREATE TABLE provenance(event_key TEXT, source TEXT,source_file TEXT,revision TEXT,publication_raw TEXT,url TEXT,publisher TEXT, UNIQUE(event_key,source,source_file,revision,publication_raw,url,publisher))")
        summary=[];total=0
        for spec in CFG["inputs"]:
            target=p/spec["name"]; meta=d.download(spec["id"],target)
            if meta.get("sha256Checksum")!=spec["sha"] or target.stat().st_size!=spec["size"]:raise RuntimeError("Receipt mismatch")
            pf=pq.ParquetFile(target)
            if pf.metadata.num_rows!=spec["rows"]:raise RuntimeError("Candidate row count differs from intake receipt")
            count=0
            for batch in pf.iter_batches(columns=FIELDS,batch_size=10000):
                rows=batch.to_pylist()
                for row in rows:
                    if row["source"]!=spec["source"]:raise RuntimeError("Unexpected source value")
                    t=row["ticker"];day=row["publication_date"];title=row["title"]
                    if not isinstance(t,str) or not isinstance(title,str) or not isinstance(day,str):raise RuntimeError("Invalid candidate type")
                    dt.date.fromisoformat(day)
                    key=hashlib.sha256((t+"\0"+day+"\0"+" ".join(title.casefold().split())).encode()).hexdigest()
                    if key!=row["event_key"]:raise RuntimeError("Invalid hash")
                    db.execute("INSERT OR IGNORE INTO items VALUES(?,?,?,?,?,?,?,?,?,?)",(key,t,day,row["publication_raw"],title,row["url"],row["publisher"],row["source"],row["revision"],row["source_file"]))
                    db.execute("INSERT OR IGNORE INTO provenance VALUES(?,?,?,?,?,?,?)",tuple(row[k] for k in ["event_key","source","source_file","revision","publication_raw","url","publisher"]))
                    count+=1
                db.commit()
            if count!=spec["rows"]:raise RuntimeError("Read count mismatch")
            summary.append({"source":spec["source"],"name":spec["name"],"rows":count,"sha":meta["sha256Checksum"]});total+=count;target.unlink()
        db.execute("CREATE INDEX items_month ON items(publication_date)");db.execute("CREATE INDEX prov_key ON provenance(event_key)")
        db.row_factory=sqlite3.Row
        months=[r[0] for r in db.execute("SELECT DISTINCT substr(publication_date,1,7) FROM items ORDER BY 1")]
        unique=db.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        out=[]; schema=pa.schema([(k,pa.string()) for k in ['event_key','ticker','publication_date','publication_raw','title','url','publisher','source','revision','source_file','provenance_json']])
        for m in months:
            name="candidate_"+m+".parquet";path=p/name
            cur=db.execute("SELECT i.*, (SELECT json_group_array(json_object('source',p.source,'source_file',p.source_file,'revision',p.revision,'publication_raw',p.publication_raw,'url',p.url,'publisher',p.publisher)) FROM provenance p WHERE p.event_key=i.event_key) AS provenance_json FROM items i WHERE publication_date>=? AND publication_date<? ORDER BY publication_date,ticker,event_key",(m+"-01",next_month(m)+"-01"))
            writer=None;n=0
            for batch in iter(lambda:cur.fetchmany(10000),[]):
                table=pa.Table.from_pylist([dict(row) for row in batch],schema=schema)
                if writer is None:
                    writer=pq.ParquetWriter(path,schema,compression="zstd")
                writer.write_table(table);n+=len(batch)
            if writer:writer.close()
            if n==0 or pq.ParquetFile(path).metadata.num_rows!=n:raise RuntimeError("Monthly stage count mismatch")
            out.append({"month":m,"rows":n,"output":verified_send(path)});path.unlink()
        if sum(x["rows"] for x in out)!=unique:raise RuntimeError("Unique row conservation mismatch")
        report={"kind":"prepared_cross_source_dedup_not_master_changes","inputs":summary,"candidate_input":total,"unique_candidate_keys":unique,"duplicates_removed":total-unique,"months":out}
        pth=p/"reconcile_prepare_receipt.json";dump(pth,report);verified_send(pth)
        groups=[months[i::8] for i in range(8)]
        # Pilot runs first; remove its months from production matrix.
        groups=[[x for x in grp if x not in CFG["pilot"]] for grp in groups]
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("matrix="+json.dumps({"include":[{"group":i,"months":g} for i,g in enumerate(groups) if g]},separators=(",",":"))+"\n")
        print(json.dumps({"input":total,"unique":unique,"months":len(months)}),flush=True)
def next_month(m):
    y,n=map(int,m.split("-"));return f"{y+(n==12):04d}-{n%12+1:02d}"
def previous_month(m):
    y,n=map(int,m.split("-"));return f"{y-(n==1):04d}-{(n-2)%12+1:02d}"
def keys_and_titles(d,listed,tickers,target_titles,collect_days):
    found=set();days=collections.defaultdict(set);schemas=[];n=0
    for spec in listed:
        with d.open(spec["id"]) as f:
            pf=pq.ParquetFile(f);names=pf.schema_arrow.names
            tick=next((x for x in names if x.lower() in ("ticker","symbol","stock_symbol")),None)
            date=next((x for x in names if x.lower() in ("date","trading_date","trade_date","snapshot_date","as_of_date")),None)
            tc=[x for x in names if re.search(r"(news.*(title|headline)|(title|headline).*news|^latest_title|^latest_headline|^news_events$|^news$|^events$|^event_headlines$)",x,re.I) and not re.search(r"count|url|source|publisher|days|score",x,re.I)]
            if not tick or not date or not tc:raise RuntimeError("Required ticker/date/title columns unavailable "+spec["name"])
            schemas.append({"file":spec["name"],"ticker_field":tick,"date_field":date,"title_fields":tc,"row_count":pf.metadata.num_rows})
            for batch in pf.iter_batches(columns=[tick,date]+tc,batch_size=4096):
                for row in batch.to_pylist():
                    t=str(row[tick] or "").upper().strip()
                    if t not in tickers:continue
                    day=str(row[date] or "")[:10]
                    if not re.fullmatch(r"\d{4}-\d\d-\d\d",day):continue
                    if collect_days and day in days[t]:raise RuntimeError("Duplicate historical key across source partitions")
                    if collect_days:days[t].add(day)
                    n+=1
                    want=target_titles[t]
                    for c in tc:
                        for val in titles(row.get(c)):
                            x=norm(val)
                            if x in want:found.add((t,x))
    return found,days,schemas,n
def audit_one(d,folder,m):
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)
        source=CFG.get("prepared_inputs",{}).get(m) or file_by_name(d,folder,"candidate_"+m+".parquet")
        try:
            meta=d.download(source["id"],p/"c.parquet")
        except Exception as e:
            raise RuntimeError("Candidate read: "+type(e).__name__+": "+str(e)) from e
        if "sha" in source and (meta["sha256Checksum"]!=source["sha"] or int(meta["size"])!=source["size"]):raise RuntimeError("Pinned stage checksum/size mismatch")
        pf=pq.ParquetFile(p/"c.parquet")
        rows=pq.read_table(p/"c.parquet").to_pylist()
        if "rows" in source and len(rows)!=source["rows"]:raise RuntimeError("Pinned stage row count mismatch")
        tickers=set();wanted=collections.defaultdict(set)
        for r in rows:tickers.add(r["ticker"]);wanted[r["ticker"]].add(norm(r["title"]))
        check=[previous_month(m),m,next_month(m)]
        # Adjacent months capture carried headlines and next sessions at month end; original partitions stay unchanged.
        def listed(k):return [x for mo in check for x in CFG[k].get(mo,[])]
        try:
            old,od,old_schema,on=keys_and_titles(d,listed("v32"),tickers,wanted,False)
        except Exception as e:raise RuntimeError("V32 master read: "+type(e).__name__+": "+str(e)) from e
        try:
            cur,days,cur_schema,cn=keys_and_titles(d,listed("v33"),tickers,wanted,True)
        except Exception as e:raise RuntimeError("V33 master read: "+type(e).__name__+": "+str(e)) from e
        sorted_days={t:sorted(v) for t,v in days.items()}
        counts=collections.Counter();by_source=collections.Counter();out=[]
        for r in rows:
            t=r["ticker"];title=norm(r["title"]);day=r["publication_date"]; chronology=sorted_days.get(t,[])
            j=bisect.bisect_right(chronology,day); session=chronology[j] if j<len(chronology) else ""
            if session and (dt.date.fromisoformat(session)-dt.date.fromisoformat(day)).days>7:session=""
            if (t,title) in cur:status="existing_exact_title_in_V33_adjacent_window"
            elif not session:status="no_eligible_V33_session_within_7_days"
            elif (t,title) in old:status="V32_only_exact_title_recovery_candidate"
            else:status="not_seen_in_examined_title_fields_candidate"
            r.update(first_conservative_session=session,disposition=status)
            counts[status]+=1;by_source[(r["source"],status)]+=1;out.append(r)
        if len(out)!=pf.metadata.num_rows or len(set(x["event_key"] for x in out))!=len(out):raise RuntimeError("Disposition lost rows or duplicates")
        ap=p/("reconcile_"+m+".parquet");pq.write_table(pa.Table.from_pylist(out),ap,compression="zstd")
        try:upload=verified_send(ap)
        except Exception as e:raise RuntimeError("Output upload: "+type(e).__name__+": "+str(e)) from e
        report={"month":m,"kind":"staged_candidate_disposition_not_master_changes","counts":dict(counts),"candidate_rows":len(out),"source_attribution_primary_only":[{"source":x,"status":s,"rows":n} for (x,s),n in sorted(by_source.items())],"v32_schema":old_schema,"v33_schema":cur_schema,"v32_candidate_ticker_rows":on,"v33_candidate_ticker_rows":cn,"coverage_scope":"same normalized ticker and exact normalized title across preceding/current/following month snapshot fields, not absolute novelty proof; first strictly later eligible V33 session within seven days; no forward returns; identity and source licensing still must be validated before promotion","output":upload}
        rp=p/("reconcile_"+m+"_receipt.json");dump(rp,report);verified_send(rp)
        print(json.dumps({"month":m,"counts":dict(counts)}),flush=True)
def audit():
    d=BacktestDrive();folder=None if CFG.get("prepared_inputs") else current_folder(d)
    months=json.loads(os.environ["RECONCILE_MONTHS"])
    failures=[]
    for m in months:
        try:audit_one(d,folder,m)
        except Exception as e:failures.append({"month":m,"error":type(e).__name__+": "+str(e)[:500]});print("Month failed",m,type(e).__name__,flush=True)
    if failures:
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/("reconcile_"+os.environ.get("RECONCILE_GROUP","pilot")+"_failures.json");dump(p,failures);verified_send(p)
        raise SystemExit(2)
if __name__=="__main__":
    {"prepare":prepare,"audit":audit}[sys.argv[1]]()
