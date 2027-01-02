"""Bounded-concurrency source queue. Uses existing private Drive OIDC transport.
Each job owns one distinct source scope. No master writes or public artifacts.
The matrix schedules the next source automatically as a slot frees.
"""
import argparse, contextlib, hashlib, json, os, random, re, tempfile, time, zipfile
from pathlib import Path
from urllib.parse import urlparse, quote
ROOT = Path(__file__).resolve().parent
QUEUE = json.loads((ROOT / "ROLLING_QUEUE.json").read_text())
ACCOUNTS = {"carsourcekc-art/AI-Screener-", "thedukeryan/-backtest-bulk"}
DATA_EXT = (".parquet", ".csv", ".tsv", ".json", ".jsonl", ".ndjson", ".csv.gz", ".jsonl.gz", ".json.gz", ".tsv.gz", ".zip", ".xlsx", ".duckdb", ".sqlite", ".sqlite3", ".db", ".feather", ".arrow", ".tar.gz", ".txt.gz")
OPEN_LICENSES = {"mit", "apache-2.0", "cc0-1.0", "cc-by-4.0", "cc-by-3.0", "cc-by-sa-4.0", "cc-by-sa-3.0", "bsd-2-clause", "bsd-3-clause", "unlicense", "public-domain", "pddl", "odc-by", "odbl", "gpl", "gpl-2.0", "gpl-3.0", "gpl-2.0-only", "gpl-3.0-only", "gpl-2.0-or-later", "gpl-3.0-or-later", "agpl-3.0", "mpl-2.0", "cc-pddc"}
PART_BYTES = 64 * 1024 * 1024  # transport packaging, not a source or runtime limit
class Blocked(Exception): pass

def validate_queue(q=QUEUE):
    entries = q["tasks"]
    ids = [t["id"] for t in entries]
    if len(ids) != len(set(ids)) or set(ids) & set(q["excluded"]):
        raise ValueError("Duplicate or conflicting source disposition")
    if len(ids) + len(q["excluded"]) != q["catalog_count"]:
        raise ValueError("Source register accounting mismatch")
    if any(t["account"] not in ACCOUNTS or not re.fullmatch(r"[A-Z0-9-]+", t["id"]) for t in entries):
        raise ValueError("Invalid assignment")
    return entries

def assigned():
    a = os.environ["GITHUB_REPOSITORY"]
    if a not in ACCOUNTS:
        raise RuntimeError("Unapproved repository")
    entries=[t for t in validate_queue() if t["account"] == a]
    if os.environ.get("ROLLING_TARGETED_RECOVERY")=="true":
        marker=json.loads((ROOT/"START.json").read_text())
        selected=marker.get("recovery_sources",[])
        if not selected or len(selected)!=len(set(selected)) or not set(selected)<= {t["id"] for t in entries}:
            raise RuntimeError("Invalid targeted recovery scopes")
        entries=[t for t in entries if t["id"] in selected]
    return entries

def read_start():
    marker = json.loads((ROOT / "START.json").read_text())
    if marker.get("mode") != "rolling" or marker.get("queue_id") != QUEUE["queue_id"]:
        raise RuntimeError("Immutable queue request mismatch")
    return marker

def open_license(v):
    if isinstance(v, dict):
        v = v.get("id") or v.get("key")
    values = v if isinstance(v, list) else [v]
    return bool(values) and all(isinstance(x, str) and x.lower() in OPEN_LICENSES for x in values)

def data_file(name, task):
    n = name.lower()
    if not n.endswith(DATA_EXT) or any(x in n.split("/") for x in (".git", "node_modules", "__pycache__")):
        return False
    if n.rsplit("/", 1)[-1] in ("package.json", "package-lock.json", "tsconfig.json", "config.json", "dataset_info.json", "dataset_infos.json", "metadata.json"):
        return False
    pattern = task.get("file_filter")
    if pattern and not re.search(pattern, name, re.I):
        return False
    year = re.search(r"(?:published_year|year)=(\d{4})(?:/|$)", name)
    return not year or 2020 <= int(year.group(1)) <= 2026

