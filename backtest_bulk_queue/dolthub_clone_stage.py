"""Recover Dolt earnings through official public CLI when immutable SQL HTTP ref fails.
No credential, artifact quota, trimming or master changes. Full single-branch history
and typed current table exports are staged with reproducible checksums."""
import argparse, hashlib, json, os, pathlib, re, shutil, subprocess, sys, tarfile, tempfile, time, zipfile
import requests
import pyarrow.parquet as pq
ROOT=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/"backtest_intake"))
from intake_runner import gate, send, write_json
from drive_access import BacktestDrive, STAGING
SOURCE="post-no-preference/earnings"
CLI="https://github.com/dolthub/dolt/releases/download/v2.9.1/dolt-linux-amd64.tar.gz"
CLI_SHA="1fec77161092096c88d5e8cc3be777316041c1c45bd9f12df974829cdd64fe73"
EXPECTED={"balance_sheet_assets","balance_sheet_equity","balance_sheet_liabilities","cash_flow_statement","earnings_calendar","eps_estimate","eps_history","income_statement","rank_score","sales_estimate"}
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def command(exe,args,cwd,env):
    p=subprocess.run([str(exe),*args],cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=3600)
    if p.returncode:raise RuntimeError("Dolt command failed: "+args[0]+" "+p.stderr[:200])
    return p.stdout
def sql(exe,db,env,query):
    out=command(exe,["sql","-r","json","-q",query],db,env)
    o=json.loads(out)
    if not isinstance(o.get("rows"),list):raise RuntimeError("Invalid SQL result")
    return o["rows"]
def stage(g,archive):
    if archive.stat().st_size>4_900_000_000:raise RuntimeError("Archive exceeds approved gateway threshold")
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:raise RuntimeError("CRC validation failed")
    v=send(g,archive)
    if v["sha"]!=digest(archive) or v["size"]!=archive.stat().st_size:raise RuntimeError("Drive archive mismatch")
    return v
def dump(root,name,value,g):
    p=root/name;write_json(p,value);return send(g,p)
def fda_xlsx_pilot(root,g):
    # CSV links all returned HTTP 404 in run 52377173180. Test only these
    # three distinct published workbook links, not all 73 again.
    links={
        "2020-05":"https://www.accessdata.fda.gov/drugsatfda_docs/PurpleBook/2020/purplebook-search-may-data-download.xlsx",
        "2023-01":"https://www.accessdata.fda.gov/drugsatfda_docs/PurpleBook/2023/purplebook-search-january-data-download.xlsx",
        "2026-05":"https://www.accessdata.fda.gov/drugsatfda_docs/PurpleBook/2026/purplebook-search-May-data-download.xlsx"
    }
    result=[]
    for month,url in links.items():
        rec={"month":month,"url":url,"status":"FAILED"}
        p=root/("purple_book_"+month+".xlsx");a=root/("purple_book_"+month+".zip")
        try:
            with requests.get(url,stream=True,timeout=(15,60)) as response:
                rec["http_status"]=response.status_code;response.raise_for_status()
                with p.open("wb") as f:
                    for b in response.iter_content(1024*1024):f.write(b)
            with zipfile.ZipFile(p) as z:
                if z.testzip() is not None or "xl/workbook.xml" not in z.namelist():raise RuntimeError("Not a valid XLSX")
                import xml.etree.ElementTree as ET
                stats={}
                for name in z.namelist():
                    if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
                        with z.open(name) as ws:
                            stats[name]=sum(1 for _,e in ET.iterparse(ws,events=("end",)) if e.tag.endswith("}row"))
            rec.update(raw_sha=digest(p),raw_bytes=p.stat().st_size,sheet_rows=stats)
            with zipfile.ZipFile(a,"w",zipfile.ZIP_STORED) as z:z.write(p,p.name)
            rec["output"]=stage(g,a);rec["status"]="STAGED_VERIFIED"
        except Exception as e:rec["error"]=type(e).__name__;rec["detail"]=str(e)[:200]
        finally:p.unlink(missing_ok=True);a.unlink(missing_ok=True)
        result.append(rec);print("FDA XLSX pilot",month,rec["status"],rec.get("http_status"),flush=True)
    dump(root,"purple_book_xlsx_pilot_receipt.json",{"source":"FDA Purple Book","results":result,"scope":"Three independent published workbook links, not full archive coverage"},g)
