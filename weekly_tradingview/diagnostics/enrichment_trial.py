"""One read-only candidate test; no publication, Drive, or release writes."""
import argparse,csv,io,json,os,re,subprocess,sys,time,tempfile
from collections import Counter
from datetime import date,datetime,timedelta,timezone,time as clock
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError

from enrichment import (CT, get, error, fill_recovery, run_isolated, unique_symbols,
                        merge_fundamentals, FINRA_FIELDS, VERIFIED_FIELDS)
from catalysts import archive_news
from sec_access import SecBudget
import source

DAY=date(2026,12,31)
NOW=datetime.now(timezone.utc)
CUTOFF=min(NOW,datetime.combine(DAY+timedelta(days=1),clock(0),CT))
REPO="carsourcekc-art/AI-Screener-"
OUT=None

def report(name,info):
    print("BATCH_RESULT "+json.dumps({"source":name,**info},default=str,separators=(",",":")),flush=True)
    return info

def baseline():
    rows={}
    for group in ("Nano_Mid","Large_Mega"):
        filename=f"TradingView_{DAY}_{group}.csv"
        dest=OUT/filename
        subprocess.run(["gh","release","download","daily-csv-"+str(DAY)[:7],"--repo",REPO,
                        "--pattern",filename,"--output",str(dest)],check=True,timeout=50)
        with dest.open(encoding="utf-8-sig",newline="") as f:
            r=csv.DictReader(f)
            assert len(r.fieldnames)==193
            for row in r:
                assert row["trade_date"]==str(DAY) and row["security_id"] not in rows
                rows[row["security_id"]]=row
        dest.unlink()
    return rows

def stock_sample(rows,shard):
    # Exact same sample for comparison across the source types, balanced across cap bands.
    picks=[]
    for t in ("AAPL","NVDA","TSLA","MRNA","RXRX","SOUN","IONQ","BBAI"):
        picks.extend(s for s,r in rows.items() if r["ticker"]==t)
    for group in ("Nano","Micro","Small","Mid","Large","Mega"):
        picks.extend(sorted(s for s,r in rows.items() if r.get("market_cap_category")==group and s not in picks)[:7])
    picks=list(dict.fromkeys(picks))
    return {s:rows[s] for s in picks[shard::2]}

def quotes_and_news(rows,shard):
    # Separate hosted runners, independent tickers. Preserve aggregate provider
    # pacing; never use a second runner as a retry for denial or throttling.
    sub={s:rows[s] for s in sorted(rows)[shard::2]}
    base={s:{} for s in sub}
    # Probe the normal combined collection for a few live rows, then recovery.
    sample=stock_sample(rows,shard); syms=list(sample)
    before={}
    try:
        before=source.checked_scan(list(dict.fromkeys([*source.FIELDS,*source.DISCOVERY_COLUMNS])),syms[:6])
        report("TradingView normal combined query",{"shard":shard,"rows":len(before),
               "populated":{f:sum(r.get(f) not in (None,"") for r in before.values()) for f in VERIFIED_FIELDS}})
    except Exception as exc:report("TradingView normal combined query",{"shard":shard,**error(exc)})
    last=0
    def pace_scan(fields,symbols):
        nonlocal last
        time.sleep(max(0,1.65-(time.monotonic()-last)));last=time.monotonic()
        return source.checked_scan(fields,symbols)
    t=time.monotonic()
    info=fill_recovery(base,pace_scan)
    report("TradingView missing-field recovery",{"shard":shard,"universe":len(sub),"seconds":round(time.monotonic()-t,2),**info,
            "live_observation":NOW.isoformat(),"not_historical_replay":True})
    # These actual headline probes share the normal aggregate request rate.
    source.NEWS_INTERVAL=1.6;source.NEWS_MAX_INTERVAL=5;source.NEWS_BUDGET=150
    # 429/403 are not retried using other IPs; each shard retains its own outcome.
    source.NEWS_MAX_RETRIES=0
    t=time.monotonic();news={}
    blocked=source.collect_news(syms,news,lambda *_:None,trading_day=DAY)
    tv=[a for data in news.values() for a in data["articles"]]
    report("TradingView headline sample",{"shard":shard,"sample":len(syms),"records":len(tv),"tickers":len({a["symbol"] for a in tv}),
           "statuses":dict(Counter(d["status"] for d in news.values())),"blocked":blocked,"seconds":round(time.monotonic()-t,2)})
    # Compare two parallel shards at half the single-client request rate.
    extra,stat=run_isolated("tickertick",sample,DAY,CUTOFF,180,seconds=150,interval=14.5,pages=4)
    added=archive_news(tv,extra)[len(tv):]
    report("TickerTick sample",{"shard":shard,"sample":len(sample),**stat,"unmatched_retained":len(added),
        "additional_tickers":len({a["symbol"] for a in added}-{a["symbol"] for a in tv}),
        "complete_metadata":sum(all(a.get(f) for f in ("title","url","publisher","published")) for a in added)})
    (OUT/"field_counts.json").write_text(json.dumps(info))
    (OUT/"news_counts.json").write_text(json.dumps({"tv":len(tv),"tickertick":stat,"additions":len(added)}))

