"""Manual, private, resumable source intake; never edits existing backtests."""
import argparse, collections, datetime as dt, hashlib, json, os, re, sqlite3, sys, tempfile, time
from pathlib import Path
from dateutil.parser import parse
from huggingface_hub import HfApi, HfFileSystem, hf_hub_download
import pyarrow as pa
import pyarrow.parquet as pq
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "weekly_tradingview/daily"))
import drive_oidc
drive_oidc.AUD = "backtest-drive:1388342834"
ROOT=Path(__file__).resolve().parent
CFG=json.loads((ROOT/"sources.json").read_text())
START, END=CFG["window"]
DATE=("publish_date","published_at","published","date_publish","date","publication_date","published_date","datetime","timestamp")
TITLE=("title","headline","news_title","article_title")
TICK=("symbol","ticker","stock","stock_symbol","stock_symbols","tickers","stocks","mentioned_companies","symbols","primarysymbol")
URL=("url","canonical_url","article_url","link")
PUB=("publisher","publication","news_outlet","source","source_id")
EXTRA=("extra_fields","text","text_type","license_class","redistribution_status","time_precision")
FIELDS=["ticker","publication_date","publication_raw","title","url","publisher","source","revision","source_file","event_key"]
SCHEMA=pa.schema([(k,pa.string()) for k in FIELDS])
def text(x):
    return x.strip() if isinstance(x,str) else ""
def lowered(row):
    return {str(k).lower():v for k,v in row.items()}
def first(row, keys):
    for k in keys:
        v=row.get(k)
        if v is not None and v!="" and v!=[]: return v
    return None
def dictval(v):
    if isinstance(v,dict): return lowered(v)
    if isinstance(v,str):
        try:
            p=json.loads(v)
            if isinstance(p,dict): return lowered(p)
        except (ValueError,TypeError): pass
    return {}
def symbols(v):
    if isinstance(v,dict):
        v=first(lowered(v),TICK)
    if isinstance(v,str):
        s=v.strip()
        if s.startswith("[") or s.startswith("{"):
            try: return symbols(json.loads(s))
            except ValueError: return []
        v=re.split(r"[|,;]",s)
    if not isinstance(v,(list,tuple)): return []
    out=set()
    for x in v:
        if isinstance(x,dict): out.update(symbols(first(lowered(x),TICK))); continue
        if not isinstance(x,str): continue
        x=x.strip().lstrip("$")
        # Do not turn arbitrary mixed-case company names into tickers.
        if x!=x.upper(): continue
        if re.fullmatch(r"[A-Z][A-Z0-9]{0,6}(?:[.-][A-Z0-9]{1,3})?",x): out.add(x)
    return sorted(out)
def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()
def normalized(row,source,revision,file,counters):
    row=lowered(row)
    extra=dictval(row.get("extra_fields"))
    # Reject known derived dates rather than pretending first-seen is publication.
    if extra.get("date_source") in {"behaviors_first_seen","fallback_global_min_midnight"}:
        counters["derived_date"]+=1; return
    raw=first(row,DATE) or first(extra,DATE)
    if not raw: counters["missing_date"]+=1; return
    try:
        if not re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4}|[A-Za-z]{3,}\s+\d{1,2},?\s+\d{4}|\d{8}",str(raw)):
            raise ValueError("Incomplete date")
        date=parse(str(raw),fuzzy=False).date().isoformat()
    except (ValueError,OverflowError,TypeError):
        counters["invalid_date"]+=1; return
    if not START<=date<=END: counters["outside_window"]+=1; return
    title=text(first(row,TITLE) or first(extra,TITLE))
    if not title and source=="multisource":
        kind=text(first(extra,("text_type",)) or row.get("text_type")).lower()
        body=text(row.get("text"))
        if kind in {"headline","title","headline_only","title_only"}: title=body
        elif kind.startswith(("title+","headline+","title_","headline_")) and "\n\n" in body:
            title=body.split("\n\n",1)[0].strip()
    if not title or len(title)>1000:
        counters["missing_explicit_title"]+=1; return
    tick=set()
    for k in TICK:
        tick.update(symbols(row.get(k)))
        tick.update(symbols(extra.get(k)))
    if not tick: counters["no_explicit_ticker"]+=1; return
    url=text(first(row,URL) or first(extra,URL))
    pub=text(first(row,PUB) or first(extra,PUB))
    counters["eligible_source_rows"]+=1
    for t in sorted(tick):
        key=digest(t+"\0"+date+"\0"+" ".join(title.casefold().split()))
        yield dict(zip(FIELDS,[t,date,str(raw),title,url,pub,source,revision,file,key]))