def plan():
    g=gate()
    with tempfile.TemporaryDirectory() as td:
        if json.loads((ROOT.parent/"backtest_intake/START.json").read_text()).get("fda_xlsx_pilot"):
            try:fda_xlsx_pilot(pathlib.Path(td),g)
            except Exception as e:print("FDA pilot report failure",type(e).__name__,flush=True)
        receipt=dump(pathlib.Path(td),"dolt_clone_plan.json",{"source":SOURCE,"branch":"master","expected_documented_tables":sorted(EXPECTED),"scope":"Full branch history, all database tables; raw staging only","cli_sha256":CLI_SHA},g)
    print("Verified clone plan",receipt["id"],flush=True)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write('matrix={"include":[{"source":"dolthub_clone","index":0,"part":0}]}\n')
def worker():
    g=gate()
    with tempfile.TemporaryDirectory() as td:
        root=pathlib.Path(td);env={k:v for k,v in os.environ.items() if k not in ("HF_TOKEN","GH_TOKEN","GITHUB_TOKEN","DOLT_REMOTE_PASSWORD","DOLT_CREDS")};env["HOME"]=str(root/"home");pathlib.Path(env["HOME"]).mkdir()
        tar=root/"dolt.tar.gz"
        with requests.get(CLI,stream=True,timeout=(25,180)) as r:
            r.raise_for_status()
            with tar.open("wb") as f:
                for b in r.iter_content(1024*1024):f.write(b)
        if digest(tar)!=CLI_SHA:raise RuntimeError("CLI binary digest differs")
        with tarfile.open(tar,"r:gz") as z:
            choices=[m for m in z.getmembers() if m.isfile() and m.name.endswith("/bin/dolt")]
            if len(choices)!=1:raise RuntimeError("Cannot locate unique official Dolt binary")
            exe=root/"dolt"
            with z.extractfile(choices[0]) as src,exe.open("wb") as dst:shutil.copyfileobj(src,dst)
        exe.chmod(0o700);tar.unlink()
        print("Verified Dolt version",command(exe,["version"],root,env).strip(),flush=True)
        db=root/"earnings"
        command(exe,["clone","--single-branch","--branch","master",SOURCE,str(db)],root,env)
        # Record exact tip, history count, all tables, metadata before export.
        revs=sql(exe,db,env,"SELECT commit_hash, date, message FROM dolt_log LIMIT 1")
        rev=revs[0]["commit_hash"]
        if not re.fullmatch("[a-z0-9]{32}",rev):raise RuntimeError("Missing immutable clone commit")
        hist=int(sql(exe,db,env,"SELECT COUNT(*) AS n FROM dolt_log")[0]["n"])
        names=[next(iter(x.values())) for x in sql(exe,db,env,"SHOW TABLES")]
        if not EXPECTED.issubset(names) or any(not re.fullmatch("[A-Za-z0-9_]+",n) for n in names):raise RuntimeError("Missing documented tables or invalid identifiers")
        print("Cloned",len(names),"tables",hist,"history commits",flush=True)
        manifest={"source":SOURCE,"revision":rev,"latest_commit":revs[0],"history_commits":hist,"tables":names,"raw_archives":[],"exports":[],"failures":[],"scope":"Retain full master-branch clone and all table exports; not integrated"}
        # All database files, including version history, retained as intact independent ZIPs.
        files=[p for p in sorted((db/".dolt").rglob("*")) if p.is_file() and not p.is_symlink()]
        if not files:raise RuntimeError("Clone data absent")
        groups=[];batch=[];size=0
        for p in files:
            n=p.stat().st_size
            if batch and size+n>300_000_000:groups.append(batch);batch=[];size=0
            batch.append(p);size+=n
        if batch:groups.append(batch)
        for i,part in enumerate(groups):
            name=f"dolthub_earnings_{rev}_raw_{i:03d}.zip";archive=root/name
            members=[]
            with zipfile.ZipFile(archive,"w",zipfile.ZIP_STORED,allowZip64=True) as z:
                for p in part:
                    rel=p.relative_to(db).as_posix()
                    members.append({"path":rel,"bytes":p.stat().st_size,"sha256":digest(p)})
                    z.write(p,rel)
            v=stage(g,archive);manifest["raw_archives"].append({"output":v,"members":members});archive.unlink()
            dump(root,f"dolt_raw_receipt_{i:03d}.json",{"revision":rev,"part":i,"total_parts":len(groups),"output":v,"members":members},g)
            print("Raw history part",i+1,"of",len(groups),"verified",flush=True)
        dump(root,"dolt_raw_history_manifest.json",manifest,g)
        for n in names:
            fp=root/(n+".parquet");archive=root/f"dolthub_earnings_{rev}_{n}.zip"
            try:
                count=int(sql(exe,db,env,"SELECT COUNT(*) AS n FROM "+n)[0]["n"])
                schema=sql(exe,db,env,"SHOW COLUMNS FROM "+n)
                command(exe,["table","export",n,str(fp)],db,env)
                f=pq.ParquetFile(fp)
                if f.metadata.num_rows!=count or set(f.schema_arrow.names)!={x["Field"] for x in schema}:raise RuntimeError("Parquet rows/columns differ from source")
                rec={"table":n,"rows":count,"sql_schema":schema,"parquet_schema":str(f.schema_arrow),"parquet_sha256":digest(fp),"parquet_bytes":fp.stat().st_size}
                with zipfile.ZipFile(archive,"w",zipfile.ZIP_STORED,allowZip64=True) as z:z.write(fp,fp.name)
                rec["output"]=stage(g,archive);manifest["exports"].append(rec)
                dump(root,"dolt_table_receipt_"+n+".json",rec,g)
                print("Verified export",n,"rows",count,flush=True)
            except Exception as e:
                manifest["failures"].append({"table":n,"error":type(e).__name__,"detail":str(e)[:250]});print("Export failed",n,type(e).__name__,flush=True)
            finally:fp.unlink(missing_ok=True);archive.unlink(missing_ok=True)
        result=dump(root,"dolt_clone_worker_summary.json",manifest,g)
        print("Verified summary",result["id"],"tables",len(manifest["exports"]),"failed",len(manifest["failures"]),flush=True)
        if manifest["failures"]:raise SystemExit(2)
