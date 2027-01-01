"""Read-only source diagnostic for TradingView A. No production writes or credentials."""
import argparse, csv, io, json, os, re, subprocess, time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, urlunsplit, urljoin
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
from wire_probe import Client, collect_bulk

CT = ZoneInfo("America/Chicago")
NY = ZoneInfo("America/New_York")
UTC = timezone.utc
AGENT = "TradingView-A-source-diagnostic/1.0 (+https://github.com/carsourcekc-art/AI-Screener-)"
REPORT = []
NEWS = defaultdict(list)
HOST_STOP = set()
REQUESTS = Counter()
TICKERS = {}
SAVED = {}
DATE = None
START = END = None
OUT = None

def present(v):
    return v is not None and str(v).strip() not in {"", "-", "N/A", "null", "None", "nan"}

def request(url, data=None, headers=None, method=None, max_bytes=12_000_000):
    host = urlsplit(url).hostname
    if host in HOST_STOP:
        raise RuntimeError("Stopped after provider denial or rate limit")
    request_headers = {"User-Agent":AGENT, "Accept":"*/*", **(headers or {})}
    payload = json.dumps(data).encode() if data is not None else None
    if payload is not None:
        request_headers["Content-Type"] = "application/json"
    REQUESTS[host] += 1
    try:
        with urlopen(Request(url, data=payload, headers=request_headers, method=method), timeout=16) as resp:
            body = resp.read(max_bytes+1)
            if len(body) > max_bytes:
                raise ValueError("Response exceeds diagnostic size cap")
            return resp.status, body, dict(resp.headers)
    except HTTPError as exc:
        if exc.code in {401,403,429}:
            HOST_STOP.add(host)
        raise

def jget(url, data=None, headers=None):
    code, body, _ = request(url, data, headers)
    return code, json.loads(body)

def record(name, fn):
    t = time.monotonic()
    before = sum(REQUESTS.values())
    try:
        result = fn() or {}
        row = {"source":name, "status":"ok", **result}
    except HTTPError as exc:
        row = {"source":name, "status":"http_error", "http_status":exc.code,
               "retry_after":exc.headers.get("Retry-After") if exc.headers else None}
    except Exception as exc:
        row = {"source":name, "status":"error", "error_type":type(exc).__name__,
               "error":str(exc)[:180]}
    row["seconds"] = round(time.monotonic()-t,2)
    row["requests"] = row.get("requests",sum(REQUESTS.values())-before)
    REPORT.append(row)
    print("DIAGNOSTIC "+json.dumps(row,ensure_ascii=False,default=str),flush=True)
    return row