def gate():
    return drive_oidc.Gateway(os.environ["BACKTEST_GATEWAY_URL"])
def send(g,path):
    spec=dict(name=path.name,sha=drive_oidc.sha(path),size=path.stat().st_size)
    for attempt in range(3):
        try:
            r=g.control("begin",**spec)
            if not r.get("verified"): g.upload(r["session"],path)
            r=g.control("verify",**spec)
            if not r.get("verified") or r.get("sha")!=spec["sha"] or r.get("size")!=spec["size"]:
                raise RuntimeError("Unverified Drive receipt")
            return dict(id=r["id"],**spec)
        except (RuntimeError,KeyError):
            if attempt==2: raise RuntimeError("Drive upload not verified: "+path.name) from None
            time.sleep(2**attempt)
def write_json(p,v):
    p.write_text(json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False)+"\n")
def eligible_file(s,name):
    if s["kind"]=="luckycat":
        # Existing adapter expects yearly *_processed.json.xz files.
        return bool(re.search(r"20(?:20|21|22|23)_processed\.json\.xz$",name))
    if not name.endswith(".parquet"): return False
    if s.get("include") and not re.search(s["include"],name): return False
    match=re.search(r"(?:published_year|year)=(\d{4})(?:/|$)",name)
    if match and not 2020<=int(match.group(1))<=2026: return False
    return True
def hub_info(api, repo, revision):
    # Hugging Face enforces fixed rate-limit windows. Respect the server's
    # reset time; do not switch IPs, accounts, or bypass its limits.
    from email.utils import parsedate_to_datetime
    for attempt in range(2):
        try:
            return api.dataset_info(repo, revision=revision, files_metadata=True)
        except Exception as e:
            response=getattr(e,"response",None)
            if response is None or response.status_code!=429:
                raise
            if attempt:
                raise
            headers=response.headers
            delay=300
            reset=re.search(r"(?:^|;)\s*t=(\d+)",headers.get("RateLimit",""))
            if reset: delay=int(reset.group(1))
            retry=headers.get("Retry-After","")
            if retry:
                try: delay=max(delay,int(retry))
                except ValueError:
                    try: delay=max(delay,(parsedate_to_datetime(retry)-dt.datetime.now(dt.timezone.utc)).total_seconds())
                    except (TypeError,ValueError,OverflowError): pass
            if delay>600: raise
            print(f"Hub rate limit for {repo}; waiting {max(1,delay)+2:.0f}s before one retry",flush=True)
            time.sleep(max(1,delay)+2)
def inventory(s,revision=None):
    api=HfApi(token=os.environ.get("HF_TOKEN") or None)
    info=hub_info(api,s["repo"],revision)
    files=[(f.rfilename,f.size or 0) for f in info.siblings if eligible_file(s,f.rfilename)]
    if not files and revision is None and s["kind"]=="parquet" and not s.get("include"):
        info=hub_info(api,s["repo"],"refs/convert/parquet")
        files=[(f.rfilename,f.size or 0) for f in info.siblings if eligible_file(s,f.rfilename)]
    return info.sha,sorted(files)
def diagnose():
    from drive_access import BacktestDrive
    d=BacktestDrive()
    for m in d.list("1yQLhpwpIN8YlldkorHHcBbbb3aVlHDCX"):
        if m["name"].startswith("multisource_") and m["name"].endswith(".json"):
            b=d.read(m,0,int(m["size"]))
            r=json.loads(b)
            print(json.dumps({"file":r.get("original_file"),"status":r.get("status"),"error":r.get("error"),"counts":r.get("counts")}),flush=True)
