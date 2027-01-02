"""Private, resumable evidence intake. Source records are NOT screening rows.
Retain metadata and unresolved rows; never infer an issuer or an availability date.
The existing gateway is used unchanged. No original or master is overwritten.
"""
import argparse, collections, datetime as dt, functools, hashlib, json, os, re, tempfile
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem, HfApi
from intake_runner import CFG, DATE, TITLE, TICK, URL, PUB, first, lowered, dictval, symbols, text, gate, send, write_json, hub_info, inventory
from drive_access import BacktestDrive, STAGING
from dateutil.parser import parse

# Explicit publication date aliases for newly verified news datasets.
DATE=DATE+("pub_date","article_date")

ROOT=Path(__file__).resolve().parent
START,END=CFG["window"]
LOW=(dt.date.fromisoformat(START)-dt.timedelta(days=90)).isoformat()
PINS=json.loads((ROOT/"PRESERVE_INPUT.json").read_text())
# Explicit article bodies are not requested; do not remove summaries, titles,
# catalyst details, identifiers, source metadata or any unknown field by length.
BODY={"article_body","full_article","article_text","full_text"}
# For SC454k the prior authorization was news metadata, not its labelled future returns.
PRICE=re.compile(r"(price|return|ohlcv|^open|^close|^high|^low|^volume|^label|^adjclose)",re.I)
DATE_PATTERN=re.compile(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4}|[A-Za-z]{3,}\s+\d{1,2},?\s+\d{4}|\b\d{8}\b")
DERIVED={"behaviors_first_seen","fallback_global_min_midnight"}
SCHEMA=pa.schema([
    ("source",pa.string()),("revision",pa.string()),("source_file",pa.string()),
    ("row_group",pa.int32()),("row_in_group",pa.int64()),
    ("publication_date",pa.string()),("publication_raw",pa.string()),
    ("title",pa.string()),("source_tickers",pa.list_(pa.string())),
    ("url",pa.string()),("publisher",pa.string()),("disposition",pa.string()),
    ("metadata_json",pa.string()),("body_omissions_json",pa.string())
])
@functools.lru_cache(maxsize=65536)
def parse_day(raw):
    if not raw or not DATE_PATTERN.search(raw): return None
    try: return parse(raw,fuzzy=False).date().isoformat()
    except (ValueError,OverflowError,TypeError): return None

def json_default(v):
    if isinstance(v,(dt.datetime,dt.date,dt.time)): return v.isoformat()
    if isinstance(v,bytes): return {"__base64__":__import__("base64").b64encode(v).decode("ascii")}
    return str(v)

def classify(raw):
    row=lowered(raw); extra=dictval(row.get("extra_fields"))
    value=first(row,DATE)
    if value is None: value=first(extra,DATE)
    day=parse_day(str(value)) if value is not None else None
    # Check alternative explicit availability fields too; conflicting dates
    # are preserved, never silently classified as outside the window.
    alternatives={parse_day(str(v)) for data in (row,extra) for k in DATE for v in [data.get(k)] if v is not None}
    alternatives.discard(None)
    if extra.get("date_source") in DERIVED or row.get("date_source") in DERIVED: status="unconfirmed_availability"
    elif not day: status="missing_or_invalid_availability"
    elif len(alternatives)>1: status="conflicting_availability"
    elif day<LOW or day>END: status="outside_requested_window"
    elif day<START: status="prewindow_lookback"
    else: status="within_window"
    return row,extra,value,day,status

