"""CarSource production integration of the preserved Alfonso source. Never download the
source again. Workers validate whole master partitions and save recoverable output receipts.
Only the designated master publication operation may replace the live file IDs.
"""
import argparse,collections,datetime as dt,hashlib,json,os,re,subprocess,sys,tempfile,zipfile
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq
import pyarrow.compute as pc
import rolling_queue as rq
from alfonso_candidates import candidate,ALIAS
import preserve_intake as pi
ROOT=Path(__file__).resolve().parent
def sha(p):return hashlib.file_digest(p.open("rb"),"sha256").hexdigest()
def only(items,name):
    rows=[m for m in items if m["name"]==name]
    if len(rows)!=1:raise RuntimeError("Expected exactly one private checkpoint: "+name)
    return rows[0]
def folder(d,run):
    return only(d.list(rq.STAGING),"run_"+str(run))["id"]
def json_file(d,m,p):
    d.download(m["id"],p)
    return json.loads(p.read_text())
def metadata(d,runroot,root):
    source_folder=folder(d,53296450484)
    rows=list(d.list(source_folder))
    cfg=json_file(d,only(rows,"master_alfonso_2020_05_prepared_transaction_20270102.json"),root/"private_transaction.json")
    receipt=json_file(d,d.stat(cfg["source_receipt"]),root/"preserve_receipt.json")
    index=json_file(d,d.stat(cfg["index_id"]),root/"current_index.json")
    if len(index["partitions"])!=78 or sum(p["rows"] for p in index["partitions"])!=8962397:
        raise RuntimeError("Live master structure changed; reconcile before processing")
    if receipt["task"]["source"]!="h046_04_alfonso_news":raise RuntimeError("Unexpected source scope")
    return cfg,receipt,index
def ordered(parts):
    return sorted(parts,key=lambda p:(p["partition"].split("_",1)[1],-int(re.match(r"Year(\d+)",p["partition"])[1])))
def last_dates(f):
    t=pq.read_table(f,columns=["ticker","trade_date"])
    out={}
    for k,date in zip(t["ticker"].to_pylist(),t["trade_date"].to_pylist()):
        if k in ALIAS and (k not in out or date>out[k]):out[k]=date
    return out
def save(d,g,root,name,obj):
    p=root/name
    p.write_text(json.dumps(obj,default=str,indent=2)+"\n")
    return rq.send(g,p)
def restore(d,s,root,name):
    p=root/name
    if len(s["parts"])==1 and "member" not in s["parts"][0]:
        d.download(s["parts"][0]["id"],p)
    else:
        with p.open("wb") as dst:
            for part in sorted(s["parts"],key=lambda x:x["sequence"]):
                z=root/("segment_"+str(part["sequence"])+".zip")
                d.download(part["id"],z)
                if sha(z)!=part["sha"]:raise RuntimeError("Staged ZIP SHA mismatch")
                with zipfile.ZipFile(z) as arc:
                    if arc.testzip() is not None or arc.namelist()!=[part["member"]]:raise RuntimeError("Staged ZIP invalid")
                    data=arc.read(part["member"])
                    if hashlib.sha256(data).hexdigest()!=part.get("member_sha",part.get("member_sha256")):raise RuntimeError("Staged member SHA mismatch")
                    dst.write(data)
                z.unlink()
    if p.stat().st_size!=s["size"] or sha(p)!=s["sha"]:raise RuntimeError("Staged byte reconstruction mismatch")
    return p
def plan():
    rq.runtime();d=rq.BacktestDrive();g=rq.gate();pi.send=rq.send
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);cfg,rec,index=metadata(d,None,root);parts=ordered(index["partitions"])
        raw=restore(d,rec["output"],root,"alfonso_original.parquet")
        # Project only the fields necessary for validation; the original 299,355 evidence rows stay intact in Drive.
        cols=["source_tickers","publication_date","publication_raw","title","metadata_json","revision","source_file","source","row_group","row_in_group"]
        source=pq.read_table(raw,columns=cols);rows=source["metadata_json"].to_pylist()
        compact=[json.dumps({k:v for k,v in json.loads(x).items() if k in ("ticker","company","pub_date","rss_url","hash")},ensure_ascii=False,separators=(",",":")) for x in rows]
        source=source.set_column(source.schema.get_field_index("metadata_json"),"metadata_json",pa.array(compact,type=pa.string()))
        if source.num_rows!=rec["counts"]["preserved_rows"]:raise RuntimeError("Source row total changed")
        maxdate=max(source["publication_date"].to_pylist())
        tasks=[i for i,p in enumerate(parts) if p["partition"].split("_",1)[1].replace("_","-")<=maxdate[:7] and not p.get("alfonso_transaction_receipt_id")]
        # Ten independent groups fit alongside the active recovery lane on this account;
        # every remaining eligible partition is assigned, no scope cap.
        groups=[tasks[i:i+8] for i in range(0,len(tasks),8)]
        inputs=[]
        for n,group in enumerate(groups):
            first=parts[group[0]]["partition"].split("_",1)[1].replace("_","-")+"-01"
            last=parts[group[-1]]["partition"].split("_",1)[1].replace("_","-")+"-01"
            lower=(dt.date.fromisoformat(first)-dt.timedelta(days=31)).isoformat()
            upper=(dt.date.fromisoformat(last)+dt.timedelta(days=32)).isoformat()
            mask=pc.and_(pc.greater_equal(source["publication_date"],lower),pc.less(source["publication_date"],upper))
            out=root/("alfonso_evidence_group_"+str(n)+".parquet")
            pq.write_table(source.filter(mask),out,compression="zstd")
            inputs.append({"group":n,"positions":group,"input":pi.save_file(g,out)})
            out.unlink()
        save(d,g,root,"alfonso_master_plan.json",{"index_id":cfg["index_id"],"source_receipt":cfg["source_receipt"],"source_rows":source.num_rows,"partitions":parts,"groups":inputs,"max_publication_date":maxdate})
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("matrix="+json.dumps({"include":[{"group":n} for n in range(len(groups))]},separators=(",",":"))+"\n")
        print("Actual source evidence prepared; pending master partitions:",len(tasks),"groups:",len(groups),flush=True)