def plan():
    marker=ROOT/"START.json"
    if marker.exists() and json.loads(marker.read_text()).get("mode")=="audit3parallel":
        with open(os.environ["GITHUB_OUTPUT"],"a") as f: f.write('diagnose=true\nmatrix={"include":[]}\n')
        return
    if marker.exists() and json.loads(marker.read_text()).get("mode")=="audit3":
        import subprocess
        subprocess.run([sys.executable,str(ROOT/"audit_three_months.py")],check=True)
        with open(os.environ["GITHUB_OUTPUT"],"a") as f: f.write('diagnose=true\nmatrix={"include":[]}\n')
        return
    if marker.exists() and json.loads(marker.read_text()).get("mode")=="diagnose":
        diagnose()
        with open(os.environ["GITHUB_OUTPUT"],"a") as f: f.write('diagnose=true\nmatrix={"include":[]}\n')
        return
    g=gate(); assert g.control("probe")["verified"]
    tasks=[]; report={"baseline":"NOT_CONNECTED: staged candidates only","sources":[],"deferred":CFG["deferred"]}
    print("Hub authentication:", "configured" if os.environ.get("HF_TOKEN") else "anonymous", flush=True)
    rate_limited=False
    requested=(json.loads(marker.read_text()).get("source_ids") if marker.exists() else None)
    if requested is not None:
        if not isinstance(requested,list) or not requested or any(not isinstance(x,str) for x in requested):
            raise ValueError("source_ids must be a nonempty list of configured source identifiers")
        if len(set(requested))!=len(requested) or set(requested)-{s["id"] for s in CFG["sources"]}:
            raise ValueError("Unknown or duplicate requested source identifiers")
    selected=[s for s in CFG["sources"] if requested is None or s["id"] in requested]
    report["requested_source_ids"]=[s["id"] for s in selected]
    for s in selected:
        if rate_limited:
            report["sources"].append(dict(id=s["id"],error="Deferred: Hub rate limit remained exhausted after retry"))
            continue
        try:
            rev,files=inventory(s)
            if not files: raise ValueError("No supported files in selected scope")
            n=min(s["batches"],len(files))
            # For a few massive Parquet files, split row groups across jobs.
            parts=min(4,max(1,s["batches"]//n)) if s["kind"]=="parquet" and len(files)<=s["batches"] and any(z>300_000_000 for _,z in files) else 1
            report["sources"].append(dict(id=s["id"],revision=rev,files=files,batches=n*parts))
            for i in range(n):
                for part in range(parts):
                    tasks.append(dict(source=s["id"],rev=rev,index=i,groups=n,part=part,parts=parts))
        except Exception as e:
            report["sources"].append(dict(id=s["id"],error=type(e).__name__+": "+str(e)[:400]))
            response=getattr(e,"response",None)
            if response is not None and response.status_code==429:
                rate_limited=True
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/("source_inventory_attempt_"+os.environ.get("GITHUB_RUN_ATTEMPT","1")+".json"); write_json(p,report); send(g,p)
    if not tasks:
        if rate_limited:
            raise RuntimeError("Hugging Face HTTP 429: source quota exhausted after waiting; configure free HF_TOKEN secret or retry after quota resets")
        raise RuntimeError("No accessible sources; see per-source errors in private Drive receipt")
    # Matrix is deliberately bounded; all independent jobs continue even when a source fails.
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        f.write("matrix="+json.dumps({"include":tasks},separators=(",",":"))+"\n")
    print("Prepared",len(tasks),"independent batches; see private Drive source_inventory_attempt receipt")
def read_batches(s,rev,name,part,parts,counters):
    if s["kind"]=="luckycat":
        # Reuse the exact previously saved public bulk adapter; no price data.
        sys.path.insert(0,str(ROOT.parent/"_existing_backtest_bulk"))
        import bulk
        p=hf_hub_download(s["repo"],name,repo_type="dataset",revision=rev)
        for _,_,row in bulk.news_rows(Path(p)):
            counters["scanned"]+=1; counters["decoded_after_existing_adapter"]+=1; yield row
        return
    fs=HfFileSystem()
    uri=f"datasets/{s['repo']}@{rev}/{name}"
    with fs.open(uri,"rb",block_size=8*1024*1024) as p:
        pf=pq.ParquetFile(p)
        columns=[k for k in pf.schema_arrow.names if k.lower() in set(DATE+TITLE+TICK+URL+PUB+EXTRA)]
        if not any(k.lower() in TITLE for k in columns) and not ("text" in columns and "extra_fields" in columns):
            counters["schema_missing_title"]+=1
            raise ValueError("Missing explicit headline/title schema")
        if not any(k.lower() in DATE for k in columns):
            raise ValueError("Missing publication date schema")
        groups=list(range(part,pf.num_row_groups,parts))
        counters["expected_rows"]=sum(pf.metadata.row_group(i).num_rows for i in groups)
        for batch in pf.iter_batches(batch_size=8192,row_groups=groups,columns=columns):
            for row in batch.to_pylist():
                counters["scanned"]+=1; yield row
        if counters["scanned"]!=counters["expected_rows"]: raise RuntimeError("Row count mismatch")
def process(task):
    s=next(s for s in CFG["sources"] if s["id"]==task["source"])
    rev,files=inventory(s,task["rev"])
    if rev!=task["rev"]: raise RuntimeError("Revision mismatch")
    g=gate(); assert g.control("probe")["verified"]
    errors=0
    for name,_ in files[task["index"]::task["groups"]]:
        label=s["id"]+"_"+digest(rev+"/"+name)[:20]+f"_p{task['part']:02d}"
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); receipt=root/(label+"_attempt_"+os.environ.get("GITHUB_RUN_ATTEMPT","1")+".json"); out=root/(label+".parquet")
            report={"source":s["id"],"repo":s["repo"],"revision":rev,"original_file":name,"part":task["part"],"parts":task["parts"],"baseline":"not_reconciled"}
            counters=collections.Counter()
            try:
                db=sqlite3.connect(root/"dedupe.sqlite")
                db.execute("create table seen (k text primary key) without rowid")
                writer=pq.ParquetWriter(out,SCHEMA,compression="zstd")
                buffer=[]
                try:
                    for row in read_batches(s,rev,name,task["part"],task["parts"],counters):
                        for candidate in normalized(row,s["id"],rev,name,counters):
                            cur=db.execute("insert or ignore into seen values (?)",(candidate["event_key"],))
                            if cur.rowcount==0: counters["duplicate_in_batch"]+=1; continue
                            buffer.append(candidate); counters["candidate_events"]+=1
                            counters["month:"+candidate["publication_date"][:7]]+=1
                            if len(buffer)>=8192:
                                writer.write_table(pa.Table.from_pylist(buffer,schema=SCHEMA)); buffer.clear(); db.commit()
                    if buffer: writer.write_table(pa.Table.from_pylist(buffer,schema=SCHEMA))
                finally:
                    writer.close(); db.close()
                if pq.ParquetFile(out).metadata.num_rows!=counters["candidate_events"]: raise RuntimeError("Output row count mismatch")
                if counters["candidate_events"]:
                    report["output"]=send(g,out)
                    report["status"]="STAGED_CANDIDATES_NOT_MASTER_ADDITIONS"
                else:
                    report["status"]="NO_ELIGIBLE_CANDIDATES"
            except Exception as e:
                errors+=1; report["status"]="FAILED_OR_SCHEMA_GAP"; report["error"]=type(e).__name__+": "+str(e)[:400]
            report["counts"]=dict(counters)
            write_json(receipt,report)
            send(g,receipt)
            print(label,report["status"],counters["scanned"],counters["candidate_events"],report.get("error",""),flush=True)
    if errors: raise SystemExit(2)
def finish():
    # Only status and identifiers; no tokens, no data or credentials in logs.
    import subprocess
    data=json.loads(subprocess.check_output(["gh","api","--paginate","--slurp",f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}/jobs?per_page=100"],text=True))
    rows=[{"name":j["name"],"id":j["id"],"status":j["status"],"conclusion":j["conclusion"]} for page in data for j in page["jobs"] if j["name"]!="completion"]
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/("run_summary_attempt_"+os.environ.get("GITHUB_RUN_ATTEMPT","1")+".json");write_json(p,{"run":os.environ["GITHUB_RUN_ID"],"jobs":rows,"status":"staging_only; master not reconciled","source_inventory":"source_inventory_attempt_*.json"})
        send(gate(),p)
def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan","worker","finish"]);p.add_argument("--task");a=p.parse_args()
    if a.mode=="plan":plan()
    elif a.mode=="worker":process(json.loads(a.task))
    else:finish()
if __name__=="__main__":main()