def public_url(u):
    p = urlparse(u)
    if p.scheme != "https" or not p.hostname or p.username or p.password or p.port not in (None, 443):
        raise Blocked("Only public HTTPS sources are supported")
    if re.search(r"(?:api[_-]?key|token|password|secret)=", p.query, re.I):
        raise Blocked("Credential-bearing URLs are not permitted")
    return p

def err(e):
    status = getattr(getattr(e, "response", None), "status_code", None)
    # Exception messages from external providers can contain signed URLs. Do not echo them.
    return {"type": type(e).__name__, "http_status": status, "reason": str(e)[:300] if isinstance(e, Blocked) else None}

def request(url, **kwargs):
    import requests
    public_url(url)
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=(30, 180), **kwargs)
            if r.status_code not in (429, 502, 503, 504):
                r.raise_for_status()
                return r
            if attempt == 3:
                r.raise_for_status()
            # Honor provider throttling; never rotate identities or proxies.
            from email.utils import parsedate_to_datetime
            wait = 60 * (2 ** attempt)
            retry = r.headers.get("Retry-After")
            if retry:
                try: wait = max(wait, int(retry))
                except ValueError:
                    try: wait = max(wait, int(parsedate_to_datetime(retry).timestamp() - time.time()))
                    except Exception: pass
            r.close()
            time.sleep(wait)
        except requests.exceptions.ConnectionError:
            if attempt == 3: raise
            time.sleep(15 * (2 ** attempt))
    raise RuntimeError("Request retry exhausted")

def discover_hf(repo, task):
    from huggingface_hub import HfApi
    from intake_runner import hub_info
    api = HfApi(token=os.environ.get("HF_TOKEN") or None)
    info = hub_info(api, repo, None)
    card = info.card_data.to_dict() if info.card_data else {}
    license = card.get("license")
    if getattr(info, "gated", False) or getattr(info, "private", False) or not open_license(license):
        raise Blocked("HF public redistribution license or unrestricted access not verified")
    files = [f for f in info.siblings if data_file(f.rfilename, task)]
    if not files:
        # Preserve native data if present, use converted Parquet only if no native data.
        info = hub_info(api, repo, "refs/convert/parquet")
        files = [f for f in info.siblings if data_file(f.rfilename, task)]
    if not files: raise Blocked("No matching native bulk data file")
    results = []
    for f in sorted(files, key=lambda x:x.rfilename):
        lfs = getattr(f, "lfs", None)
        digest = lfs.get("sha256") if isinstance(lfs, dict) else getattr(lfs, "sha256", None)
        results.append({"provider":"hf","repo":repo,"revision":info.sha,"path":f.rfilename,"size":f.size,"sha256":digest,"license":license})
    return results

def discover_github(url, task):
    p = public_url(url); parts = p.path.strip("/").split("/")
    if len(parts)<2: raise Blocked("No exact repository")
    repo = "/".join(parts[:2]); base = "https://api.github.com/repos/" + repo
    info = request(base).json()
    license = (info.get("license") or {}).get("spdx_id")
    if info.get("private") or not open_license(license):
        raise Blocked("GitHub repository data license or public access not verified")
    branch = info["default_branch"]
    prefix = ""
    if len(parts)>3 and parts[2] in ("tree", "blob"):
        branch=parts[3]; prefix="/".join(parts[4:])
    commit = request(base+"/commits/"+quote(branch,safe="")).json()
    revision = commit["sha"]
    tree = request(base+"/git/trees/"+commit["commit"]["tree"]["sha"]+"?recursive=1").json()
    if tree.get("truncated"):
        raise Blocked("Repository tree incomplete; requires scoped provider inventory")
    files=[]
    for x in tree.get("tree", []):
        path=x["path"]
        if x.get("type")!="blob" or (prefix and path!=prefix and not path.startswith(prefix.rstrip("/")+"/")) or not data_file(path, task): continue
        files.append({"provider":"github","repo":repo,"revision":revision,"path":path,"size":x.get("size"),"git_blob_sha":x.get("sha"),"license":license})
    if not files: raise Blocked("No matching licensed data files in repository")
    return files