def record(raw,task,group,offset):
    row,extra,value,day,status=classify(raw)
    title=text(first(row,TITLE) or first(extra,TITLE))
    omitted={}
    # Retain source-supplied title; for documented headline/text formats only,
    # split a title+body record. Unknown text remains evidence, not a title.
    data=dict(raw)
    kind=text(first(extra,("text_type",)) or row.get("text_type")).lower()
    body=text(row.get("text"))
    if not title:
        if kind in {"headline","title","headline_only","title_only"}: title=body
        elif kind.startswith(("title+","headline+","title_","headline_")) and "\n\n" in body:
            title=body.split("\n\n",1)[0].strip()
    for key,val in list(data.items()):
        if key.lower()=="text" and isinstance(val,str):
            if kind.startswith(("title+","headline+","title_","headline_")) and "\n\n" in val:
                head,rest=val.split("\n\n",1); data[key]=head
                omitted[key]={"reason":"explicit_title_plus_body","body_chars":len(rest),"body_sha256":hashlib.sha256(rest.encode()).hexdigest()}
            elif kind in {"article","article_body","full_text","body","article_only","full_article"}:
                omitted[key]={"reason":"explicit_article_body","body_chars":len(val),"body_sha256":hashlib.sha256(val.encode()).hexdigest()}
                del data[key]
    ticks=set()
    for k in TICK:
        ticks.update(symbols(row.get(k)));ticks.update(symbols(extra.get(k)))
    if status=="within_window":
        if not title: status="missing_title_preserved"
        elif not ticks: status="missing_ticker_preserved"
        else: status="issuer_validation_required"
    return {"source":task["source"],"revision":task["rev"],"source_file":task["file"],
            "row_group":group,"row_in_group":offset,"publication_date":day,
            "publication_raw":str(value) if value is not None else None,"title":title or None,
            "source_tickers":sorted(ticks),"url":text(first(row,URL) or first(extra,URL)) or None,
            "publisher":text(first(row,PUB) or first(extra,PUB)) or None,"disposition":status,
            "metadata_json":json.dumps(data,default=json_default,ensure_ascii=False,separators=(",",":")),
            "body_omissions_json":json.dumps(omitted,sort_keys=True)}

def label(task):
    return "preserve_"+task["source"]+"_"+hashlib.sha256((task["rev"]+"/"+task["file"]).encode()).hexdigest()[:24]

def save_file(g,p):
    """Transfer large outputs in verified intact ZIP envelopes with byte-exact reassembly."""
    import zipfile
    size=p.stat().st_size; full=hashlib.file_digest(p.open("rb"),"sha256").hexdigest()
    if size<=64*1024*1024: return {"size":size,"sha":full,"parts":[send(g,p)]}
    parts=[]; original_bytes=0
    with p.open("rb") as f:
        i=0
        while chunk:=f.read(64*1024*1024):
            i+=1; member=f"{p.name}.part{i:03d}"; child=p.with_name(member+".zip")
            with zipfile.ZipFile(child,"w",zipfile.ZIP_STORED,allowZip64=True) as archive:
                archive.writestr(member,chunk)
            with zipfile.ZipFile(child) as archive:
                if archive.testzip() is not None or archive.namelist()!=[member]:
                    raise RuntimeError("Split ZIP CRC or member validation failed")
            item=send(g,child); item.update({"member":member,"member_size":len(chunk),"member_sha":hashlib.sha256(chunk).hexdigest(),"sequence":i})
            parts.append(item); original_bytes+=len(chunk); child.unlink()
    if original_bytes!=size: raise RuntimeError("Split length mismatch")
    return {"size":size,"sha":full,"parts":parts,"format":"ordered_zip_byte_parts_v1"}

def plan():
    marker=json.loads((ROOT/"START.json").read_text())
    g=gate()
    if not g.control("probe").get("verified"): raise RuntimeError("Drive probe failed")
    tasks=[]; errors=[]; selected=set(marker.get("source_ids") or [])
    if not selected: raise RuntimeError("Explicit source_ids required")
    known={s["id"]:s for s in CFG["sources"]}
    if selected-set(known): raise RuntimeError("Unknown source id")
    if marker.get("mode")=="preserve":
        for s in PINS["sources"]:
            if s["id"] not in selected: continue
            for f in s["files"]:
                tasks.append({"source":s["id"],"repo":s["repo"],"rev":s["revision"],
                              "file":f["file"],"expected":f["expected_rows"]})
        if {t["source"] for t in tasks}!=selected: raise RuntimeError("Missing pinned scope")
    else:
        # Future normal intake uses preservation, not the old lossy projection.
        for sid in sorted(selected):
            s=known[sid]
            if s["kind"]!="parquet":
                errors.append({"source":sid,"reason":"Needs full original-format parser; lossy legacy adapter disabled"})
                continue
            try:
                rev,files=inventory(s)
                if not files: raise RuntimeError("No files")
                for name,_ in files: tasks.append({"source":sid,"repo":s["repo"],"rev":rev,"file":name,"expected":None})
            except Exception as e:
                errors.append({"source":sid,"reason":type(e).__name__})
    tasks.sort(key=lambda x:(x["source"],x["file"]))
    if len({(t["source"],t["rev"],t["file"]) for t in tasks})!=len(tasks): raise RuntimeError("Duplicate input shard")
    # At most 200 matrix entries; groups continue after individual failures.
    n=min(200,len(tasks))
    batches=[{"source":"preservation","index":i,"part":0,"tasks":tasks[i::n]} for i in range(n)]
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/("preservation_plan_attempt_"+os.environ.get("GITHUB_RUN_ATTEMPT","1")+".json")
        write_json(path,{"scope":"evidence_only_not_master","window":[START,END],"lookback_start":LOW,
                         "tasks":tasks,"inventory_errors":errors})
        send(g,path)
    if not tasks: raise RuntimeError("No accessible source files")
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        f.write("matrix="+json.dumps({"include":batches},separators=(",",":"))+"\n")
    print("Planned",len(tasks),"files in",n,"independent groups",flush=True)

