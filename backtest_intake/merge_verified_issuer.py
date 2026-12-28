"""Apply the existing explicit-issuer correction code to pinned master partitions.
Only verified, point-in-time candidate assignments; immutable originals; separately
validated versioned master manifest. Any release after V36 requires a new base.
"""
import argparse, collections, hashlib, json, os, subprocess, sys, tempfile, re
from pathlib import Path
import pyarrow.parquet as pq
from drive_access import BacktestDrive, ROOT as DRIVE_ROOT, STAGING
from intake_runner import gate,send,write_json
ROOT=Path(__file__).resolve().parent
CFG=json.loads((ROOT/"ISSUER_MERGE_INPUT.json").read_text())
SCRIPT=ROOT/"recovered_scripts/news/append_corrected_explicit_issuers.py"
ALLOWED={"candidate_explicit_ticker_and_company_name","candidate_explicit_exchange_ticker_and_historical_CIK"}
def sha(p): return hashlib.file_digest(p.open("rb"),"sha256").hexdigest()
def read(d,id,root,name):
    p=root/name;meta=d.download(id,p);return p,meta
def metadata_json(d,id,root,name):
    p,_=read(d,id,root,name);v=json.loads(p.read_text());p.unlink();return v
def newer_release(d):
    # Do not build against a stale base if Dot has already validated a newer release.
    return [x["name"] for x in d.list(DRIVE_ROOT) if re.search(r"CURRENT_MASTER_V(?:3[7-9]|[4-9]\d|\d{3,})\b",x["name"],re.I)]

def candidates(d,root,pin=None):
    p,m=read(d,CFG["candidate_id"],root,"assignments.parquet")
    if pin and m["sha256Checksum"]!=pin:raise RuntimeError("Assignments changed")
    rows=pq.read_table(p).to_pylist();groups=collections.defaultdict(list);seen=set()
    for r in rows:
        if r["event_id"] in seen or r["attribution_correction"] not in ALLOWED or not r["direct_evidence"]:
            raise RuntimeError("Unqualified or duplicate assignment")
        if not r.get("historical_cik") and not r.get("historical_company"):raise RuntimeError("Missing historical issuer proof")
        if r["pub"]>=r["trade_date"]:raise RuntimeError("Lookahead")
        seen.add(r["event_id"]);groups[r["part_key"]].append(r)
    return p,m,groups

def plan():
    d=BacktestDrive();g=gate()
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);p,m,groups=candidates(d,root)
        base={x["partition"]:x for x in CFG["baseline"]}
        if len(base)!=CFG["expected_partitions"] or sum(x["rows"] for x in base.values())!=CFG["expected_rows"] or set(groups)-set(base):
            raise RuntimeError("Master partition inventory mismatch")
        newer=newer_release(d);tasks=[]
        if not newer:
            for i,k in enumerate(sorted(groups)):
                tasks.append({"source":"verified_issuer","index":i,"part":0,"baseline":base[k],"candidate_sha":m["sha256Checksum"],"assignments":len(groups[k])})
        report={"base":CFG["base_release"],"newer_release":newer,"candidate_sha":m["sha256Checksum"],"tasks":tasks,
                "assignments":sum(map(len,groups.values()))}
        f=root/"issuer_merge_plan.json";write_json(f,report);send(g,f)
        if not tasks:tasks=[{"source":"verified_issuer","index":0,"part":0,"skip":True}]
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("matrix="+json.dumps({"include":tasks},separators=(",",":"))+"\n")
        print("Verified issuer plan",len(groups),"candidate partitions",report["assignments"],"assignments","newer base exists" if newer else "",flush=True)
def verified_receipt(r,task,ids):
    counts=r["counts"];n=task["assignments"]
    if not all(r.get(k) is True for k in ("all_unchanged_fields_equal","all_existing_news_events_preserved","original_nonnull_preserved","actual_key_validation")):
        raise RuntimeError("Original preservation checks failed")
    if r["prior_sha"]!=task["baseline"]["sha"] or r["rows"]!=task["baseline"]["rows"] or r["eligible_unique_target_events"]!=n:
        raise RuntimeError("Master or assignment pin differs")
    checked=sum(counts.get(k,0) for k in ("added_events","duplicate_actual_partition","quarantine_actual_CIK_mismatch","quarantine_actual_company_mismatch","quarantine_no_actual_identity"))
    if checked!=n or len(set(r["added_event_ids"]))!=counts.get("added_events",0) or not set(r["added_event_ids"])<=ids:
        raise RuntimeError("Assignment accounting failed")
