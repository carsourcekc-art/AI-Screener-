import json, os, time, urllib.request, urllib.error
from pathlib import Path
out=Path("outputs/sec-contact-check");out.mkdir(parents=True,exist_ok=True)
identity="AI-Screener/1.0 "+os.environ["SEC_CONTACT_EMAIL"]
report={"requests":[], "identity_has_contact":True}
submission=None
urls=[("submissions","https://data.sec.gov/submissions/CIK0001693256.json"),("companyfacts","https://data.sec.gov/api/xbrl/companyfacts/CIK0001693256.json")]
for name,url in urls:
    req=urllib.request.Request(url,headers={"User-Agent":identity,"Accept":"application/json"})
    item={"endpoint":name,"url":url}
    try:
        with urllib.request.urlopen(req,timeout=10) as response:
            data=json.load(response); item["http_status"]=response.status
        item["valid_issuer"]=str(data.get("cik","")).lstrip("0")=="1693256"
        if name=="submissions":
            submission=data
        (out/(name+".json")).write_text(json.dumps(data))
    except urllib.error.HTTPError as exc:
        item["http_status"]=exc.code
    except Exception as exc:
        item["error"]=type(exc).__name__
    report["requests"].append(item);time.sleep(.3)
if submission:
    r=submission.get("filings",{}).get("recent",{})
    chosen=next((i for i,f in enumerate(r.get("form",[])) if f in ["10-Q","10-K"]),None)
    if chosen is not None:
        accession=r["accessionNumber"][chosen].replace("-","")
        url="https://www.sec.gov/Archives/edgar/data/1693256/"+accession+"/"+r["primaryDocument"][chosen]
        item={"endpoint":"filing","url":url}
        try:
            req=urllib.request.Request(url,headers={"User-Agent":identity})
            with urllib.request.urlopen(req,timeout=10) as response:
                raw=response.read();item["http_status"]=response.status
            (out/"filing.html").write_bytes(raw)
        except urllib.error.HTTPError as exc:
            item["http_status"]=exc.code
        except Exception as exc:
            item["error"]=type(exc).__name__
        report["requests"].append(item)
report["status"]="ACCESS_OK" if len(report["requests"])==3 and all(x.get("http_status")==200 for x in report["requests"]) else "ACCESS_BLOCKED_OR_PARTIAL"
(out/"report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