def process(task):
    g=gate()
    if not g.control("probe").get("verified"): raise RuntimeError("Drive probe failed")
    tag=label(task)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);p=root/(tag+".parquet")
        receipt=root/(tag+"_attempt_"+os.environ.get("GITHUB_RUN_ATTEMPT","1")+".json")
        report={"task":task,"kind":"source_evidence_not_screening","status":"FAILED","counts":{}}
        counts=collections.Counter(); fields=collections.Counter(); months=collections.Counter()
        err=False
        try:
            fs=HfFileSystem(token=os.environ.get("HF_TOKEN") or None)
            uri=f"datasets/{task['repo']}@{task['rev']}/{task['file']}"
            with fs.open(uri,"rb",block_size=8*1024*1024) as stream:
                pf=pq.ParquetFile(stream); names=pf.schema_arrow.names
                if len(names)!=len(set(names)): raise RuntimeError("Duplicate source columns")
                expected=pf.metadata.num_rows
                if task["expected"] is not None and expected!=task["expected"]: raise RuntimeError("Pinned row count changed")
                skip={}
                for name in names:
                    k=name.lower()
                    if k in BODY or (task["source"]=="sc454k" and k=="article"): skip[name]="explicit_long_article_body"
                    elif task["source"]=="sc454k" and PRICE.search(k) and k not in TITLE+DATE+TICK+URL+PUB:
                        skip[name]="SC454k_forward_price_scope_not_authorized"
                kept=[n for n in names if n not in skip]
                report.update({"expected_rows":expected,"source_columns":[{"name":x.name,"type":str(x.type)} for x in pf.schema_arrow],
                               "columns_read":kept,"columns_not_read":skip})
                # Column-selective first pass allows old out-of-window row groups
                # to be accounted for without downloading all article text.
                date_cols=[n for n in kept if n.lower() in DATE+("extra_fields","date_source")]
                with pq.ParquetWriter(p,SCHEMA,compression="zstd") as writer:
                    for group in range(pf.num_row_groups):
                        nr=pf.metadata.row_group(group).num_rows
                        if date_cols:
                            order=pf.read_row_group(group,columns=date_cols).to_pylist()
                            if len(order)!=nr: raise RuntimeError("Date scan row count mismatch")
                            selected=[classify(row)[4]!="outside_requested_window" for row in order]
                            del order
                        else: selected=[True]*nr
                        if not any(selected):
                            counts["scanned"]+=nr;counts["outside_requested_window"]+=nr;continue
                        offset=0
                        for batch in pf.iter_batches(row_groups=[group],columns=kept,batch_size=4096):
                            buf=[]
                            for row in batch.to_pylist():
                                counts["scanned"]+=1
                                if not selected[offset]:
                                    counts["outside_requested_window"]+=1
                                else:
                                    out=record(row,task,group,offset)
                                    if out["disposition"]=="outside_requested_window":
                                        raise RuntimeError("Date projection differs from complete record")
                                    counts[out["disposition"]]+=1;counts["preserved_rows"]+=1
                                    months[(out["publication_date"] or "unknown")[:7]]+=1
                                    fields.update(k for k,v in row.items() if v is not None)
                                    buf.append(out)
                                offset+=1
                            if buf: writer.write_table(pa.Table.from_pylist(buf,schema=SCHEMA))
                        if offset!=nr: raise RuntimeError("Full row count mismatch")
            if counts["scanned"]!=expected or counts["preserved_rows"]+counts["outside_requested_window"]!=expected:
                raise RuntimeError("Source row conservation failed")
            if pq.ParquetFile(p).metadata.num_rows!=counts["preserved_rows"]: raise RuntimeError("Output row count mismatch")
            if counts["preserved_rows"]: report["output"]=save_file(g,p)
            report["status"]="PRESERVED_EVIDENCE" if counts["preserved_rows"] else "ALL_ROWS_OUTSIDE_REQUESTED_SCOPE"
        except Exception as e:
            err=True
            # Do not log provider signed URLs, credentials or private article content.
            report["error_type"]=type(e).__name__
            report["error_http_status"]=getattr(getattr(e,"response",None),"status_code",None)
            if isinstance(e,RuntimeError) and not str(e).startswith(("http","HTTP")): report["error"]=str(e)[:200]
        report["counts"]=dict(counts);report["metadata_nonnull_counts"]=dict(fields);report["rows_by_month"]=dict(months)
        write_json(receipt,report);saved=send(g,receipt)
        print(tag,report["status"],"scanned",counts["scanned"],"preserved",counts["preserved_rows"],"report",saved["id"],flush=True)
        return not err