def worker(task):
    if task.get("skip"):print("Newer validated master present; no stale-base merge",flush=True);return
    d=BacktestDrive();g=gate();base=task["baseline"];key=base["partition"]
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);p,m,groups=candidates(d,root,task["candidate_sha"]);group=groups[key]
        ids={r["event_id"] for r in group}
        if len(ids)!=task["assignments"]:raise RuntimeError("Unexpected group size")
        # Reuse an already validated partition instead of repeating its merge.
        pilot=CFG["pilot"]
        reused=False
        if key==pilot["partition"]:
            old=metadata_json(d,pilot["receipt_id"],root,"pilot.json")
            verified_receipt(old,task,ids)
            meta=d.stat(pilot["file_id"])
            if meta["sha256Checksum"]!=pilot["sha"] or old["output_sha"]!=pilot["sha"] or int(meta["size"])!=old["output_bytes"]:
                raise RuntimeError("Pilot checksum mismatch")
            r=old;output={"id":pilot["file_id"],"sha":pilot["sha"],"size":old["output_bytes"],"name":meta["name"]};reused=True
        else:
            src,_=read(d,base["id"],root,base["name"])
            if sha(src)!=base["sha"]:raise RuntimeError("Base partition checksum mismatch")
            out=root/(key+"_V36_ISSUER_CORRECTION.parquet")
            subprocess.run([sys.executable,str(SCRIPT),str(src),"--expected-sha",base["sha"],"--dispositions",str(p),"--output",str(out)],check=True)
            r=json.loads((root/(out.stem+"_receipt.json")).read_text())
            verified_receipt(r,task,ids)
            output=send(g,out)
            if output["sha"]!=r["output_sha"] or output["size"]!=r["output_bytes"]:raise RuntimeError("Output receipt mismatch")
        result={"kind":"verified_additive_partition","partition":key,"task":task,"receipt":r,
                "output":output,"reused_verified_pilot":reused}
        q=root/(key+"_issuer_merge_receipt.json");write_json(q,result);send(g,q)
        print(key,"verified additions",r["counts"].get("added_events",0),"reused",reused,flush=True)
def finish():
    d=BacktestDrive();g=gate();name="run_"+os.environ["GITHUB_RUN_ID"]
    folders=[x for x in d.list(STAGING) if x.get("name")==name]
    if len(folders)!=1:raise RuntimeError("Missing private run folder")
    listed={x["name"]:x for x in d.list(folders[0]["id"])}
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);plan=metadata_json(d,listed["issuer_merge_plan.json"]["id"],root,"plan.json")
        if plan["newer_release"]:
            q=root/"issuer_merge_summary.json";write_json(q,{"status":"SKIPPED_NEWER_VALIDATED_BASE","release_markers":plan["newer_release"],"note":"Do not repeat Dot work or merge into an obsolete master."});send(g,q);return
        p,m,groups=candidates(d,root,plan["candidate_sha"])
        results={};missing=[];totals=collections.Counter()
        for task in plan["tasks"]:
            key=task["baseline"]["partition"];receipt=listed.get(key+"_issuer_merge_receipt.json")
            if not receipt:missing.append(key);continue
            x=metadata_json(d,receipt["id"],root,key+".json");r=x["receipt"];o=x["output"]
            verified_receipt(r,task,{z["event_id"] for z in groups[key]})
            meta=d.stat(o["id"])
            if meta["sha256Checksum"]!=o["sha"] or int(meta["size"])!=o["size"]:raise RuntimeError("Partition output not verified")
            results[key]=x;totals.update(r["counts"])
        summary={"status":"PARTIAL" if missing else "VALIDATED_ADDITIVE_MASTER_INDEX",
                 "base":CFG["base_release"],"missing_partitions":missing,"assignments":plan["assignments"],"counts":dict(totals),"patched_partitions":len(results),
                 "note":"Separate versioned manifest references untouched V36 partitions plus validated patched partitions. No current-master pointer or original file changed."}
        if not missing:
            final=[]
            for b in CFG["baseline"]:
                x=results.get(b["partition"])
                final.append({**b,"original_id":b["id"],**(dict(id=x["output"]["id"],name=x["output"]["name"],sha=x["output"]["sha"],size=x["output"]["size"],added_events=x["receipt"]["counts"].get("added_events",0)) if x else {"added_events":0})})
            if len(final)!=78 or sum(x["rows"] for x in final)!=CFG["expected_rows"]:raise RuntimeError("Final master inventory failed")
            q=root/"V36_Verified_Issuer_Correction_Master_Index.json";write_json(q,{"base":CFG["base_release"],"partitions":final,"totals":dict(totals),"status":"VALIDATED_ADDITIVE_MASTER_INDEX"});summary["master_index"]=send(g,q)
        q=root/"issuer_merge_summary.json";write_json(q,summary);send(g,q)
        print(summary["status"],dict(totals),flush=True)
        if missing:raise SystemExit(2)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan","worker","finish"]);p.add_argument("--task");a=p.parse_args()
    if a.mode=="plan":plan()
    elif a.mode=="worker":worker(json.loads(a.task))
    else:finish()