def discover_zenodo(url, task):
    p=public_url(url); m=re.search(r"/records?/(\d+)",p.path)
    if not m: raise Blocked("Missing exact Zenodo record")
    rid=m.group(1); info=request("https://zenodo.org/api/records/"+rid).json()
    meta=info.get("metadata", {}); license=meta.get("license")
    if not open_license(license) or meta.get("access_right") not in (None,"open"):
        raise Blocked("Zenodo open data license or unrestricted access not verified")
    results=[]
    for f in info.get("files",[]):
        name=f.get("key","")
        if not data_file(name,task): continue
        u=f.get("links",{}).get("self") or f.get("links",{}).get("download")
        if not u or public_url(u).hostname not in ("zenodo.org","www.zenodo.org"): continue
        results.append({"provider":"zenodo","repo":"record/"+rid,"revision":str(info.get("id",rid)),"path":name,"url":u,"size":f.get("size"),"checksum":f.get("checksum"),"license":license})
    if not results: raise Blocked("No matching licensed archive files")
    return results

def discover(task):
    if task["kind"] in ("no_locator","targeted_adapter"):
        raise Blocked(task["reason"])
    if task["kind"]=="hf_org":
        from huggingface_hub import HfApi
        api=HfApi(token=os.environ.get("HF_TOKEN") or None)
        repos=[i.id for i in api.list_datasets(author=task["owner"]) if re.search(task["match"],i.id,re.I)]
        if not repos: raise Blocked("No distinct matching public dataset")
        urls=["https://huggingface.co/datasets/"+r for r in sorted(set(repos))]
    else:
        urls=task["urls"]
    priority={"hf":0,"github":1,"zenodo":2}
    def provider(u):
        p=public_url(u)
        if p.hostname=="huggingface.co" and p.path.startswith("/datasets/"): return "hf"
        if p.hostname=="github.com": return "github"
        if p.hostname=="zenodo.org": return "zenodo"
        return "web"
    prefer=task.get("prefer","hf")
    urls=sorted(urls,key=lambda u:(provider(u)!=prefer,priority.get(provider(u),9)))
    files=[]; issues=[]; seen=set()
    for u in urls:
        k=provider(u)
        try:
            if k=="hf":
                repo="/".join(public_url(u).path.strip("/").split("/")[1:3])
                if repo in seen: continue
                seen.add(repo); found=discover_hf(repo,task)
            elif k=="github": found=discover_github(u,task)
            elif k=="zenodo": found=discover_zenodo(u,task)
            else:
                # Actual provider probe, no crawling, purchases, execution, or login.
                with request(u,stream=True,headers={"User-Agent":"HistoricalStockResearch/1.0"}) as res:
                    mime=res.headers.get("Content-Type","").split(";")[0]
                    raise Blocked("Provider reachable (HTTP "+str(res.status_code)+", "+mime+"); exact licensed bulk download adapter not established")
            files.extend(found)
            if not (task.get("multi_hf") or task["kind"]=="hf_org"): break
        except Exception as e:
            issues.append({"provider":k,"locator":u,"error":err(e)})
    return files,issues

@contextlib.contextmanager
def stream(f):
    if f["provider"]=="hf":
        from huggingface_hub import HfFileSystem
        fs=HfFileSystem(token=os.environ.get("HF_TOKEN") or None)
        with fs.open("datasets/"+f["repo"]+"@"+f["revision"]+"/"+f["path"],"rb",block_size=8*1024*1024) as p:
            yield p
    else:
        u=f["url"] if f["provider"]=="zenodo" else "https://raw.githubusercontent.com/"+f["repo"]+"/"+f["revision"]+"/"+quote(f["path"],safe="/")
        with request(u,stream=True,headers={"Accept-Encoding":"identity"}) as r:
            r.raw.decode_content=True
            yield r.raw

def file_tag(source,f):
    return "rq_"+source+"_"+hashlib.sha256((f["provider"]+"|"+f["repo"]+"|"+f["revision"]+"|"+f["path"]).encode()).hexdigest()[:24]

def verify_part(d,p):
    m=d.stat(p["id"])
    return m.get("sha256Checksum")==p["sha"] and int(m["size"])==p["size"]