def finish():
    d=BacktestDrive();g=gate()
    folders=[m for m in d.list(STAGING) if m["name"]=="run_"+os.environ["GITHUB_RUN_ID"]]
    if len(folders)!=1:raise RuntimeError("Missing unique run folder")
    files={m["name"]:m for m in d.list(folders[0]["id"])}
    with tempfile.TemporaryDirectory() as td:
        root=pathlib.Path(td)
        def read(name):
            p=root/name;d.download(files[name]["id"],p);return json.loads(p.read_text())
        result=read("dolt_clone_worker_summary.json")
        for x in result["raw_archives"]+result["exports"]:
            o=x["output"];m=d.stat(o["id"])
            if int(m["size"])!=o["size"] or m["sha256Checksum"]!=o["sha"]:raise RuntimeError("Drive verification mismatch")
        result["status"]="STAGED_VERIFIED" if not result["failures"] and len(result["tables"])==len(result["exports"]) else "PARTIAL"
        result["total_export_rows"]=sum(x["rows"] for x in result["exports"])
        saved=dump(root,"dolt_clone_final_summary_attempt_"+os.environ.get("GITHUB_RUN_ATTEMPT","1")+".json",result,g)
        print(result["status"],"tables",len(result["exports"]),"rows",result["total_export_rows"],"summary",saved["id"],flush=True)
        if result["status"]!="STAGED_VERIFIED":raise SystemExit(2)
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("mode",choices=["plan","worker","finish"]);args=ap.parse_args()
    {"plan":plan,"worker":worker,"finish":finish}[args.mode]()