def worker(group):
    rq.runtime();d=rq.BacktestDrive();g=rq.gate();pi.send=rq.send
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);rf=folder(d,os.environ["GITHUB_RUN_ID"]);plan=json_file(d,only(d.list(rf),"alfonso_master_plan.json"),root/"plan.json")
        spec=plan["groups"][group];parts=plan["partitions"];source=restore(d,spec["input"],root,"source.parquet")
        previous=None;previous_pos=None;errors=[]
        for pos in spec["positions"]:
            p=parts[pos];name=p["partition"];receipt={"partition":name,"master_id":p["id"],"prior_sha":p["sha"],"source_receipt":plan["source_receipt"],"index_id":plan["index_id"],"status":"FAILED"}
            try:
                # Reuse an existing verified receipt from the same run, if this group was retried.
                prior_receipts=[m for m in d.list(rf) if m["name"]=="alfonso_"+name+"_receipt.json"]
                if prior_receipts:
                    old=json_file(d,prior_receipts[0],root/"prior_receipt.json");(root/"prior_receipt.json").unlink()
                    if old["status"] in ("VALIDATED_STAGED","NO_NEW_ELIGIBLE_EVENTS"):
                        if d.stat(p["id"])["sha256Checksum"]!=p["sha"]:raise RuntimeError("Master changed after previous stage")
                        if all(d.stat(v["id"])["sha256Checksum"]==v["sha"] for v in old.get("output",{}).get("parts",[])):continue
                if pos>0 and previous_pos!=pos-1:
                    prev=parts[pos-1];m=d.stat(prev["id"])
                    if m["sha256Checksum"]!=prev["sha"]:raise RuntimeError("Previous master partition changed")
                    with d.open(prev["id"]) as f:previous=last_dates(f)
                src=root/"master.parquet";cand=root/"candidates.parquet";out=root/("alfonso_"+name+".parquet")
                m=d.download(p["id"],src)
                if m["sha256Checksum"]!=p["sha"]:raise RuntimeError("Master changed since plan")
                current=last_dates(src);boundary=min(previous.values()).isoformat() if previous else "2020-05-20"
                counts=candidate(source,src,boundary,cand,{k:v.isoformat() for k,v in (previous or {}).items()})
                previous=current;previous_pos=pos
                receipt["candidate_counts"]=counts
                if not cand.exists():
                    receipt["status"]="NO_NEW_ELIGIBLE_EVENTS"
                else:
                    subprocess.run([sys.executable,str(ROOT/"append_alfonso.py"),str(src),"--expected-sha",p["sha"],"--dispositions",str(cand),"--output",str(out)],check=True)
                    validation=json.loads((root/(out.stem+"_receipt.json")).read_text());receipt["validation"]=validation
                    if validation["counts"].get("added_events",0):
                        receipt["output"]=pi.save_file(g,out);receipt["status"]="VALIDATED_STAGED"
                    else:receipt["status"]="NO_NEW_ELIGIBLE_EVENTS"
                save(d,g,root,"alfonso_"+name+"_receipt.json",receipt);print(name,receipt["status"],flush=True)
            except Exception as e:
                errors.append(name);receipt["error"]=str(e)[:500];save(d,g,root,"alfonso_"+name+"_failure.json",receipt);print(name,"failed; continuing",flush=True)
            finally:
                for f in root.glob("master.parquet"):f.unlink()
                for f in root.glob("candidates.parquet"):f.unlink()
                for f in root.glob("alfonso_"+name+".parquet"):f.unlink()
                for f in root.glob("alfonso_"+name+"_receipt.json"):f.unlink()
        if errors:raise RuntimeError("Unresolved partitions: "+",".join(errors))
def finish():
    rq.runtime();d=rq.BacktestDrive();g=rq.gate()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);rf=folder(d,os.environ["GITHUB_RUN_ID"]);files=list(d.list(rf));plan=json_file(d,only(files,"alfonso_master_plan.json"),root/"plan.json")
        expected=[plan["partitions"][n]["partition"] for group in plan["groups"] for n in group["positions"]];results=[]
        for name in expected:
            rs=[m for m in files if m["name"]=="alfonso_"+name+"_receipt.json"]
            if not rs:results.append({"partition":name,"status":"MISSING_OR_FAILED"});continue
            p=root/"receipt.json";r=json_file(d,rs[0],p);p.unlink();results.append({"partition":name,"status":r["status"],"receipt_id":rs[0]["id"],"new_events":r.get("validation",{}).get("counts",{}).get("added_events",0)})
        save(d,g,root,"alfonso_master_integration_summary.json",{"status":"VALIDATED_STAGE_NOT_PUBLISHED","results":results,"expected":len(expected)})
        print(collections.Counter(r["status"] for r in results),flush=True)
        if any(r["status"]=="MISSING_OR_FAILED" for r in results):raise SystemExit(2)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("command",choices=["plan","worker","finish"]);p.add_argument("--group",type=int);a=p.parse_args()
    assert os.environ["GITHUB_REPOSITORY"]=="carsourcekc-art/AI-Screener-"
    if a.command=="plan":plan()
    elif a.command=="worker":worker(a.group)
    else:finish()
