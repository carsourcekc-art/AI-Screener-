"""Preserve native bulk data and file-level receipts; no strategy filtering or master edits.
Use the existing private Drive gateway if authorized; otherwise private Actions artifacts.
Never assume a download is integrated. A verified source-specific point-in-time merge follows.
"""
import argparse, collections, hashlib, json, os, pathlib, re, shutil, sys, tempfile, zipfile, time
import requests
import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import HfApi,HfFileSystem
ROOT=pathlib.Path(__file__).resolve().parent
OUT=pathlib.Path("bulk_delivery"); OUT.mkdir(exist_ok=True)
CFG=json.loads((ROOT/"queue.json").read_text())
TOKEN=os.environ.get("HF_TOKEN") or None
def write(p,v):
    p.write_text(json.dumps(v,indent=2,sort_keys=True,default=str)+"\n")
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def error(e):
    return {"type":type(e).__name__,"http_status":getattr(getattr(e,"response",None),"status_code",None)}
def sender():
    if not os.environ.get("BACKTEST_GATEWAY_URL"):return None
    try:
        sys.path.insert(0,str(ROOT.parent/"backtest_intake"))
        from intake_runner import gate
        g=gate()
        if g.control("probe").get("verified"):return g
    except Exception as e:print("Existing Drive gateway unavailable",error(e),flush=True)
    return None
def deliver(p,g,kind="data"):
    info={"name":p.name,"sha":sha(p),"size":p.stat().st_size,"kind":kind}
    if g:
        try:
            from preserve_intake import save_file
            r=save_file(g,p);info.update({"drive":r,"status":"DRIVE_VERIFIED"})
            p.unlink();return info
        except Exception as e:info["drive_error"]=error(e)
    info["status"]="ARTIFACT_PENDING";return info
def plan():
    jobs=[];blocked=[]
    api=HfApi(token=TOKEN)
    for s in CFG["sources"]:
        try:
            if s["kind"]=="hf":
                i=api.dataset_info(s["repo"],files_metadata=True)
                card=i.card_data.to_dict() if i.card_data else {}
                license=card.get("license")
                if isinstance(license,list):ok=bool(license) and all(x in s["license"] for x in license)
                else:ok=license in s["license"]
                if i.gated or not ok:
                    blocked.append({"source":s["id"],"reason":"gated or license not verified","license":license});continue
                files=[x for x in i.siblings if x.rfilename.endswith(".parquet")]
                if not files:
                    blocked.append({"source":s["id"],"reason":"native parquet not found; needs source adapter"});continue
                for x in files:jobs.append(dict(s,revision=i.sha,file=x.rfilename,bytes=x.size or 0,license=license))
            elif s["kind"]=="fda":
                r=requests.get("https://api.fda.gov/download.json",timeout=90);r.raise_for_status()
                files=r.json()["results"]["device"][s["endpoint"]]["partitions"]
                for x in files:
                    u=x["file"]
                    if not u.startswith("https://download.open.fda.gov/"):raise ValueError("Unexpected FDA download host")
                    jobs.append(dict(s,revision=str(x.get("size_mb",""))+":"+str(x.get("records","")),file=u,expected=x.get("records"),bytes=int(float(x.get("size_mb",0))*1048576)))
        except Exception as e:blocked.append({"source":s["id"],"reason":error(e)})
    # Use one file per worker when practical; distribute large files across workers first.
    n=min(200,len(jobs)); groups=[[] for _ in range(n)];weights=[0]*n
    for job in sorted(jobs,key=lambda x:-x["bytes"]):
        idx=min(range(n),key=lambda k:(weights[k],len(groups[k])))
        groups[idx].append(job);weights[idx]+=max(1,job["bytes"])
    matrix={"include":[{"id":str(i),"tasks":v} for i,v in enumerate(groups)]}
    p=OUT/"plan.json";write(p,{"planned_files":jobs,"blocked":blocked,"scope":"staging only","window":CFG["window"]})
    g=sender();deliver(p,g,"plan")
    # Keep plan for artifact and future resume even when Drive delivery succeeds.
    write(p,{"planned_files":jobs,"blocked":blocked,"scope":"staging only","window":CFG["window"]})
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("matrix="+json.dumps(matrix,separators=(",",":"))+"\n")
    print("Queued",len(jobs),"files in",n,"groups; blocked",len(blocked),flush=True)
    if not jobs:raise SystemExit(2)
