"""Transfer already processed private Actions artifacts into the approved Drive staging gateway.
No source redownload, no master write, no credential or gateway permission changes.
"""
import argparse,hashlib,json,os,re,tempfile,zipfile
from pathlib import Path
import requests
from intake_runner import gate,send,write_json
from preserve_intake import save_file
from drive_access import BacktestDrive,STAGING

ROOT=Path(__file__).resolve().parent
CONFIG=json.loads((ROOT/"START.json").read_text())
REPO=os.environ["GITHUB_REPOSITORY"]
RUN=int(CONFIG["artifact_source_run"])
if REPO!="carsourcekc-art/AI-Screener-" or RUN!=52298988090:
    raise RuntimeError("Unexpected source repository or run")
API=f"https://api.github.com/repos/{REPO}"
def api():
    s=requests.Session();s.headers.update({"Authorization":"Bearer "+os.environ["GH_TOKEN"],"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"})
    return s
def artifact_name(a):
    return f"artifact_{RUN}_{a['id']}.zip"
def list_artifacts():
    s=api();out=[]
    for page in range(1,100):
        r=s.get(f"{API}/actions/runs/{RUN}/artifacts",params={"per_page":100,"page":page},timeout=60);r.raise_for_status()
        batch=r.json()["artifacts"]
        for a in batch:
            if a["expired"]:raise RuntimeError("Expired source artifact")
            if not re.fullmatch(r"bulk-plan|bulk-shard-\d+-attempt-\d+",a["name"]):raise RuntimeError("Unexpected artifact")
            if a.get("digest") and not re.fullmatch(r"sha256:[0-9a-f]{64}",a["digest"]):raise RuntimeError("Invalid digest")
            out.append({k:a.get(k) for k in ("id","name","size_in_bytes","digest","expires_at")})
        if len(batch)<100:break
    if len({x["id"] for x in out})!=len(out) or not out:raise RuntimeError("Artifact inventory invalid")
    return sorted(out,key=lambda a:a["id"])
def getdrive():
    g=gate()
    if not g.control("probe").get("verified"):raise RuntimeError("Drive probe not verified")
    return g
def plan():
    g=getdrive();s=api();r=s.get(f"{API}/actions/runs/{RUN}",timeout=60);r.raise_for_status();run=r.json()
    if run["status"]!="completed":raise RuntimeError("Source run still changing; wait until complete")
    artifacts=list_artifacts()
    tasks=[{"source":"artifact_transfer","index":i,"part":0,"artifact":a} for i,a in enumerate(artifacts)]
    if len(tasks)>256:raise RuntimeError("Too many matrix tasks; partition explicitly")
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/f"artifact_transfer_plan_{RUN}.json";write_json(p,{"source_run":RUN,"source_conclusion":run["conclusion"],"artifacts":artifacts,"total_bytes":sum(a["size_in_bytes"] for a in artifacts)});receipt=send(g,p)
        print("Verified Drive plan",receipt["id"],"artifacts",len(tasks),flush=True)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("matrix="+json.dumps({"include":tasks},separators=(",",":"))+"\n")
def worker(task):
    a=task["artifact"];g=getdrive()
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/artifact_name(a);h=hashlib.sha256();n=0
        # Requests removes Authorization on cross-origin redirects. Never log signed storage URLs.
        with api().get(f"{API}/actions/artifacts/{int(a['id'])}/zip",stream=True,timeout=(30,180)) as r:
            r.raise_for_status()
            with p.open("wb") as f:
                for b in r.iter_content(1024*1024):f.write(b);h.update(b);n+=len(b)
        if n!=a["size_in_bytes"]:raise RuntimeError("Artifact size mismatch")
        digest=h.hexdigest()
        if a.get("digest") and a["digest"]!="sha256:"+digest:raise RuntimeError("Artifact checksum mismatch")
        with zipfile.ZipFile(p) as z:
            members=len(z.infolist())
            if z.testzip() is not None:raise RuntimeError("Artifact ZIP CRC mismatch")
        result=save_file(g,p)
        if result["sha"]!=digest or result["size"]!=n:raise RuntimeError("Drive delivery mismatch")
        q=Path(t)/f"artifact_transfer_receipt_{a['id']}.json"
        write_json(q,{"status":"DRIVE_VERIFIED_ARTIFACT_NOT_MASTER","source_run":RUN,"artifact":a,"members":members,"output":result,"sha":digest,"size":n})
        receipt=send(g,q);print("Drive verified",a["name"],n,"bytes",members,"members",receipt["id"],flush=True)
def finish():
    d=BacktestDrive();g=getdrive()
    folders=[m for m in d.list(STAGING) if m["name"]=="run_"+os.environ["GITHUB_RUN_ID"]]
    if len(folders)!=1:raise RuntimeError("Missing unique transfer staging folder")
    files={m["name"]:m for m in d.list(folders[0]["id"])}
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        def read(name):
            p=root/name;d.download(files[name]["id"],p);return json.loads(p.read_text())
        plan=read(f"artifact_transfer_plan_{RUN}.json");ok=[];missing=[];total=0
        for a in plan["artifacts"]:
            name=f"artifact_transfer_receipt_{a['id']}.json"
            if name not in files:missing.append(a["id"]);continue
            try:
                r=read(name)
                if r["artifact"]!=a or r["size"]!=a["size_in_bytes"]:raise RuntimeError("Receipt mismatch")
                for part in r["output"]["parts"]:
                    m=d.stat(part["id"])
                    if int(m["size"])!=part["size"] or m["sha256Checksum"]!=part["sha"]:raise RuntimeError("Drive part mismatch")
                ok.append({"artifact_id":a["id"],"receipt_id":files[name]["id"],"bytes":r["size"]});total+=r["size"]
            except Exception:missing.append(a["id"])
        q=root/f"artifact_transfer_summary_{RUN}.json";write_json(q,{"status":"ALL_ARTIFACTS_DRIVE_VERIFIED" if not missing else "PARTIAL","source_run":RUN,"source_conclusion":plan["source_conclusion"],"verified":ok,"missing":missing,"verified_bytes":total,"note":"Preserved source archives only; master unchanged."});send(g,q)
        print("Drive verified artifacts",len(ok),"missing",len(missing),"bytes",total,flush=True)
        if missing:raise SystemExit(2)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan","worker","finish"]);p.add_argument("--task");a=p.parse_args()
    if a.mode=="plan":plan()
    elif a.mode=="worker":worker(json.loads(a.task))
    else:finish()