def baseline():
    global TICKERS, SAVED
    repo = "carsourcekc-art/AI-Screener-"
    month = str(DATE)[:7]
    rows = []; fields = None; groups = {}
    for group in ("Nano_Mid","Large_Mega","Unresolved"):
        name = f"TradingView_{DATE}_{group}.csv"
        dest = OUT / name
        run = subprocess.run(["gh","release","download","daily-csv-"+month,"--repo",repo,
                              "--pattern",name,"--output",str(dest)],capture_output=True,text=True,timeout=50)
        if run.returncode:
            if group=="Unresolved":
                continue
            raise RuntimeError("Required saved CSV not available: "+group)
        with dest.open(encoding="utf-8-sig",newline="") as f:
            reader=csv.DictReader(f)
            if fields is None: fields=reader.fieldnames
            if fields!=reader.fieldnames: raise ValueError("Saved CSV schema mismatch")
            group_rows=list(reader)
        if any(x.get("trade_date")!=str(DATE) or x.get("snapshot_id")!=str(DATE) for x in group_rows):
            raise ValueError("Saved CSV trading date mismatch")
        groups[group]=len(group_rows)
        rows.extend(group_rows)
        dest.unlink()
    if not rows or len({r["security_id"] for r in rows})!=len(rows):
        raise ValueError("Empty or duplicate saved universe")
    SAVED={r["security_id"]:r for r in rows}
    stats=[{"field":f,"filled":sum(present(r.get(f)) for r in rows),"total":len(rows)} for f in fields]
    for r in stats: r["fill_pct"]=round(100*r["filled"]/r["total"],2)
    with (OUT/"column_coverage.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=stats[0].keys());w.writeheader();w.writerows(stats)
    by_symbol={r["ticker"]:r for r in rows}
    picks=[]
    for ticker in ("AAPL","NVDA","TSLA","MRNA","RXRX","SOUN","IONQ","BBAI"):
        r=by_symbol.get(ticker)
        if r and len(picks)<6: picks.append(r)
    if len(picks)<6:
        for r in rows:
            if r not in picks and r.get("market_cap_category") in {"Nano","Micro","Small"}:
                picks.append(r)
                if len(picks)==6: break
    TICKERS={r["security_id"]:r for r in picks}
    return {"rows":len(rows),"columns":len(fields),"group_counts":groups,
            "empty":[r["field"] for r in stats if r["filled"]==0],
            "below_90":[[r["field"],r["fill_pct"]] for r in stats if 0<r["fill_pct"]<90],
            "sample":[r["ticker"] for r in picks],"news_status":dict(Counter(r.get("news_status") for r in rows))}

def sample_tickers():
    return {v["ticker"].upper() for v in TICKERS.values()}

def tv_fields():
    # Known saved fields and candidate aliases, not semantic replacements.
    groups=[
        ["postmarket_open","postmarket_high","postmarket_low","postmarket_close","postmarket_change","postmarket_volume"],
        ["AnalystRating","recommendation_total","recommendation_buy","recommendation_over","recommendation_hold","recommendation_under","recommendation_sell","price_target_average"],
        ["recommendation_mark","rating_analyst_count","rating_buy_count","rating_overweight_count","rating_hold_count","rating_underweight_count","rating_sell_count"],
        ["short_interest","short_interest_pct_of_float","short_interest_days_to_cover","short_interest_shares","short_interest_change","short_interest_report_date","short_volume_ratio"],
        ["institutional_ownership","insider_ownership","isin","share_class","fundamental_currency","financial_currency",
         "total_shares_outstanding_fundamental","float_shares_outstanding"],
        ["insider_purchase_value","insider_sale_value","institutional_ownership_change","estimate_revision"]
    ]
    rows={}; failures={}; values={}; limit=30
    symbols=list(TICKERS) or ["NASDAQ:AAPL","NASDAQ:NVDA","NASDAQ:MRNA"]
    def scan(columns):
        nonlocal limit
        if limit<=0: return
        limit-=1
        time.sleep(.8)
        payload={"columns":columns,"range":[0,len(symbols)],"sort":{"sortBy":"name","sortOrder":"asc"},
                 "symbols":{"tickers":symbols,"query":{"types":[]}}}
        try:
            _,d=jget("https://scanner.tradingview.com/america/scan",payload)
            if any(len(item["d"])!=len(columns) for item in d["data"]):
                raise ValueError("Column width mismatch")
            for col in columns:
                data={x["s"]:x["d"][columns.index(col)] for x in d["data"] if x["s"] in symbols}
                values[col]=data
                rows[col]=sum(present(v) for v in data.values())
        except HTTPError as e:
            if e.code in {400,422} and len(columns)>1:
                half=len(columns)//2;scan(columns[:half]);scan(columns[half:])
            else:
                failures.update({c:e.code for c in columns})
                if e.code in {401,403,429}: raise
    for group in groups:
        if limit<=0: break
        try: scan(group)
        except HTTPError as exc:
            if exc.code in {401,403,429}: break
            raise
    (OUT/"tradingview_fields.json").write_text(json.dumps({"values":values,"errors":failures},indent=2,default=str))
    return {"status":"partial" if failures or limit<=0 else "ok",
            "sample_size":len(symbols),"populated":{k:v for k,v in rows.items() if v},
            "empty":[k for k,v in rows.items() if not v],"rejected":failures,
            "untested":[k for g in groups for k in g if k not in rows and k not in failures],
            "note":"Current values, not a historical replay. Confirm semantics before mapping."}

def dtstamp(x):
    if isinstance(x,(int,float)):
        return datetime.fromtimestamp(x/1000 if x>1e11 else x,UTC)
    try: return datetime.fromisoformat(str(x).replace("Z","+00:00"))
    except (ValueError,TypeError):
        try: return parsedate_to_datetime(str(x))
        except (ValueError,TypeError,OverflowError): return None

def normtitle(t):
    return re.sub(r"[^a-z0-9]+"," ",str(t).lower()).strip()

def canon(url):
    p=urlsplit(url)
    return (p.netloc.lower().removeprefix("www.")+p.path.rstrip("/")).lower() if p.scheme in ("http","https") else ""

def add_news(source,title,url,publisher,posted,tickers,publication=True):
    dt=dtstamp(posted)
    if not dt or dt.tzinfo is None or not title or not canon(str(url or "")) or not publisher: return False
    if not START<=dt<END: return False
    matched=set(str(x).upper() for x in tickers)&sample_tickers()
    if not matched: return False
    for ticker in sorted(matched):
        NEWS[source].append(dict(ticker=ticker,title=str(title),url=str(url),publisher=str(publisher),
                                 date=dt.isoformat(),publication_verified=publication))
    return True

def company_tickers(text):
    # Exact distinctive issuer name, no ticker ambiguity or fuzzy matching.
    words=" "+normtitle(text)+" "
    found=[]
    for r in TICKERS.values():
        name=normtitle(r.get("company") or "")
        name=re.sub(r"\s+(incorporated|inc|corp|corporation|ltd|limited|plc|co|class a|class b)$","",name)
        if len(name)>=5 and (" "+name+" ") in words:
            found.append(r["ticker"])
    return found

def tv_news():
    from ticker_news import read_ticker
    calls=0; cards=0; errors={}; outside=0
    symbols=list(TICKERS)[:6]
    for symbol in symbols:
        time.sleep(.85);calls+=1
        items=read_ticker(symbol)
        for item in items:
            if item["status"]=="ok":
                cards+=1
                if not add_news("TradingView",item.get("title"),item.get("publisher_url") or item.get("url"),
                                item.get("publisher"),item.get("published_at"),[symbol.split(":")[-1]]):
                    outside+=1
            elif item["status"] not in {"no_complete_cards"}:
                errors[symbol]=[item.get("status"),item.get("detail")]
        if any(str(item.get("detail")) in {"401","403","429"} for item in items):
            break
    return {"status":"partial" if errors or calls<len(symbols) else "ok",
            "requests":calls,"cards":cards,"qualifying_records":len(NEWS["TradingView"]),
            "outside_or_missing":outside,"errors":errors,"sample_size":len(symbols)}

def tickertick():
    ticks=sorted(sample_tickers())
    if not ticks: return {"status":"skipped","reason":"No saved universe sample"}
    params={"q":"(or "+" ".join("tt:"+t.lower() for t in ticks)+")","n":200}
    pages=0; seen=set(); total=0; oldest=None; complete=False
    for page in range(3):
        if page: time.sleep(7)
        _,d=jget("https://api.tickertick.com/feed?"+urlencode(params))
        stories=d.get("stories") if isinstance(d,dict) else d
        if not isinstance(stories,list): raise ValueError("TickerTick stories schema")
        pages+=1;total+=len(stories)
        dates=[]
        for row in stories:
            key=str(row.get("id"))
            if key in seen: continue
            seen.add(key)
            stamp=dtstamp(row.get("time"))
            if stamp: dates.append(stamp)
            add_news("TickerTick",row.get("title"),row.get("url"),row.get("site"),row.get("time"),row.get("tickers") or [])
        if dates: oldest=min(dates) if oldest is None else min(oldest,*dates)
        if oldest and oldest<START or not stories:
            complete=True;break
        last=d.get("last_id") if isinstance(d,dict) else stories[-1].get("id")
        if not last or last==params.get("last"):break
        params["last"]=last
    return {"status":"ok" if complete else "sample_only","rows":total,"pages":pages,
            "oldest":str(oldest),"qualifying_records":len(NEWS["TickerTick"]),"window_reached":complete}

def wire_bulk():
    client=Client(seconds=70)
    rows,report=collect_bulk(client,DATE,END-timedelta(microseconds=1))
    for row in rows:
        matches=set(row.get("tickers") or [])|set(company_tickers(row.get("company") or row.get("title") or ""))
        add_news("PressReleaseFeed",row.get("title"),row.get("url"),row.get("source"),row.get("posted"),matches)
    return {"status":report["status"],"rows":len(rows),"qualifying_records":len(NEWS["PressReleaseFeed"]),
            "requests":report.get("requests"),"pages":report.get("pages"),
            "counts":report.get("counts"),"http_status":report.get("http_status"),
            "publisher_results":report.get("publisher_results")}

def rss(name,url):
    code,body,_=request(url)
    root=ET.fromstring(body)
    entries=[x for x in root.iter() if x.tag.rsplit("}",1)[-1] in {"item","entry"}]
    qualifying=0; outside=0
    for node in entries:
        data={x.tag.rsplit("}",1)[-1]:x.text or x.attrib.get("href") for x in node}
        title=data.get("title") or "";dt=data.get("pubDate") or data.get("published") or data.get("updated")
        parsed=dtstamp(dt)
        if parsed and parsed.tzinfo and START<=parsed<END: qualifying+=1
        else: outside+=1
        add_news(name,title,data.get("link"),name,dt,company_tickers(title))
    return {"http_status":code,"rows":len(entries),"dated_rows":qualifying,
            "outside_or_missing_date":outside,"qualifying_records":len(NEWS[name]),
            "note":"Rolling public feed sample, not a full census."}

def finviz():
    robots=RobotFileParser()
    _,body,_=request("https://finviz.com/robots.txt")
    robots.parse(body.decode("utf8","replace").splitlines())
    candidates={"Short Interest":"short_interest_shares","Short Float":"short_interest_percent_float",
                "Short Ratio":"days_to_cover","Insider Own":"insider_ownership","Inst Own":"institutional_ownership",
                "Insider Trans":"insider_ownership_change_percent_candidate",
                "Inst Trans":"institutional_ownership_change_percent_candidate",
                "Recom":"AnalystRating_candidate","Shs Outstand":"shares_outstanding",
                "Shs Float":"float_shares","Target Price":"price_target_average"}
    values={}; total=0; analyst_tables=0; news_cards=0
    for ticker in sorted(sample_tickers())[:4]:
        url="https://finviz.com/quote.ashx?"+urlencode({"t":ticker})
        if not robots.can_fetch(AGENT,url):
            return {"status":"not_permitted","reason":"robots.txt excludes quote path"}
        time.sleep(1.5)
        code,body,_=request(url)
        soup=BeautifulSoup(body,"html.parser")
        table=soup.select_one("table.snapshot-table2") or soup.select_one("table.snapshot-table")
        if table is None: continue
        total+=1; found={}
        for tr in table.select("tr"):
            cells=[c.get_text(" ",strip=True) for c in tr.select("td")]
            for index in range(0,len(cells)-1,2):
                if cells[index] in candidates and present(cells[index+1]):
                    found[candidates[cells[index]]]=cells[index+1]
        values[ticker]=found
        if soup.select_one("#ratings-table") or soup.select_one("table.fullview-ratings-outer"):
            analyst_tables+=1
        last=None
        for tr in soup.select("#news-table tr"):
            cells=tr.find_all("td")
            if len(cells)<2:continue
            a=cells[1].find("a")
            if a is None:continue
            text=cells[0].get_text(" ",strip=True)
            parts=text.split()
            try:
                if len(parts)==2:
                    last=(datetime.now(NY).date() if parts[0]=="Today" else datetime.strptime(parts[0],"%b-%d-%y").date())
                    tm=datetime.strptime(parts[1],"%I:%M%p").time()
                elif len(parts)==1 and last:
                    tm=datetime.strptime(parts[0],"%I:%M%p").time()
                else:continue
                dt=datetime.combine(last,tm,NY)
            except ValueError:continue
            publisher=cells[1].find("span")
            pub=publisher.get_text(" ",strip=True).strip("()") if publisher else ""
            if not pub: pub=urlsplit(a.get("href","")).hostname
            news_cards+=1
            add_news("Finviz",a.get_text(" ",strip=True),a.get("href"),pub,dt.isoformat(),[ticker])
    (OUT/"finviz_sample.json").write_text(json.dumps(values,indent=2))
    return {"status":"ok" if total else "parse_or_no_data","sample_size":total,"news_cards":news_cards,
            "qualifying_records":len(NEWS["Finviz"]),"analyst_tables":analyst_tables,
            "fields":dict(Counter(k for data in values.values() for k in data)),
            "note":"Only sample public quote pages. Current financial values, not historical replay. Candidate ratings and percentages need unit/definition checks."}

def short_volume():
    d=DATE.strftime("%Y%m%d")
    code,body,_=request("https://cdn.finra.org/equity/regsho/daily/CNMSshvol"+d+".txt")
    rows=list(csv.DictReader(io.StringIO(body.decode("utf-8-sig")),delimiter="|"))
    rows=[x for x in rows if x.get("Date")==d and x.get("Symbol") and x.get("TotalVolume")]
    match=[r for r in rows if r["Symbol"].upper() in {x["ticker"].upper() for x in SAVED.values()}]
    return {"http_status":code,"rows":len(rows),"matched_saved_tickers":len({r["Symbol"] for r in match}),
            "potential_fields":["short_volume_ratio"],"coverage_note":"FINRA reported off-exchange volume only; not short interest or total consolidated US volume."}

def short_interest():
    settlement=DATE.replace(day=15) if DATE.day>=16 else (DATE.replace(day=1)-timedelta(days=1))
    # Half-month report with publication lag. Query a recent window and choose latest published dates, not a future settlement.
    payload={"domainFilters":[{"fieldName":"symbolCode","values":sorted(sample_tickers())}],
             "dateRangeFilters":[{"fieldName":"settlementDate","startDate":str(DATE-timedelta(days=45)),"endDate":str(DATE)}],
             "limit":1000}
    code,rows=jget("https://api.finra.org/data/group/otcmarket/name/consolidatedShortInterest",payload,{"Accept":"application/json"})
    if not isinstance(rows,list):raise ValueError("Expected FINRA array")
    latest={}
    for row in rows:
        t=row.get("symbolCode")
        if t and (t not in latest or str(row.get("settlementDate"))>str(latest[t].get("settlementDate"))):
            latest[t]=row
    cols=["currentShortPositionQuantity","daysToCoverQuantity","changePercent","settlementDate"]
    fields={k:sum(present(r.get(k)) for r in latest.values()) for k in cols}
    return {"http_status":code,"rows":len(rows),"matched_sample":len(latest),"fields":fields,
            "market_classes":sorted({str(r.get("marketClassCode")) for r in latest.values()}),
            "latest_settlement":max((str(r.get("settlementDate")) for r in latest.values()),default=None),
            "note":"Semi-monthly reported balance; publication time needs verification before historical use."}

def clinical():
    _,version=jget("https://clinicaltrials.gov/api/v2/version")
    params={"filter.advanced":f"AREA[LastUpdatePostDate]RANGE[{DATE},{DATE}]","pageSize":1000,
            "fields":"NCTId,LeadSponsorName,LastUpdatePostDate,OverallStatus,Phase,ResultsFirstPostDate,PrimaryCompletionDate,CompletionDate"}
    total=0; matches=set(); pages=0
    for i in range(2):
        _,d=jget("https://clinicaltrials.gov/api/v2/studies?"+urlencode(params))
        studies=d["studies"];total+=len(studies);pages+=1
        for study in studies:
            sponsor=study.get("protocolSection",{}).get("sponsorCollaboratorsModule",{}).get("leadSponsor",{}).get("name","")
            matches.update(company_tickers(sponsor))
        token=d.get("nextPageToken")
        if not token:break
        params["pageToken"]=token
    refresh=version.get("dataTimestamp")
    return {"rows":total,"pages":pages,"refresh":refresh,"more_pages":bool(token),
            "matched_sample":len(matches),"status":"stale" if not refresh or str(refresh)[:10]<str(DATE) else "ok",
            "note":"Trial change fields still require prior comparison state; holiday freshness may lag."}

def sec():
    agent=os.environ.get("SEC_USER_AGENT") or "Daily Screener research (https://github.com/carsourcekc-art/AI-Screener-)"
    headers={"User-Agent":agent,"Accept":"*/*"}
    # Existing primary source first. A denial stops all SEC requests in this run.
    result={"declared_contact_email":bool(re.search(r"\S+@\S+\.\S+",agent)),"endpoints":{}}
    q=(DATE.month-1)//3+1
    endpoints=[
        ("company_tickers","https://www.sec.gov/files/company_tickers.json","json"),
        ("daily_index",f"https://www.sec.gov/Archives/edgar/daily-index/{DATE.year}/QTR{q}/master.{DATE:%Y%m%d}.idx","index"),
        ("companyfacts_sample","https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json","json"),
        ("companyfacts_zip","https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip","head"),
        ("submissions_zip","https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip","head")]
    for name,url,kind in endpoints:
        time.sleep(.3)
        try:
            code,body,h=request(url,headers=headers,method="HEAD" if kind=="head" else None)
            item={"http_status":code}
            if kind=="index":item["rows"]=sum("|" in line for line in body.decode("latin1").splitlines())
            elif kind=="json":
                data=json.loads(body)
                item["rows"]=len(data)
                if name=="companyfacts_sample":
                    concepts=data.get("facts",{}).get("us-gaap",{})
                    item["xbrl_concepts"]=len(concepts)
                    item["sample_fields"]=[k for k in ["Assets","Liabilities","CashAndCashEquivalentsAtCarryingValue","NetIncomeLoss","CommonStockSharesOutstanding","PaymentsToAcquirePropertyPlantAndEquipment"] if k in concepts]
            else:item["content_length"]=h.get("Content-Length")
            result["endpoints"][name]=item
        except HTTPError as exc:
            result["endpoints"][name]={"http_status":exc.code}
            if exc.code in {401,403,429}:
                result.update(status="denied_or_limited",http_status=exc.code);break
        except Exception as exc:
            result["endpoints"][name]={"error":type(exc).__name__}
    return result

def gdelt():
    names=[normtitle(r["company"]).split(" inc")[0].split(" corp")[0][:45] for r in TICKERS.values() if r.get("company")]
    names=[x for x in names if len(x)>=5][:4]
    if not names: return {"status":"skipped"}
    q="("+" OR ".join('"'+x+'"' for x in names)+") sourcelang:english"
    params={"query":q,"mode":"ArtList","format":"json","maxrecords":100,
            "startdatetime":START.astimezone(UTC).strftime("%Y%m%d%H%M%S"),
            "enddatetime":(END.astimezone(UTC)-timedelta(seconds=1)).strftime("%Y%m%d%H%M%S")}
    code,d=jget("https://api.gdeltproject.org/api/v2/doc/doc?"+urlencode(params))
    rows=d.get("articles",[])
    for row in rows:
        try: dt=datetime.strptime(row["seendate"],"%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        except (ValueError,KeyError):continue
        add_news("GDELT",row.get("title"),row.get("url"),row.get("domain"),dt.isoformat(),company_tickers(row.get("title")),False)
    return {"http_status":code,"rows":len(rows),"candidate_records":len(NEWS["GDELT"]),
            "note":"Seen time is not verified publication time; cannot count as exact same-day news."}

def openfda():
    d=DATE.strftime("%Y%m%d")
    try:
        code,data=jget("https://api.fda.gov/drug/enforcement.json?"+urlencode({"search":f"report_date:[{d} TO {d}]","limit":100}))
    except HTTPError as exc:
        if exc.code==404:return {"status":"no_match_or_not_found","http_status":404,"rows":0}
        raise
    return {"http_status":code,"rows":len(data.get("results",[])),
            "refresh":data.get("meta",{}).get("last_updated"),"note":"Recall notices only, not trial milestones."}

def pdufa():
    code,data=jget("https://www.pdufa.bio/api/v1")
    rows=data if isinstance(data,list) else next((v for v in data.values() if isinstance(v,list) and v and isinstance(v[0],dict)),[])
    return {"http_status":code,"rows":len(rows),"sample_keys":sorted(rows[0]) if rows else list(data)[:15] if isinstance(data,dict) else [],
            "note":"Snapshot of forward events; not proof of same-day announcement. No new field enabled."}

def merge_report():
    base=NEWS["TradingView"]
    used_urls=defaultdict(set);used_titles=defaultdict(set)
    def dedup(rows, urls, titles):
        unique=[]
        for row in rows:
            t=row["ticker"];u=canon(row["url"]);h=normtitle(row["title"])
            if u in urls[t] or h in titles[t]:continue
            urls[t].add(u);titles[t].add(h);unique.append(row)
        return unique
    dedup(base,used_urls,used_titles)
    summary={}
    for name, rows in NEWS.items():
        unique=dedup(rows,defaultdict(set),defaultdict(set))
        new=[r for r in unique if canon(r["url"]) not in used_urls[r["ticker"]] and normtitle(r["title"]) not in used_titles[r["ticker"]]]
        summary[name]={"unique_ticker_records":len(unique),"unique_urls":len({canon(r["url"]) for r in unique}),
                       "tickers":len({r["ticker"] for r in unique}),
                       "additional_vs_tv_sample":sum(r["publication_verified"] for r in new) if name!="TradingView" else 0,
                       "unverified_publication_candidates":sum(not r["publication_verified"] for r in unique)}
    (OUT/"news_comparison.csv").write_text("source,ticker,title,url,publisher,date,publication_verified\n",encoding="utf8")
    with (OUT/"news_comparison.csv").open("a",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=["source","ticker","title","url","publisher","date","publication_verified"])
        for name,rows in NEWS.items():
            for row in rows:w.writerow({"source":name,**row})
    return summary

def main():
    global DATE,START,END,OUT,TICKERS
    parser=argparse.ArgumentParser()
    parser.add_argument("--date",default="",help="Completed trading date; default latest saved")
    parser.add_argument("--out",default="diagnostic-report",type=Path)
    args=parser.parse_args();OUT=args.out
    if args.date:
        DATE=date.fromisoformat(args.date)
    else:
        page=Path("TRADINGVIEW_RESULTS.md").read_text(encoding="utf8")
        days=[date.fromisoformat(d) for d in re.findall(r"TradingView_(\d{4}-\d{2}-\d{2})_Nano_Mid\.csv",page)]
        if not days:raise ValueError("No verified daily CSV date on results page")
        DATE=max(days)
    START=datetime.combine(DATE,datetime.min.time(),CT)
    END=START+timedelta(days=1);OUT.mkdir(parents=True,exist_ok=True)
    b=record("Saved screener CSV",baseline)
    if not TICKERS:
        print("WARNING: baseline unavailable; using fallback tickers only.",flush=True)
        TICKERS={f"NASDAQ:{t}":{"ticker":t,"company":n} for t,n in [("AAPL","Apple Inc"),("NVDA","NVIDIA Corporation"),("MRNA","Moderna Inc")]}
    record("TradingView fields",tv_fields)
    record("TradingView headlines",tv_news)
    record("FINRA consolidated short interest",short_interest)
    record("FINRA short sale volume",short_volume)
    record("ClinicalTrials.gov",clinical)
    record("SEC EDGAR + bulk endpoints",sec)
    record("PressReleaseFeed",wire_bulk)
    for name,url in [
        ("Business Wire","https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeGVtWXQ=="),
        ("GlobeNewswire","https://www.globenewswire.com/RssFeed/orgclass/1"),
        ("PR Newswire","https://www.prnewswire.com/rss/news-releases-list.rss"),
        ("CNBC Finance RSS","https://www.cnbc.com/id/10001147/device/rss/rss.html"),
        ("Yahoo Finance RSS","https://finance.yahoo.com/news/rssindex")]:
        record(name,lambda name=name,url=url:rss(name,url))
    record("Finviz missing fields only",finviz)
    record("TickerTick",tickertick)
    record("GDELT",gdelt)
    record("openFDA",openfda)
    record("pdufa.bio",pdufa)
    summary=merge_report()
    print("NEWS COMPARISON "+json.dumps(summary),flush=True)
    report={"date":str(DATE),"sample":sorted(sample_tickers()),"sources":REPORT,"news_comparison":summary,
            "limitations":["Sample access only; no full production screener.",
                           "News additional counts compare current sample requests, not the complete saved historical archive.",
                           "Publication timestamps and ticker associations require validation; GDELT seen dates excluded.",
                           "Data source adapters were not integrated; no paid APIs or anti-bot bypass.",
                           "Finews is an aggregator, not an independent source; CNBC/Yahoo public RSS sampled instead of its full-text crawler.",
                           "AACT, VisionBoard, Alpha Vantage, Benzinga, OpenNews, Bloomberg unofficial scraper and Unlimitedpipe deferred: no verified suitable free bulk API, credentials or scope; no bypass attempted."]}
    (OUT/"source_diagnostic.json").write_text(json.dumps(report,indent=2,default=str))
    with (OUT/"source_status.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=["source","status","http_status","seconds","requests","rows"])
        w.writeheader()
        for row in REPORT:w.writerow({k:row.get(k) for k in w.fieldnames})
    print("DIAGNOSTIC COMPLETE",flush=True)

if __name__=="__main__":main()