def own_folder(d,run_id=None):
    name="run_"+str(run_id or os.environ["GITHUB_RUN_ID"])
    matches=[x for x in d.list(STAGING) if x["name"]==name]
    if len(matches)!=1: return None
    return matches[0]["id"]

def read_json(d,m,root):
    p=root/m["name"]
    d.download(m["id"],p)
    try: return json.loads(p.read_text())
    finally: p.unlink(missing_ok=True)

def resume_id():
    if os.environ.get("ROLLING_TARGETED_RECOVERY")=="true":
        return str(read_start()["recovery_run_id"])
    return os.environ.get("ROLLING_RESUME_RUN_ID","").strip()
def prior_folders(d):
    ids=[s for s in [resume_id(),os.environ.get("ROLLING_EXTRA_RUN_ID","").strip(),*map(str,read_start().get("checkpoint_run_ids",[]))] if s]
    if any(not s.isdigit() for s in ids): raise RuntimeError("Invalid prior run ID")
    return [m["id"] for m in d.list(STAGING) if m["name"] in {"run_"+s for s in ids}]
def prior_source_receipt(d,source,root):
    # Prefer verified success or final blocked disposition from either checkpoint.
    rs=[source_receipt(d,list(d.list(folder)),source,root) for folder in prior_folders(d)]
    for r,m in rs:
        if r is not None and not needs_retry(d,r): return r,m
    return next(((r,m) for r,m in rs if r is not None),(None,None))
def run_folders(d):
    ids=[os.environ["GITHUB_RUN_ID"],resume_id(),os.environ.get("ROLLING_EXTRA_RUN_ID","").strip(),*map(str,read_start().get("checkpoint_run_ids",[]))]
    if any(not s.isdigit() for s in ids if s): raise RuntimeError("Invalid prior run ID")
    ids=[s for s in ids if s]
    expected={"run_"+x for x in ids}
    return [m["id"] for m in d.list(STAGING) if m["name"] in expected]

def previous_receipts(d,source,root):
    prior={}
    for m in (m for folder in run_folders(d) for m in d.list(folder)):
        if m["name"].startswith("rq_"+source+"_") and m["name"].endswith("_file_receipt.json"):
            try:
                r=read_json(d,m,root)
                if r.get("status")=="RAW_STAGED_VERIFIED" and all(verify_part(d,p) for p in r["parts"]):
                    prior[file_tag(source,r["file"])]=r
            except Exception: pass  # Not proven complete; retry only that input.
    return prior

def save_json(g,root,name,value):
    p=root/name; write_json(p,value); r=send(g,p); p.unlink(missing_ok=True); return r

def stash(g,root,source,f):
    tag=file_tag(source,f)
    size=0; h=hashlib.sha256(); md=hashlib.md5(); parts=[]
    expected=f.get("size"); blob=hashlib.sha1()
    if f.get("git_blob_sha") and expected is not None:
        blob.update(("blob "+str(expected)+"\0").encode())
    # Preserve exact input bytes in independently valid ZIPs; no huge local downloads.
    with stream(f) as s:
        i=0
        while True:
            buf=bytearray()
            while len(buf)<PART_BYTES:
                b=s.read(min(8*1024*1024,PART_BYTES-len(buf)))
                if not b: break
                buf.extend(b)
            if not buf: break
            if i==0 and buf.startswith(b"version https://git-lfs.github.com/spec/v1"):
                raise Blocked("Git LFS pointer, actual payload not obtained")
            i+=1; size+=len(buf); h.update(buf); md.update(buf); blob.update(buf)
            member=tag+".part%05d"%i; z= root/(member+".zip")
            with zipfile.ZipFile(z,"w",zipfile.ZIP_STORED,allowZip64=True) as a: a.writestr(member,buf)
            with zipfile.ZipFile(z) as a:
                if a.testzip() is not None or a.namelist()!=[member]: raise RuntimeError("ZIP CRC")
            p=send(g,z)
            p.update({"sequence":i,"member":member,"member_size":len(buf),"member_sha256":hashlib.sha256(buf).hexdigest()})
            parts.append(p); z.unlink()
    if expected is not None and size!=int(expected): raise RuntimeError("Original source byte count differs")
    if f.get("sha256") and f["sha256"]!=h.hexdigest(): raise RuntimeError("Source SHA256 differs")
    if (f.get("checksum") or "").startswith("md5:") and f["checksum"].split(":",1)[1]!=md.hexdigest(): raise RuntimeError("Source MD5 differs")
    if f.get("git_blob_sha") and f["git_blob_sha"]!=blob.hexdigest(): raise RuntimeError("Git blob SHA differs")
    if not parts: raise Blocked("Empty source input")
    result={"status":"RAW_STAGED_VERIFIED","file":f,"bytes":size,"sha256":h.hexdigest(),"parts":parts,"format":"ordered_zip_byte_parts_v1","historical_availability":"NOT_VALIDATED","master_integration":"NOT_RUN"}
    receipt=save_json(g,root,tag+"_file_receipt.json",result)
    return result,receipt

