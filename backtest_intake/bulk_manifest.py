"""Build a source-file/row-group manifest from already verified bulk source archives.
Read only ZIP metadata and saved JSON receipts, never redownload source files.
This manifest is input to source-specific historical reconciliation, not master integration.
"""
import argparse,collections,hashlib,json,os,tempfile,zipfile
import requests
from pathlib import Path
import drive_access
from drive_access import BacktestDrive,STAGING
from intake_runner import gate,send,write_json
drive_access.CHUNK=1024*1024
CFG=json.loads((Path(__file__).resolve().parent/"START.json").read_text())
RUNS={52298988090,52303189500}
def read_json(d,id,root):
    p=root/(id+".json")
    d.download(id,p)
    try:return json.loads(p.read_text())
    finally:p.unlink(missing_ok=True)
def verified_folder(d):
    matches=[m for m in d.list(STAGING) if m["name"]=="run_"+os.environ["GITHUB_RUN_ID"]]
    if len(matches)!=1:raise RuntimeError("Missing unique run folder")
    return matches[0]["id"]
def previous_records(d,root,with_catalog=False):
    config=CFG.get("prior_index")
    if not config:return []
    p=root/"prior_index.zip";d.download(config["id"],p)
    with p.open("rb") as f:actual=hashlib.file_digest(f,"sha256").hexdigest()
    if actual!=config["sha256"]:raise RuntimeError("Prior index SHA mismatch")
    with zipfile.ZipFile(p) as z:
        if z.testzip() is not None:raise RuntimeError("Prior index CRC failure")
        r=json.loads(z.read("records.json"))
        catalog=json.loads(z.read("catalog.json")) if with_catalog else []
    p.unlink()
    rows=r["records"]
    if len(rows)!=config["archives"] or len({x["artifact_id"] for x in rows})!=len(rows):raise RuntimeError("Prior index archive count mismatch")
    return (rows,catalog) if with_catalog else rows