def run(name,fn):
    t=time.monotonic()
    try:res=fn()
    except Exception as exc:res=error(exc)
    return report(name, {**res,"seconds":round(time.monotonic()-t,2)})

def mapping_stats(data,symbols):
    """Count explicit ticker and event date evidence only; never infer publisher timestamps."""
    out=Counter();matches=set();examples=[]
    def walk(item):
        if isinstance(item,list):
            for z in item:walk(z)
        elif isinstance(item,dict):
            keys={k.lower().replace("_",""):k for k in item}
            candidates=[]
            for k in ("ticker","symbol","stockticker","tickers","symbols"):
                v=item.get(keys.get(k,""))
                if isinstance(v,str):candidates.append(v)
                elif isinstance(v,list):candidates.extend(x for x in v if isinstance(x,str))
            tick=set(x.upper() for x in candidates)&set(symbols)
            if tick:
                out["ticker_mapped_rows"]+=1;matches.update(tick)
                datefields=[k for k in ("filedat","publishedat","publisheddate","announcedat","updatedat","postedat","lastupdatepostdate") if k in keys]
                if datefields:
                    out["dated_rows"]+=1
                    if any(str(item[keys[k]])[:10]==str(DAY) for k in datefields):
                        out["same_day_candidates"]+=1
                if any("nct" in str(k).lower() for k in item):out["trial_id_rows"]+=1
                if any("url" in str(k).lower() or "link" in str(k).lower() for k in item):out["url_rows"]+=1
                if len(examples)<2:examples.append(sorted(item.keys())[:30])
            for value in item.values():
                if isinstance(value,(list,dict)):walk(value)
    walk(data)
    return {"matched_tickers":len(matches),"ticker_mapped_rows":out["ticker_mapped_rows"],
            "dated_rows":out["dated_rows"],"same_day_candidates":out["same_day_candidates"],
            "trial_id_rows":out["trial_id_rows"],"url_rows":out["url_rows"],"row_keys":examples}

def edge(symbols):
    base="https://raw.githubusercontent.com/catalystedgepro-wq/sec-catalyst-data/main/data/"
    data=list(csv.DictReader(io.StringIO(get(base+"convergence_alerts.csv").decode("utf-8-sig"))))
    stats=mapping_stats(data,symbols)
    return {"status":"ok" if data else "empty","rows":len(data),"columns":list(data[0]) if data else [],
            **stats,"note":"Free published picks only; not evidence of full-market filing access. No scores imported."}

def bio(symbols):
    d=json.loads(get("https://bcf-mcp.lively-recipe-5a12.workers.dev/calendar.json",max_bytes=20_000_000))
    return {"status":"ok","top_keys":list(d)[:25] if isinstance(d,dict) else [],
            **mapping_stats(d,symbols),"note":"Future date alone not same-day announcement; no fields populated without verified posting/change."}

def pdufa(symbols):
    data=json.loads(get("https://raw.githubusercontent.com/Nidhi-bhai/pdufa-calendar/main/data/upcoming.json"))
    stats=mapping_stats(data,symbols)
    dates=[str(r.get("filedAt",""))[:10] for r in data if isinstance(r,dict) and r.get("filedAt")]
    future=[r for r in data if isinstance(r,dict) and str(r.get("pdufaDate",""))>=str(DAY)]
    return {"status":"ok","rows":len(data),"future":len(future),"latest_filing":max(dates,default=None),**stats,
            "note":"PDUFA is regulatory, not trial completion. Do not map regulatory target dates into trial fields."}

