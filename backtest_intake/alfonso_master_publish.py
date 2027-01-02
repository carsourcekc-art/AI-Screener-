"""Single CarSource master writer. Consumes verified GitHub staging receipts as they arrive.
No local ChatGPT data processing. Uses the approved OIDC gateway's exact-ID transaction.
"""
import argparse,json,os,tempfile,time
from pathlib import Path
import requests
import rolling_queue as rq
from alfonso_master_stage import folder,only,json_file,restore,save
def run_state(run):
    u=f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{run}"
    r=requests.get(u,headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"],"Accept":"application/vnd.github+json"},timeout=60)
    r.raise_for_status();return r.json()["status"]
def get_index(d,id,root):
    p=root/"live_index.json";p.unlink(missing_ok=True);m=d.download(id,p);return m,json.loads(p.read_text())
def publish_one(d,g,root,receipt_meta,receipt):
    m,index=get_index(d,receipt["index_id"],root)
    entry=next(x for x in index["partitions"] if x["id"]==receipt["master_id"])
    q={"masterId":entry["id"],"oldSha":receipt["prior_sha"],"sha":receipt["output"]["sha"],"size":receipt["output"]["size"],"receiptId":receipt_meta["id"],"indexSha":m["sha256Checksum"]}
    # If this exact transaction completed but its run lost the reply, retry commit idempotently.
    if entry["sha"]==q["sha"] and entry.get("alfonso_transaction_receipt_id")==q["receiptId"]:
        return g.control("master_commit",**q)
    if entry["sha"]!=q["oldSha"]:raise RuntimeError("Master changed; rebase required; do not overwrite")
    file=restore(d,receipt["output"],root,"ready_master.parquet")
    try:
        result=g.control("master_begin",**q)
        if not result.get("verified"):g.upload(result["session"],file)
        committed=g.control("master_commit",**q)
        if not committed.get("verified") or committed.get("sha")!=q["sha"] or committed.get("size")!=q["size"] or committed.get("id")!=q["masterId"]:raise RuntimeError("Master commit not verified")
        actual=d.stat(q["masterId"])
        if actual["sha256Checksum"]!=q["sha"] or int(actual["size"])!=q["size"]:raise RuntimeError("Live master SHA/size not verified")
        im,ix=get_index(d,receipt["index_id"],root)
        updated=next(x for x in ix["partitions"] if x["id"]==q["masterId"])
        if updated["sha"]!=q["sha"] or updated.get("alfonso_transaction_receipt_id")!=q["receiptId"]:raise RuntimeError("Master index not verified")
        return committed
    finally:file.unlink(missing_ok=True)
def run(staging_run):
    rq.runtime();d=rq.BacktestDrive();g=rq.gate()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);rf=folder(d,staging_run);plan=json_file(d,only(d.list(rf),"alfonso_master_plan.json"),root/"plan.json")
        expected=[plan["partitions"][n]["partition"] for group in plan["groups"] for n in group["positions"]]
        done=set();results=[]
        while len(done)<len(expected):
            files=list(d.list(rf));byname={x["name"]:x for x in files}
            for name in expected:
                if name in done:continue
                m=byname.get("alfonso_"+name+"_receipt.json")
                if not m:continue
                p=root/"incoming_receipt.json";p.unlink(missing_ok=True);r=json_file(d,m,p);p.unlink()
                if r["partition"]!=name:raise RuntimeError("Receipt partition mismatch")
                if r["status"]=="NO_NEW_ELIGIBLE_EVENTS":
                    done.add(name);results.append({"partition":name,"status":r["status"],"receipt_id":m["id"]});continue
                if r["status"]!="VALIDATED_STAGED":continue
                result=publish_one(d,g,root,m,r)
                save(d,g,root,"published_"+name+".json",{"status":"MASTER_PUBLISHED_VERIFIED","partition":name,"receipt_id":m["id"],"result":result,"new_events":r["validation"]["counts"]["added_events"]})
                done.add(name);results.append({"partition":name,"status":"MASTER_PUBLISHED_VERIFIED","receipt_id":m["id"],"new_events":r["validation"]["counts"]["added_events"]})
                print(name,"MASTER_PUBLISHED_VERIFIED",r["validation"]["counts"]["added_events"],flush=True)
            if len(done)==len(expected):break
            if run_state(staging_run)=="completed":
                for name in expected:
                    if name not in done:results.append({"partition":name,"status":"STAGING_FAILED_OR_UNRESOLVED"})
                break
            time.sleep(60)
        save(d,g,root,"alfonso_master_published_summary.json",{"staging_run":staging_run,"expected":len(expected),"results":results,"unresolved":len(expected)-len(done)})
        print("Master publication completed for",len(done),"of",len(expected),"accounted scope partitions; unresolved are retained",flush=True)
        if len(done)!=len(expected):raise SystemExit(2)
if __name__=="__main__":
    assert os.environ["GITHUB_REPOSITORY"]=="carsourcekc-art/AI-Screener-"
    p=argparse.ArgumentParser();p.add_argument("staging_run",type=int);a=p.parse_args();run(a.staging_run)