def plan():
    d=BacktestDrive();g=gate()
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);tasks=[];seen=set()
        for id in CFG["transfer_summary_ids"]:
            s=read_json(d,id,root);run=int(s["source_run"])
            if run not in RUNS or s["missing"]:raise RuntimeError("Incomplete or unexpected transfer summary")
            expected=201 if run==52298988090 else 161
            total=43558430218 if run==52298988090 else 3862024036
            if len(s["verified"])!=expected or int(s["verified_bytes"])!=total:raise RuntimeError("Transfer inventory mismatch")
            for x in s["verified"]:
                if x["artifact_id"] in seen:raise RuntimeError("Duplicate archive")
                seen.add(x["artifact_id"]);tasks.append(dict(x,source_run=run))
        if len(tasks)!=362:raise RuntimeError("Missing archive records")
        prior,catalog=previous_records(d,root,True);done={a["artifact_id"] for a in prior}
        cat={a["artifact_id"]:a for a in catalog}
        if len(cat)!=362 or set(cat)!=seen:raise RuntimeError("Catalog inventory mismatch")
        for t in tasks:
            a=cat[t["artifact_id"]]
            if a["bytes"]!=t["bytes"] or a["source_run"]!=t["source_run"]:raise RuntimeError("Catalog source or size mismatch")
            t.update(sha=a["sha"],archive_id=a["archive_id"])
        for a in prior:
            m=cat[a["artifact_id"]]
            if a["archive_id"]!=m["archive_id"] or a["archive_sha"]!=m["sha"]:raise RuntimeError("Prior verified archive differs from catalog")
        if not done.issubset(seen):raise RuntimeError("Prior index has unexpected archive")
        todo=[x for x in tasks if x["artifact_id"] not in done]
        groups=[todo[i:i+8] for i in range(0,len(todo),8)]
        p=root/"bulk_manifest_plan.json";write_json(p,{"tasks":tasks,"groups":len(groups),"previous_indexed":len(done)});rr=send(g,p);print("Verified Drive plan",rr["id"],"archives",len(tasks),"previous",len(done),"remaining",len(todo),"groups",len(groups),flush=True)
        matrix=[{"source":"bulk_manifest","index":i,"part":0,"archives":group} for i,group in enumerate(groups)]
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("matrix="+json.dumps({"include":matrix},separators=(",",":"))+"\n")
def archive_receipts(d,t,root):
    # The original GitHub artifacts and private Drive copies were SHA verified
    # end-to-end before this job. Read retained GitHub bytes, not repeated
    # Apps Script range requests against large Drive archives. Check the exact
    # immutable digest and byte count again; retain the verified Drive ID.
    aid=t["artifact_id"];p=root/("archive_"+str(aid)+".zip")
    repo=os.environ["GITHUB_REPOSITORY"]
    if repo!="carsourcekc-art/AI-Screener-" or t["source_run"] not in RUNS:raise RuntimeError("Unexpected source")
    h=hashlib.sha256();n=0
    try:
        with requests.get(f"https://api.github.com/repos/{repo}/actions/artifacts/{aid}/zip",headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"],"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"},stream=True,timeout=(30,180)) as res:
            res.raise_for_status()
            with p.open("wb") as f:
                for b in res.iter_content(1024*1024):f.write(b);h.update(b);n+=len(b)
        if n!=t["bytes"] or h.hexdigest()!=t["sha"]:raise RuntimeError("Original artifact digest or size mismatch")
        return read_archive_members(p,t)
    finally:p.unlink(missing_ok=True)
def read_archive_members(p,t):
    receipts=[];plans=[];part={"id":t["archive_id"]};r={"sha":t["sha"]};a={"id":t["artifact_id"]}
    with zipfile.ZipFile(p) as z:
        members={}
        for info in z.infolist():
            if info.is_dir():continue
            name=Path(info.filename).name
            if name in members:raise RuntimeError("Ambiguous duplicate ZIP member")
            members[name]=info
        for name,info in members.items():
            if name.endswith("_receipt.json"):
                # ZipFile.read validates the CRC of the receipt; source data CRC/SHA was validated at transfer.
                receipt=json.loads(z.read(info))
                if "source" not in receipt or "status" not in receipt:raise RuntimeError("Invalid source receipt")
                current=[]
                for out in receipt.get("outputs",[]):
                    match=members.get(out["name"])
                    if match is None or match.file_size!=out["size"]:raise RuntimeError("Source output missing or wrong size")
                    current.append(dict(out,member=match.filename,archive_id=part["id"],archive_sha=r["sha"]))
                receipts.append(dict(receipt,outputs=current,artifact_id=a["id"],archive_drive_id=part["id"]))
            elif name in ("plan.json","recovery_plan.json"):
                plans.append({"name":name,"record":json.loads(z.read(info))})
    if not receipts and not plans:raise RuntimeError("Archive contained no receipts/plan")
    return {"artifact_id":a["id"],"source_run":t["source_run"],"archive_id":part["id"],"archive_sha":r["sha"],"receipts":receipts,"plans":plans}
def worker(t):
    d=BacktestDrive();g=gate();records=[];missing=[]
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        for a in t["archives"]:
            try:
                records.append(archive_receipts(d,a,root));print("indexed archive",a["artifact_id"],"receipts",len(records[-1]["receipts"]),flush=True)
            except Exception as e:
                missing.append({"artifact_id":a["artifact_id"],"exception":type(e).__name__,"reason":str(e)[:180]});print("archive index failed",a["artifact_id"],type(e).__name__,flush=True)
        q=root/f'bulk_manifest_group_{t["index"]}.zip'
        with zipfile.ZipFile(q,"w",zipfile.ZIP_DEFLATED) as z:z.writestr("records.json",json.dumps({"records":records,"missing":missing},separators=(",",":")))
        rr=send(g,q);print("Saved group index",len(records),"missing",len(missing),rr["id"],flush=True)
    if missing:raise SystemExit(2)
def key(t):
    return (t["id"],t.get("repo",""),t.get("revision",""),t["file"])
def finish():
    d=BacktestDrive();g=gate();folder=verified_folder(d)
    files={m["name"]:m for m in d.list(folder)}
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);plan=read_json(d,files["bulk_manifest_plan.json"]["id"],root)
        inventory={};all_receipts=collections.defaultdict(list);planned={};missing=[];conflicts=[]
        groups=[{"records":previous_records(d,root),"missing":[]}]
        for i in range(plan["groups"]):
            name=f"bulk_manifest_group_{i}.zip"
            if name not in files:missing.append({"group":i,"reason":"No saved group"});continue
            p=root/name;d.download(files[name]["id"],p)
            with zipfile.ZipFile(p) as z:r=json.loads(z.read("records.json"))
            p.unlink()
            groups.append(r)
        for r in groups:
            missing.extend(r["missing"])
            for a in r["records"]:
                if a["artifact_id"] in inventory:raise RuntimeError("Archive indexed twice")
                inventory[a["artifact_id"]]=a["archive_id"]
                for p in a["plans"]:
                    if p["name"]=="plan.json" and a["source_run"]==52298988090:
                        for t in p["record"]["planned_files"]:planned[key(t)]=t
                for rec in a["receipts"]:
                    all_receipts[key(rec["source"])].append(rec)
        source_counts=collections.defaultdict(lambda:{"planned":0,"complete_files":0,"raw_rows":0,"failed_or_missing_files":0,"fields":set(),"nonnull":collections.Counter()})
        index=[]
        for k,t in planned.items():
            src=source_counts[k[0]];src["planned"]+=1;arr=all_receipts.get(k,[])
            complete=[r for r in arr if r["status"] in ("STAGED_ARTIFACT","STAGED_DRIVE") and int(r.get("rows",0))==int(r.get("expected_rows",r.get("rows",0)))]
            if not complete:
                src["failed_or_missing_files"]+=1
                index.append({"source":t,"status":"UNRESOLVED","receipts":arr});continue
            chosen=sorted(complete,key=lambda r:int(r.get("run_id") or 0))[-1]
            if len(complete)>1 and any(r["rows"]!=chosen["rows"] or r.get("fields")!=chosen.get("fields") for r in complete):
                conflicts.append({"source":t,"reason":"Multiple completed receipts disagree"});src["failed_or_missing_files"]+=1;index.append({"source":t,"status":"CONFLICT","receipts":arr});continue
            outputs=list(chosen["outputs"])
            for prev in chosen.get("prior_outputs",[]):
                hits=[o for r in arr for o in r["outputs"] if o["sha"]==prev["sha"] and o.get("row_group")==prev.get("row_group")]
                if not hits:conflicts.append({"source":t,"reason":"Prior row-group unresolved"});break
                outputs.append(hits[0])
            if len(outputs)!=len(chosen["outputs"])+len(chosen.get("prior_outputs",[])):
                src["failed_or_missing_files"]+=1;index.append({"source":t,"status":"UNRESOLVED_PRIOR","receipts":arr});continue
            src["complete_files"]+=1;src["raw_rows"]+=int(chosen["rows"])
            src["fields"].update(x["name"] if isinstance(x,dict) else x for x in chosen.get("fields",[]))
            src["nonnull"].update(chosen.get("nonnull",{}))
            index.append({"source":t,"status":"STAGED_RECEIPT_INDEXED","rows":chosen["rows"],"fields":chosen.get("fields",[]),"nonnull":chosen.get("nonnull",{}),"outputs":outputs,"artifact_id":chosen["artifact_id"]})
        extras=[list(k) for k in all_receipts if k not in planned]
        result={"status":"INDEX_COMPLETE" if len(planned)==1835 and len(inventory)==362 and not missing and not conflicts and not extras and all(x["failed_or_missing_files"]==0 for x in source_counts.values()) else "INDEX_PARTIAL","planned_files":len(planned),"archive_count":len(inventory),"source_counts":{},"missing":missing,"conflicts":conflicts,"extra_receipt_keys":extras,"note":"Raw row counts and fields only; not eligible dated data, unique events, or master additions."}
        for k,v in source_counts.items():
            result["source_counts"][k]=dict(v,fields=sorted(v["fields"]),nonnull=dict(v["nonnull"]))
        q=root/"bulk_source_file_index.zip"
        with zipfile.ZipFile(q,"w",zipfile.ZIP_DEFLATED) as z:
            z.writestr("index.jsonl","\n".join(json.dumps(x,separators=(",",":")) for x in index))
            z.writestr("summary.json",json.dumps(result,indent=2))
        rr=send(g,q);result["index_zip"]=rr
        s=root/f"bulk_source_file_summary_attempt_{os.environ.get('GITHUB_RUN_ATTEMPT','1')}.json";write_json(s,result);sr=send(g,s)
        print(result["status"],"archives",len(inventory),"planned files",len(planned),"summary",sr["id"],flush=True)
        for src,v in result["source_counts"].items():print(src,v["complete_files"],v["raw_rows"],len(v["fields"]),flush=True)
        if result["status"]!="INDEX_COMPLETE":raise SystemExit(2)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan","worker","finish"]);p.add_argument("--task");a=p.parse_args()
    if a.mode=="plan":plan()
    elif a.mode=="worker":worker(json.loads(a.task))
    else:finish()