def retry_control(g):
    original=g.control
    def control(op,**fields):
        # Apps Script control traffic shares a bounded service across both public accounts.
        # Backpressure and jitter are applied only to Drive control calls, not source scheduling.
        for attempt in range(5):
            try: return original(op,**fields)
            except (RuntimeError,KeyError):
                if attempt==4: raise
                delay=min(60,5*(2**attempt))+random.uniform(1,12)
                print("Drive control retry",op,"attempt",attempt+1,flush=True)
                time.sleep(delay)
    g.control=control
    return g

def runtime():
    global gate,send,write_json,BacktestDrive,STAGING
    from intake_runner import gate as existing_gate,send as existing_send,write_json
    from drive_access import BacktestDrive as ExistingDrive,STAGING
    def gate(): return retry_control(existing_gate())
    def BacktestDrive():
        d=ExistingDrive()
        d.gateway=retry_control(d.gateway)
        return d
    def send(g,p):
        # Same verified begin/upload/verify contract as intake_runner.send, with
        # jittered gateway control and a bounded whole-transfer retry.
        with p.open("rb") as handle: digest=hashlib.file_digest(handle,"sha256").hexdigest()
        spec={"name":p.name,"sha":digest,"size":p.stat().st_size}
        for attempt in range(2):
            try:
                r=g.control("begin",**spec)
                if not r.get("verified"): g.upload(r["session"],p)
                r=g.control("verify",**spec)
                if not r.get("verified") or r.get("sha")!=spec["sha"] or r.get("size")!=spec["size"]:
                    raise RuntimeError("Drive receipt not verified")
                return dict(id=r["id"],**spec)
            except (RuntimeError,KeyError):
                if attempt==1: raise
                time.sleep(15+random.uniform(3,20))

def attempts_key(name):
    m=re.search(r"_attempt_(\d+)(?:_phase_(\d+))?\.json$",name)
    return (int(m.group(1)),int(m.group(2) or 1)) if m else (0,0)

def source_receipt(d,files,source,root):
    prefix="rolling_"+source+"_attempt_"
    matches=[m for m in files if m["name"].startswith(prefix) and m["name"].endswith(".json")]
    if not matches: return None,None
    # CarSource/Duke scopes never collide; prioritize current run by folder list insertion.
    for m in sorted(matches,key=lambda m:attempts_key(m["name"]),reverse=True):
        try:
            r=read_json(d,m,root)
            if r.get("source_id")==source and r.get("account")==os.environ["GITHUB_REPOSITORY"] and r.get("queue_id")==QUEUE["queue_id"]:
                return r,m
        except Exception: continue
    return None,None

def needs_retry(d,r):
    if not r: return True
    if r["status"]=="BLOCKED_OR_NO_ELIGIBLE_DATA":
        # Older receipts incorrectly classified discovery exceptions as permanent blocks.
        return any(i.get("error",i).get("type") not in (None,"Blocked") for i in r.get("issues",[]))
    if r["status"]!="RAW_STAGED_VERIFIED": return True
    try:
        return not all(verify_part(d,p) for f in r["files"] for p in f.get("parts",[]))
    except Exception:
        return True