def worker(task):
    failed=0
    for item in task["tasks"]:
        try:
            if not process(item): failed+=1
        except Exception as e:
            failed+=1; print(label(item),"receipt/upload failure",type(e).__name__,flush=True)
    if failed: raise SystemExit(2)

def finish():
    d=BacktestDrive();g=gate()
    run="run_"+os.environ["GITHUB_RUN_ID"]
    folders=[x for x in d.list(STAGING) if x.get("name")==run]
    if len(folders)!=1: raise RuntimeError("Missing run folder")
    rows=list(d.list(folders[0]["id"]))
    attempt=os.environ.get("GITHUB_RUN_ATTEMPT","1")
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        def read_json(m):
            q=root/m["name"];d.download(m["id"],q);r=json.loads(q.read_text());q.unlink();return r
        plans=[m for m in rows if m["name"].startswith("preservation_plan_attempt_") and m["name"].endswith(".json")]
        if not plans: raise RuntimeError("Missing durable plan")
        plan=read_json(max(plans,key=lambda m:int(m["name"].split("_")[-1].split(".")[0])))
        receipts={}
        for m in rows:
            if m["name"].startswith("preserve_") and "_attempt_" in m["name"] and m["name"].endswith(".json"):
                r=read_json(m); name=label(r["task"]); a=int(m["name"].split("_")[-1].split(".")[0])
                if name not in receipts or a>receipts[name][0]: receipts[name]=(a,r,m["id"])
        results=[]; totals=collections.Counter()
        for t in plan["tasks"]:
            item=receipts.get(label(t)); r=item[1] if item else {}
            status=r.get("status","MISSING_RECEIPT"); counts=r.get("counts",{})
            if status in {"PRESERVED_EVIDENCE","ALL_ROWS_OUTSIDE_REQUESTED_SCOPE"}:
                if counts.get("scanned",0)!=r.get("expected_rows") or counts.get("scanned",0)!=counts.get("preserved_rows",0)+counts.get("outside_requested_window",0):
                    status="ROW_COUNT_FAILURE"
                elif counts.get("preserved_rows",0)>0:
                    try:
                        for part in r["output"]["parts"]:
                            meta=d.stat(part["id"])
                            if meta.get("sha256Checksum")!=part["sha"] or int(meta["size"])!=part["size"]: raise RuntimeError("Output mismatch")
                    except Exception: status="OUTPUT_VERIFICATION_FAILURE"
            totals[status]+=1
            results.append({"task":t,"status":status,"counts":counts,"receipt_id":item[2] if item else None})
        complete=not plan.get("inventory_errors") and sum(totals[k] for k in ("PRESERVED_EVIDENCE","ALL_ROWS_OUTSIDE_REQUESTED_SCOPE"))==len(plan["tasks"])
        q=root/("preservation_summary_attempt_"+attempt+".json")
        write_json(q,{"status":"EVIDENCE_COMPLETE_NOT_MASTER" if complete else "PARTIAL_OR_FAILED",
                      "totals":dict(totals),"inventory_errors":plan.get("inventory_errors",[]),"files":results})
        send(g,q); print(dict(totals),flush=True)
        if not complete: raise SystemExit(2)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan","worker","finish"]);p.add_argument("--task")
    a=p.parse_args()
    if a.mode=="plan":plan()
    elif a.mode=="worker":worker(json.loads(a.task))
    else:finish()
