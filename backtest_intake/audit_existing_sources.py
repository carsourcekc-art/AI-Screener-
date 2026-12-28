"""Check existing V34 source receipts using the existing private Drive gateway.
This is an evidence audit. It does not rerun source downloads or edit a master.
"""
import argparse, json, os, tempfile
from pathlib import Path
from drive_access import BacktestDrive, STAGING
from intake_runner import gate, send, write_json
ROOT=Path(__file__).resolve().parent
CFG=json.loads((ROOT/"EXISTING_SOURCE_AUDIT.json").read_text())

def plan():
    d=BacktestDrive(); gate().control("probe")
    tasks=CFG["tasks"]
    if len(tasks)!=11: raise RuntimeError("Expected 11 source groups")
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"existing_source_audit_plan.json"
        write_json(p,{"purpose":"verify prior source evidence only","master_release":"V34","tasks":tasks})
        send(gate(),p)
    matrix=[{"source":t["id"],"index":i,"part":0,"task":t} for i,t in enumerate(tasks)]
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        f.write("matrix="+json.dumps({"include":matrix},separators=(",",":"))+"\\n")
    print("Queued",len(matrix),"existing source evidence checks")

def worker(task):
    t=task["task"];d=BacktestDrive();g=gate();result={"source":t["id"],"name":t["name"],"recorded_scope":t["recorded"],"status":"EVIDENCE_MISSING"}
    try:
        m=d.stat(t["evidence"])
        result["evidence"]={"id":m["id"],"name":m["name"],"size":int(m.get("size",0))}
        if t["folder"]:
            children=list(d.list(t["evidence"]))
            result["evidence"]["children"]=len(children)
            result["evidence"]["sample_names"]=[x["name"] for x in children[:10]]
            result["status"]="RECEIPT_FOLDER_PRESENT"
        else:
            result["status"]="RECEIPT_FILE_PRESENT"
    except Exception as e:
        result["error_type"]=type(e).__name__
        result["error"]=str(e)[:200]
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/(t["id"]+"_evidence_audit.json")
        write_json(p,result);r=send(g,p)
        print(t["id"],result["status"],r["id"],flush=True)
    if result["status"]=="EVIDENCE_MISSING": raise SystemExit(2)

def finish():
    d=BacktestDrive();g=gate();run="run_"+os.environ["GITHUB_RUN_ID"]
    folders=[x for x in d.list(STAGING) if x["name"]==run]
    if len(folders)!=1:raise RuntimeError("Missing audit folder")
    rows=list(d.list(folders[0]["id"]));results=[];missing=[]
    for t in CFG["tasks"]:
        f=next((x for x in rows if x["name"]==t["id"]+"_evidence_audit.json"),None)
        if not f:missing.append(t["id"]);continue
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/f["name"];d.download(f["id"],p);r=json.loads(p.read_text())
        results.append(r)
        if r["status"]=="EVIDENCE_MISSING":missing.append(t["id"])
    summary={"status":"RECEIPT_CHECK_COMPLETE" if not missing else "PARTIAL","groups":len(results),"missing_evidence":missing,"results":results,
             "meaning":"Confirms prior receipt files/folders exist. It does not prove all records were correctly integrated; any flagged source needs a source-specific, targeted audit."}
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"existing_source_audit_summary.json";write_json(p,summary);send(g,p)
    print(summary["status"],len(results),"groups",len(missing),"missing")
    if missing:raise SystemExit(2)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan","worker","finish"]);p.add_argument("--task")
    a=p.parse_args()
    if a.mode=="plan":plan()
    elif a.mode=="worker":worker(json.loads(a.task))
    else:finish()
