"""Stage the next approved sources (DoltHub earnings and FDA Purple Book).
No master edits or field trimming. Each immutable input/receipt is retained privately.
"""
import argparse, csv, gzip, hashlib, json, os, re, time, zipfile
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urljoin,urlparse
import requests
from openpyxl import load_workbook

OUT=Path("bulk_delivery")
OUT.mkdir(exist_ok=True)
FDA="https://purplebooksearch.fda.gov/downloads"
DOLT="https://www.dolthub.com/api/v1alpha1/post-no-preference/earnings/"
CSV="https://www.dolthub.com/csv/post-no-preference/earnings/"
MONTHS="january february march april may june july august september october november december".split()
WINDOW=[f"{y:04d}-{m:02d}" for y in range(2020,2027) for m in range(1,13) if "2020-05"<=f"{y:04d}-{m:02d}"<="2026-05"]
def write(p,v):
    p.write_text(json.dumps(v,sort_keys=True,indent=2,default=str)+"\n")
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def fetch(url,params=None,stream=False):
    for i in range(3):
        r=requests.get(url,params=params,stream=stream,timeout=(25,180))
        if r.status_code not in (429,502,503,504):r.raise_for_status();return r
        if i==2:r.raise_for_status()
        retry=r.headers.get("Retry-After","")
        try:delay=max(15,int(retry))
        except ValueError:delay=30*(i+1)
        if delay>300:r.raise_for_status()
        r.close();time.sleep(delay)
def query(ref,q):
    r=fetch(DOLT+ref,params={"q":q})
    j=r.json()
    if j.get("query_execution_status")!="Success" or "rows" not in j:raise RuntimeError("Dolt query did not complete")
    return j
class Links(HTMLParser):
    def __init__(self):super().__init__();self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            h=dict(attrs).get("href")
            if h:self.links.append(urljoin(FDA,h))
def fda_inventory(html):
    p=Links();p.feed(html);by={}
    for u in p.links:
        v=urlparse(u);path=v.path.lower()
        if v.scheme!="https" or v.hostname not in ("www.accessdata.fda.gov","accessdata.fda.gov"):continue
        if "purplebook" not in path or not path.endswith((".csv",".xlsx")):continue
        y=re.search(r"/(202[0-6])/",path)
        m=next((i+1 for i,name in enumerate(MONTHS) if name in path),None)
        if y and m:
            key=f"{int(y.group(1)):04d}-{m:02d}"
            if key in WINDOW:
                ext=path.rsplit(".",1)[1];by.setdefault(key,{}).setdefault(ext,[]).append(u)
    return by
def plan():
    jobs=[];blocked=[];evidence={}
    try:
        with fetch(FDA) as r: inv=fda_inventory(r.text)
        evidence["purple_book"]={"source":FDA,"expected_months":WINDOW,"listed":sorted(inv)}
        for m in WINDOW:
            if m not in inv:blocked.append({"source":"fda_purple_book","month":m,"reason":"No recognized official link"});continue
            opts=inv[m]
            urls=list(dict.fromkeys(opts.get("csv",[])+opts.get("xlsx",[])))
            jobs.append({"source":"fda_purple_book","id":m,"urls":urls,"snapshot_month":m})
    except Exception as e:blocked.append({"source":"fda_purple_book","reason":type(e).__name__})
    try:
        r=query("main","SELECT commit_hash FROM dolt_log LIMIT 1")
        commit=r["rows"][0]["commit_hash"]
        if not re.fullmatch("[a-z0-9]{32}",commit):raise RuntimeError("No immutable Dolt revision")
        tables=query(commit,"SHOW TABLES")
        names=[next(iter(i.values())) for i in tables["rows"]]
        if not names or any(not re.fullmatch("[A-Za-z0-9_]+",t) for t in names):raise RuntimeError("Invalid Dolt table inventory")
        evidence["dolthub_earnings"]={"revision":commit,"tables":names,"source":DOLT,"license":"Dataset owner describes database facts as public domain; preserve provenance and terms"}
        for t in names:jobs.append({"source":"dolthub_earnings","id":t,"revision":commit,"urls":[CSV+commit+"/"+t]})
    except Exception as e:blocked.append({"source":"dolthub_earnings","reason":type(e).__name__})
    groups=[]
    # Small independent monthly snapshots in groups of six; Dolt tables separately.
    f=[t for t in jobs if t["source"]=="fda_purple_book"]
    groups.extend(f[i:i+6] for i in range(0,len(f),6))
    groups.extend([t] for t in jobs if t["source"]=="dolthub_earnings")
    write(OUT/"supplemental_plan.json",{"planned":jobs,"blocked":blocked,"evidence":evidence,"scope":"raw preservation; not historically matched or integrated"})
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("matrix="+json.dumps({"include":[{"id":str(i),"tasks":g} for i,g in enumerate(groups)]},separators=(",",":"))+"\n")
    print("Planned sources",len({j["source"] for j in jobs}),"files",len(jobs),"groups",len(groups),"blocked",len(blocked),flush=True)
    if not groups:raise SystemExit(2)