def matrix_for(entries):
    return {"include":[{"source":t["id"],"index":i,"part":0} for i,t in enumerate(entries)]}

def retry_plan():
    read_start(); runtime(); d=BacktestDrive(); g=gate()
    folder=own_folder(d)
    if not folder: raise RuntimeError("No current run folder for recovery")
    files=list(d.list(folder))
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        todo=[]
        for t in assigned():
            r,_=source_receipt(d,files,t["id"],root)
            if r is None and resume_id():
                r,_=prior_source_receipt(d,t["id"],root)
            if needs_retry(d,r): todo.append(t)
        save_json(g,root,"rolling_retry_plan.json",{"queue_id":QUEUE["queue_id"],"assigned":[t["id"] for t in todo],"reason":"One automatic recovery pass for incomplete or missing results; blocked sources do not repeat."})
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        f.write("matrix="+json.dumps(matrix_for(todo),separators=(",",":"))+"\n")
        f.write("has_tasks="+str(bool(todo)).lower()+"\n")
    print("Automatic recovery pass:",len(todo),"incomplete scopes",flush=True)

def plan():
    read_start(); entries=assigned(); runtime()
    g=gate(); d=BacktestDrive()
    if not g.control("probe").get("verified"): raise RuntimeError("Drive gateway not verified")
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        save_json(g,root,"rolling_plan.json",{"queue_id":QUEUE["queue_id"],"account":os.environ["GITHUB_REPOSITORY"],"assigned":entries,"scope":"raw intake; not master integration","catalog_count":QUEUE["catalog_count"],"excluded":QUEUE["excluded"]})
    if resume_id():
        if not prior_folders(d): raise RuntimeError("Prior run checkpoint folder missing")
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            entries=[t for t in entries if needs_retry(d,prior_source_receipt(d,t["id"],root)[0])]
    matrix=matrix_for(entries)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        f.write("matrix="+json.dumps(matrix,separators=(",",":"))+"\n")
        f.write("has_tasks="+str(bool(entries)).lower()+"\n")
    print("Queued",len(entries),"unique source scopes; GitHub schedules up to 20 independent jobs.",flush=True)

def worker(source,phase=1):
    read_start(); runtime(); jobs={t["id"]:t for t in assigned()}
    if source not in jobs: raise RuntimeError("Source not assigned to this account")
    task=jobs[source]; g=gate(); d=BacktestDrive()
    result={"source_id":source,"name":task["name"],"queue_id":QUEUE["queue_id"],"account":os.environ["GITHUB_REPOSITORY"],"run_id":os.environ["GITHUB_RUN_ID"],"commit":os.environ.get("GITHUB_SHA"),"status":"FAILED","files":[],"issues":[],"master_integration":"NOT_RUN"}
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        try:
            files,issues=discover(task); result["issues"]=issues
            result["planned_files"]=len(files)
            if not files:
                result["status"]="FAILED" if any(i.get("error",{}).get("type")!="Blocked" for i in issues) else "BLOCKED_OR_NO_ELIGIBLE_DATA"
            else:
                prior=previous_receipts(d,source,root)
                processed=set()
                for f in files:
                    tag=file_tag(source,f)
                    if tag in processed: continue
                    processed.add(tag)
                    if tag in prior:
                        old=prior[tag]
                        result["files"].append({"file":f,"status":"ALREADY_VERIFIED_IN_RUN","bytes":old["bytes"],"sha256":old["sha256"],"parts":old["parts"]})
                        continue
                    try:
                        data,receipt=stash(g,root,source,f)
                        result["files"].append({"file":f,"status":data["status"],"bytes":data["bytes"],"sha256":data["sha256"],"parts":data["parts"],"receipt_id":receipt["id"]})
                        print(source,tag,"RAW_STAGED_VERIFIED",data["bytes"],flush=True)
                    except Exception as e:
                        result["files"].append({"file":f,"status":"FAILED","error":err(e)})
                        print(source,tag,"FAILED",err(e),flush=True)
                ok=sum(f["status"] in ("RAW_STAGED_VERIFIED","ALREADY_VERIFIED_IN_RUN") for f in result["files"])
                result["status"]="RAW_STAGED_VERIFIED" if ok==len(result["files"]) and (not any(i.get("error",{}).get("type")!="Blocked" for i in issues) or not (task.get("multi_hf") or task["kind"]=="hf_org")) else "PARTIAL_OR_FAILED" if ok else "FAILED"
        except Blocked as e:
            result["status"]="BLOCKED_OR_NO_ELIGIBLE_DATA"; result["issues"].append(err(e))
        except Exception as e:
            result["issues"].append(err(e))
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT","1")
        r=save_json(g,root,"rolling_"+source+"_attempt_"+attempt+"_phase_"+str(phase)+".json",result)
        print(source,result["status"],"files",len(result["files"]),"receipt",r["id"],flush=True)
        if result["status"] in ("FAILED","PARTIAL_OR_FAILED"): raise SystemExit(2)