def parquet_stream(t,g,report,tag):
    fs=HfFileSystem(token=TOKEN)
    with fs.open("datasets/"+t["repo"]+"@"+t["revision"]+"/"+t["file"],"rb",block_size=8*1024*1024) as f:
        pf=pq.ParquetFile(f);report["fields"]=[{"name":x.name,"type":str(x.type)} for x in pf.schema_arrow]
        report["expected_rows"]=pf.metadata.num_rows
        # Use native typed records. No date guesses, issuer guesses or field trimming.
        prior={int(x["row_group"]):x for x in t.get("resume_outputs",[])}
        report["prior_outputs"]=[]
        for rg in range(pf.num_row_groups):
            if rg in prior and prior[rg]["rows"]==pf.metadata.row_group(rg).num_rows:
                report["rows"]+=prior[rg]["rows"];report["prior_outputs"].append(prior[rg]);continue
            p=OUT/(tag+"_"+str(rg).zfill(5)+".parquet")
            counts=collections.Counter();rows=0
            with pq.ParquetWriter(p,pf.schema_arrow,compression="zstd") as w:
                for b in pf.iter_batches(row_groups=[rg],batch_size=8192):
                    rows+=b.num_rows;counts.update({k:b.num_rows-b.column(i).null_count for i,k in enumerate(b.schema.names)})
                    w.write_batch(b)
            if rows!=pf.metadata.row_group(rg).num_rows or pq.ParquetFile(p).metadata.num_rows!=rows:
                raise RuntimeError("Row conservation failed")
            report["rows"]+=rows;report["nonnull"].update(counts)
            report["outputs"].append(dict(deliver(p,g),row_group=rg,rows=rows))
            print(t["id"],t["file"],"row group",rg,"rows",rows,report["outputs"][-1]["status"],flush=True)
        if report["rows"]!=report["expected_rows"]:raise RuntimeError("File row count mismatch")
def fda(t,g,report,tag):
    # Official FDA archive contains JSON. Preserve full records and validate counts.
    p=OUT/(tag+".zip")
    with requests.get(t["file"],timeout=(30,180),stream=True) as r:
        r.raise_for_status()
        with p.open("wb") as f:
            for c in r.iter_content(1024*1024):f.write(c)
    import ijson
    with zipfile.ZipFile(p) as z:
        if z.testzip() is not None:raise RuntimeError("Bad ZIP checksum")
        files=[x for x in z.namelist() if x.endswith(".json")]
        if not files:raise RuntimeError("Missing FDA JSON")
        for x in files:
            with z.open(x) as f:
                for row in ijson.items(f,"results.item"):
                    report["rows"]+=1;report["nonnull"].update(k for k,v in row.items() if v is not None)
    if t.get("expected") is not None and report["rows"]!=int(t["expected"]):raise RuntimeError("FDA row count mismatch")
    report["fields"]=sorted(report["nonnull"]);report["outputs"].append(deliver(p,g))
def worker(tasks):
    g=sender();fail=0
    for t in tasks:
        tag="bulk_"+t["id"]+"_"+hashlib.sha256((t["revision"]+"|"+t["file"]).encode()).hexdigest()[:20]
        r={"source":t,"run_id":os.environ.get("GITHUB_RUN_ID"),"attempt":os.environ.get("GITHUB_RUN_ATTEMPT"),"commit":os.environ.get("GITHUB_SHA"),"rows":0,"nonnull":collections.Counter(),"outputs":[],"status":"FAILED"}
        try:
            for attempt in range(3):
                try:
                    if t["kind"]=="hf":parquet_stream(t,g,r,tag)
                    else:fda(t,g,r,tag)
                    break
                except Exception as e:
                    status=getattr(getattr(e,"response",None),"status_code",None)
                    if status not in (429,502,503,504) or attempt==2 or r["outputs"]:raise
                    after=getattr(e.response,"headers",{}).get("Retry-After","")
                    try:delay=max(60,int(after))
                    except (ValueError,TypeError):delay=60*(attempt+1)
                    if delay>600:raise
                    print("Transient source limit; retry after",delay,"seconds",flush=True);time.sleep(delay)
                    r["rows"]=0;r["nonnull"]=collections.Counter()
            r["status"]="STAGED_DRIVE" if r["outputs"] and not r.get("prior_outputs") and all(x["status"]=="DRIVE_VERIFIED" for x in r["outputs"]) else "STAGED_ARTIFACT"
        except Exception as e:
            r["error"]=error(e);print("Failure details",t["id"],t["file"],r["error"],flush=True);fail+=1
        p=OUT/(tag+"_receipt.json");write(p,r)
        # Receipt stays locally for artifact even if uploaded successfully.
        if g:
            try:
                from intake_runner import send
                send(g,p)
            except Exception as e:print("Receipt Drive failure",error(e),flush=True)
        print(t["id"],r["status"],r["rows"],flush=True)
    if fail:raise SystemExit(2)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("mode",choices=["plan","worker"]);a.add_argument("--tasks");x=a.parse_args()
    if x.mode=="plan":plan()
    else:worker(json.loads(x.tasks))