def inspect_csv(p,strict):
    with p.open("rb") as f:
        prefix=f.read(512).lstrip().lower()
    if not prefix or prefix.startswith((b"<html",b"<!doctype",b"{")):raise RuntimeError("Expected CSV, got empty or error response")
    for enc in ("utf-8-sig","cp1252"):
        try:
            with p.open(encoding=enc,newline="") as f:
                rd=csv.reader(f);head=next(rd);count=0;widths={}
                if strict and (not head or len(set(head))!=len(head)):raise RuntimeError("Dolt CSV header invalid")
                for row in rd:
                    count+=1;widths[len(row)]=widths.get(len(row),0)+1
                if strict and any(n!=len(head) for n in widths):raise RuntimeError("Dolt CSV column count mismatch")
                return {"header":head,"rows_after_first_record":count,"row_widths":widths,"encoding":enc}
        except UnicodeDecodeError:continue
    raise RuntimeError("Unrecognized CSV text")
def worker(tasks):
    fail=0
    for t in tasks:
        tag="supp_"+t["source"]+"_"+t["id"]
        result={"source":t,"run_id":os.environ.get("GITHUB_RUN_ID"),"status":"FAILED","attempts":[]}
        for url in t["urls"]:
            suffix=".xlsx" if url.lower().endswith(".xlsx") else ".csv"
            p=OUT/(tag+suffix);gz=None
            try:
                with fetch(url,stream=True) as r:
                    result["response_last_modified"]=r.headers.get("Last-Modified")
                    result["response_etag"]=r.headers.get("ETag")
                    with p.open("wb") as f:
                        for b in r.iter_content(1024*1024):f.write(b)
                if suffix==".xlsx":
                    with zipfile.ZipFile(p) as z:
                        if z.testzip() is not None or "xl/workbook.xml" not in z.namelist():raise RuntimeError("Invalid XLSX")
                    wb=load_workbook(p,read_only=True,data_only=True)
                    try:stats={"sheets":{ws.title:sum(1 for _ in ws.iter_rows(values_only=True)) for ws in wb.worksheets}}
                    finally:wb.close()
                else:stats=inspect_csv(p,t["source"]=="dolthub_earnings")
                if t["source"]=="dolthub_earnings":
                    q=query(t["revision"],"SELECT COUNT(*) AS n FROM "+t["id"])
                    expected=int(q["rows"][0]["n"])
                    if expected!=stats["rows_after_first_record"]:raise RuntimeError("Dolt row count mismatch")
                    stats["expected_rows"]=expected
                rawsha=sha(p);rawsize=p.stat().st_size
                # Reversible compression preserves every original byte and field.
                if suffix==".csv":
                    gz=OUT/(p.name+".gz")
                    with p.open("rb") as src,gzip.open(gz,"wb",compresslevel=3) as dst:
                        while b:=src.read(1024*1024):dst.write(b)
                    with gzip.open(gz,"rb") as f:
                        if hashlib.file_digest(f,"sha256").hexdigest()!=rawsha:raise RuntimeError("Lossless verification mismatch")
                    p.unlink();p=gz
                result.update({"status":"STAGED_ARTIFACT","download_url":url,"original_sha256":rawsha,"original_bytes":rawsize,"output":{"name":p.name,"sha":sha(p),"size":p.stat().st_size},"stats":stats,
                               "availability_note":"Raw original data only; no inferred historical announcement day or issuer mapping."})
                print(t["source"],t["id"],"STAGED_ARTIFACT",flush=True);break
            except Exception as e:
                status=getattr(getattr(e,"response",None),"status_code",None)
                result["attempts"].append({"url":url,"error":type(e).__name__,"http_status":status,"message":str(e)[:200] if isinstance(e,RuntimeError) else ""})
                p.unlink(missing_ok=True)
                if gz:gz.unlink(missing_ok=True)
                if status==429:break
        if result["status"]!="STAGED_ARTIFACT":fail+=1;print(t["source"],t["id"],"FAILED",flush=True)
        write(OUT/(tag+"_receipt.json"),result)
    if fail:raise SystemExit(2)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("mode",choices=["plan","worker"]);a.add_argument("--tasks");x=a.parse_args()
    if x.mode=="plan":plan()
    else:worker(json.loads(x.tasks))