def vision(symbols):
    # Official public MCP: initialize, inspect schema, make one read-only call.
    url="https://visionboardfinance.com/mcp/public";session=None
    def rpc(method,params,rid=None):
        nonlocal session
        message={"jsonrpc":"2.0","method":method,"params":params}
        if rid is not None:message["id"]=rid
        headers={"Accept":"application/json, text/event-stream","Content-Type":"application/json"}
        if session:headers["Mcp-Session-Id"]=session
        with urlopen(Request(url,json.dumps(message).encode(),headers=headers),timeout=12) as r:
            session=r.headers.get("Mcp-Session-Id",session);body=r.read(4_000_001).decode()
        if len(body)>4_000_000:raise ValueError("MCP response too large")
        if not body.strip():return {}
        if body.lstrip().startswith("{"):return json.loads(body)
        for line in body.splitlines():
            if line.startswith("data:"):
                data=json.loads(line[5:].strip())
                if "result" in data or "error" in data:return data
        raise ValueError("No MCP result")
    init=rpc("initialize",{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"TradingView A isolated probe","version":"1"}},1)
    if "error" in init:return {"status":"error","stage":"initialize","code":init["error"].get("code")}
    rpc("notifications/initialized",{})
    info=rpc("tools/list",{},2);tools=info.get("result",{}).get("tools",[])
    tool=next((t for t in tools if t.get("name")=="biotech_catalysts"),None)
    if not tool:return {"status":"missing_tool","tools":[t.get("name") for t in tools]}
    schema=tool.get("inputSchema",{});props=schema.get("properties",{});args={}
    for k in schema.get("required",[]):
        prop=props.get(k,{})
        if k in ("ticker","symbol"):args[k]="MRNA"
        elif k in ("limit","max_results"):args[k]=10
        elif "default" in prop:args[k]=prop["default"]
        elif prop.get("enum"):args[k]=prop["enum"][0]
        else:return {"status":"schema_needs_review","required":schema.get("required"),"properties":list(props)}
    for k in ("limit","max_results"):
        if k in props:args[k]=min(10,props[k].get("maximum",10))
    for k in ("ticker","symbol"):
        if k in props:args[k]="MRNA"
    result=rpc("tools/call",{"name":"biotech_catalysts","arguments":args},3)
    if "error" in result or result.get("result",{}).get("isError"):return {"status":"tool_error","properties":list(props)}
    value=result.get("result",{});data=value.get("structuredContent",value)
    # MCP text may encode JSON, parse it rather than using text as ticker evidence.
    if isinstance(value.get("content"),list):
        for c in value["content"]:
            try:
                if c.get("type")=="text": data=json.loads(c["text"]);break
            except (ValueError,KeyError):pass
    return {"status":"ok","properties":list(props),**mapping_stats(data,symbols)}

def biotechpanda(symbols):
    # Source implementation has a local product/database workflow, not a published
    # bulk dataset. Inspect its actual fetcher and test the underlying documented
    # trial source using its sponsor-query pattern. Do not execute third-party code.
    url="https://raw.githubusercontent.com/geraldfillman/Biotechpanda/main/.agent/skills/clinicaltrials_scraper/scripts/fetch_trials.py"
    code=get(url).decode()
    response=json.loads(get("https://clinicaltrials.gov/api/v2/studies?"+urlencode({"query.spons":"Moderna","pageSize":5})))
    rows=response.get("studies",[])
    return {"status":"reference_only","source_code_access":bool(code),"sample_trials":len(rows),
        "note":"A local database collector, no independently published feed verified; underlying CT.gov query tested, project not installed."}

def quote(symbols):
    d=json.loads(get("https://api.quotelinks.com/v1/news/AAPL"))
    # Provider prohibits redistribution. Only access and schema/count tests retained.
    return {"status":"sample_only","top_fields":list(d)[:25] if isinstance(d,dict) else [],
        "rows":len(d) if isinstance(d,list) else next((len(d[k]) for k in ("articles","news","data","items") if isinstance(d.get(k),list)),0),
        "note":"Personal non-commercial use; no data redistributed or candidate integration."}