def finish():
    read_start(); runtime(); d=BacktestDrive(); g=gate()
    folder=own_folder(d)
    if not folder: raise RuntimeError("No durable run staging folder")
    expected=assigned(); files=list(d.list(folder)); previous=[]; results=[]
    if resume_id(): previous=prior_folders(d)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for t in expected:
            prefix="rolling_"+t["id"]+"_attempt_"
            r,m=source_receipt(d,files,t["id"],root)
            if r is None and previous: r,m=prior_source_receipt(d,t["id"],root)
            if r is None:
                results.append({"source_id":t["id"],"status":"MISSING_WORKER_RECEIPT","master_integration":"NOT_RUN"}); continue
            try:
                if r.get("source_id")!=t["id"] or r.get("account")!=t["account"] or r.get("queue_id")!=QUEUE["queue_id"]:
                    raise RuntimeError("Source receipt identity mismatch")
                valid=0; total=0; size=0
                for f in r["files"]:
                    total+=1
                    if f["status"] in ("RAW_STAGED_VERIFIED","ALREADY_VERIFIED_IN_RUN"):
                        if all(verify_part(d,p) for p in f["parts"]):valid+=1;size+=f["bytes"]
                        else:r["status"]="OUTPUT_VERIFICATION_FAILED"
                results.append({"source_id":t["id"],"status":r["status"],"receipt_id":m["id"],"verified_files":valid,"total_files":total,"verified_bytes":size,"master_integration":"NOT_RUN","issues":r.get("issues",[])})
            except Exception as e:
                results.append({"source_id":t["id"],"status":"RECEIPT_VALIDATION_FAILED","receipt_id":m["id"],"error":err(e),"master_integration":"NOT_RUN"})
        from collections import Counter
        summary={"queue_id":QUEUE["queue_id"],"account":os.environ["GITHUB_REPOSITORY"],"run_id":os.environ["GITHUB_RUN_ID"],"counts":dict(Counter(r["status"] for r in results)),"assigned_count":len(expected),"register_delta":results,"meaning":"All assigned scopes accounted; raw staging only. Merge the per-source receipt statuses into the one source register. No master additions claimed."}
        receipt=save_json(g,root,"rolling_summary_attempt_"+os.environ.get("GITHUB_RUN_ATTEMPT","1")+".json",summary)
        print("SOURCE QUEUE COMPLETE",summary["counts"],"summary",receipt["id"],flush=True)
        if any(r["status"] in ("MISSING_WORKER_RECEIPT","RECEIPT_VALIDATION_FAILED","OUTPUT_VERIFICATION_FAILED","FAILED","PARTIAL_OR_FAILED") for r in results): raise SystemExit(2)

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("command",choices=("plan","worker","finish","validate","retry-plan")); p.add_argument("--source"); p.add_argument("--phase",type=int,default=1)
    a=p.parse_args()
    if a.command=="validate": print("VALIDATED",len(validate_queue()),"unique assignments,",len(QUEUE["excluded"]),"other register entries accounted")
    elif a.command=="plan": plan()
    elif a.command=="worker": worker(a.source,a.phase)
    elif a.command=="retry-plan": retry_plan()
    else: finish()
