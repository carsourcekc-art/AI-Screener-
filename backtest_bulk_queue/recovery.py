"""Recover failed input files using original plan and actual artifact receipts.
Successful files are never fetched again. Verified partial row groups are retained.
"""
import collections,hashlib,json,os,pathlib,re,tempfile,zipfile
import requests

ROOT=pathlib.Path(__file__).resolve().parent
CFG=json.loads((ROOT/"recovery.json").read_text())
OUT=pathlib.Path("bulk_delivery");OUT.mkdir(exist_ok=True)
API="https://api.github.com/repos/"+os.environ["GITHUB_REPOSITORY"]
TOKEN=os.environ["GH_TOKEN"]
def key(t):
    return (t["id"],t["revision"],t["file"])
def tag(t):
    return "bulk_"+t["id"]+"_"+hashlib.sha256((t["revision"]+"|"+t["file"]).encode()).hexdigest()[:20]
def digest(f):
    return hashlib.file_digest(f,"sha256").hexdigest()
def download(a,p):
    with requests.get(f"{API}/actions/artifacts/{a['id']}/zip",headers={"Authorization":"Bearer "+TOKEN,"Accept":"application/vnd.github+json"},stream=True,timeout=(30,180)) as r:
        r.raise_for_status()
        with p.open("wb") as f:
            for b in r.iter_content(1024*1024):f.write(b)
    if p.stat().st_size!=a["size_in_bytes"]:raise RuntimeError("Artifact size mismatch")
    with p.open("rb") as f:
        if a.get("digest")!="sha256:"+digest(f):raise RuntimeError("Artifact digest mismatch")
def plan():
    groups=CFG["failed_groups"];arts={a["name"]:a for a in CFG["artifacts"]}
    errors=collections.Counter();retry=[];prior_success=0;prior_rows=0;resumed=0;issues=[]
    with tempfile.TemporaryDirectory() as tmp:
        path=pathlib.Path(tmp)/"a.zip";download(arts["bulk-plan"],path)
        with zipfile.ZipFile(path) as z:
            original=json.loads(z.read("plan.json"))
        files=original["planned_files"]
        n=min(200,len(files));batches=[[] for _ in range(n)];weights=[0]*n
        for job in sorted(files,key=lambda x:-x["bytes"]):
            idx=min(range(n),key=lambda k:(weights[k],len(batches[k])))
            batches[idx].append(job);weights[idx]+=max(1,job["bytes"])
        for group in groups:
            a=arts[f"bulk-shard-{group}-attempt-1"];download(a,path)
            with zipfile.ZipFile(path) as z:
                members={x.filename:x for x in z.infolist()}
                for t in batches[group]:
                    name=tag(t)+"_receipt.json";old=None
                    if name in members:
                        old=json.loads(z.read(name))
                        if key(old["source"])!=key(t):raise RuntimeError("Receipt source mismatch")
                    if old and old["status"] in ("STAGED_ARTIFACT","STAGED_DRIVE"):
                        prior_success+=1;prior_rows+=old["rows"];continue
                    if old:
                        err=old.get("error",{});errors[str(err.get("type"))+":"+str(err.get("http_status"))]+=1
                    else:errors["MISSING_RECEIPT"]+=1
                    resume=[]
                    if old and t["kind"]=="hf":
                        for o in old.get("outputs",[]):
                            if o["status"]!="ARTIFACT_PENDING" or o["name"] not in members:continue
                            with z.open(o["name"]) as f:
                                if members[o["name"]].file_size!=o["size"] or digest(f)!=o["sha"]:continue
                            resume.append(dict(o,artifact_id=a["id"],artifact_name=a["name"],artifact_run=CFG["prior_run"]))
                    if resume:resumed+=len(resume)
                    retry.append(dict(t,resume_outputs=resume,prior_artifact_id=a["id"],prior_error=old.get("error") if old else None))
    report={"original_planned_files":len(files),"failed_groups":len(groups),"verified_successful_files_within_failed_groups":prior_success,"prior_success_rows":prior_rows,"retry_files":len(retry),"verified_partial_row_groups_reused":resumed,"failure_types":dict(errors),"tasks":retry}
    (OUT/"recovery_plan.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="tasks"},sort_keys=True),flush=True)
    # Modest concurrent source requests after the original late-batch failures.
    m=min(160,len(retry));groups=[[] for _ in range(m)];w=[0]*m
    for task in sorted(retry,key=lambda x:-x["bytes"]):
        i=min(range(m),key=lambda j:(w[j],len(groups[j])));groups[i].append(task);w[i]+=max(1,task["bytes"])
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("matrix="+json.dumps({"include":[{"id":str(i),"tasks":g} for i,g in enumerate(groups)]},separators=(",",":"))+"\n")
if __name__=="__main__":plan()