def sec(rows,symbols):
    # Current SEC UA repair + official daily/full bulk path assessment.
    client=SecBudget(45);status={};num=0
    try:
        company=client.json("https://www.sec.gov/files/company_tickers.json")
        num=len(company)
        status["company_tickers"]={"status":"ok","rows":num}
    except Exception as exc:status["company_tickers"]=error(exc)
    if not client.stopped:
        try:
            d=client.json("https://data.sec.gov/submissions/CIK0000320193.json")
            status["submissions"]={"status":"ok","forms":len(d.get("filings",{}).get("recent",{}).get("form",[]))}
        except Exception as exc:status["submissions"]=error(exc)
    if not client.stopped:
        try:
            q=(DAY.month-1)//3+1
            data=client.get(f"https://www.sec.gov/Archives/edgar/daily-index/{DAY.year}/QTR{q}/master.{DAY:%Y%m%d}.idx").decode("latin1")
            forms=[line.split("|") for line in data.splitlines() if line.count("|")==4 and line.split("|")[0].isdigit()]
            status["daily_bulk_index"]={"status":"ok","rows":len(forms),"forms":dict(Counter(row[2] for row in forms).most_common(15))}
        except Exception as exc:status["daily_bulk_index"]=error(exc)
    return {"status":"ok" if num else "blocked_or_failed","endpoints":status,"requests":client.stats(),
            "note":"Bulk index is metadata; corporate event detail still requires filing evidence."}

def supplemental(rows):
    symbols=unique_symbols(rows)
    for name,lim in (("finra_interest",150),("finra_volume",60)):
        data,info=run_isolated(name,rows,DAY,CUTOFF,lim)
        report(name,info)
        # Candidate metrics only in ephemeral artifact for verification.
        (OUT/(name+".json")).write_text(json.dumps(info))
    # All evaluation source tasks have real wall-clock timeouts.
    for name, limit in (("SEC repaired identity and bulk",65),("Catalyst Edge free CSV",35),
                 ("BioCatalystFeed calendar",35),("PDUFA Calendar JSON",35),("VisionBoard public MCP",60),
                 ("Biotechpanda evaluation",40),("Quotelinks sample",35),("ClinicalTrials existing collector",65)):
        t=time.monotonic()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);(path/"input.json").write_text(json.dumps({"rows":rows,"name":name}))
            try:
                env={k:v for k,v in os.environ.items() if not k.endswith(("_TOKEN","_KEY","_PASSWORD")) and not k.startswith("ACTIONS_ID_TOKEN")}
                subprocess.run([sys.executable,__file__,"--evaluate",str(path)],timeout=limit,check=True,env=env)
                info=json.loads((path/"result.json").read_text())
            except subprocess.TimeoutExpired:info={"status":"timeout"}
            except Exception as exc:info=error(exc)
        report(name,{**info,"seconds":round(time.monotonic()-t,2)})

def evaluation_child(path):
    data=json.loads((path/"input.json").read_text());rows=data["rows"];symbols=unique_symbols(rows)
    def clinical():
        from daily_events import collect_clinical,Budget,identities
        names,_=identities({s:{"description":r.get("company"),"name":r.get("ticker")} for s,r in rows.items()})
        output=__import__("collections").defaultdict(dict)
        info,complete,uncertain,state=collect_clinical(Budget(35),DAY,names,output,None)
        return {**info,"complete":complete,"event_tickers":len(output),"uncertain_tickers":len(uncertain)}
    funcs={"SEC repaired identity and bulk":lambda:sec(rows,symbols),"Catalyst Edge free CSV":lambda:edge(symbols),
           "BioCatalystFeed calendar":lambda:bio(symbols),"PDUFA Calendar JSON":lambda:pdufa(symbols),
           "VisionBoard public MCP":lambda:vision(symbols),"Biotechpanda evaluation":lambda:biotechpanda(symbols),
           "Quotelinks sample":lambda:quote(symbols),"ClinicalTrials existing collector":clinical}
    try:info=funcs[data["name"]]()
    except Exception as exc:info=error(exc)
    (path/"result.json").write_text(json.dumps(info,default=str))


def main():
    global OUT
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=("shard0","shard1","supplemental"),required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args();OUT=args.out;OUT.mkdir(parents=True,exist_ok=True)
    rows=baseline()
    report("Baseline",{"rows":len(rows),"columns":193,"saved_day":str(DAY),"mode":args.mode,
        "runner":os.environ.get("RUNNER_NAME"),"workflow_job":os.environ.get("GITHUB_JOB")})
    if args.mode=="supplemental":supplemental(rows)
    else:quotes_and_news(rows,int(args.mode[-1]))
    report("Complete",{"mode":args.mode})

if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--evaluate":evaluation_child(Path(sys.argv[2]))
    else:main()
