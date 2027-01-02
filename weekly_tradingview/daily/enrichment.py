"""Optional free-source adapters. TradingView A; no publish/storage side effects."""
import csv
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from datetime import date, datetime, time as clock, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from catalysts import classify, archive_news

CT = ZoneInfo("America/Chicago")
NY = ZoneInfo("America/New_York")
UTC = timezone.utc
AGENT = "TradingView A screener (public financial source collection)"
FINRA_SCHEDULE = "https://www.finra.org/filing-reporting/regulatory-filing-systems/short-interest"
FINRA_INTEREST = "https://api.finra.org/data/group/otcmarket/name/consolidatedShortInterest"
TT = "https://api.tickertick.com/feed"
VERIFIED_FIELDS = ("postmarket_open", "postmarket_high", "postmarket_low", "postmarket_close",
                   "postmarket_change", "postmarket_volume", "AnalystRating")
FINRA_FIELDS = ("short_interest_shares", "days_to_cover", "short_interest_change",
                "short_interest_report_date", "short_interest_percent_float", "short_volume_ratio")


def enabled(name):
    # Independently switchable, approved production supplements only.
    name = name.upper()
    return name in {"TV_RECOVERY", "FINRA_INTEREST", "FINRA_VOLUME", "TICKERTICK"} and os.environ.get("ENABLE_" + name, "1") == "1"


def decimal(value):
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
    except (ValueError, TypeError, InvalidOperation):
        return None


def get(url, payload=None, headers=None, max_bytes=20_000_000):
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(url, data=body, headers={"User-Agent": AGENT, "Accept": "*/*",
        **({"Content-Type":"application/json"} if body is not None else {}), **(headers or {})})
    with urlopen(req, timeout=15) as response:
        data = response.read(max_bytes+1)
    if len(data)>max_bytes:
        raise ValueError("Response too large")
    return data


def error(exc):
    return {"status":"failed","error":type(exc).__name__,
            **({"http_status":exc.code,"retry_after":exc.headers.get("Retry-After")} if isinstance(exc,HTTPError) else {})}


def unique_symbols(stocks):
    by = defaultdict(list)
    for symbol in stocks:
        by[symbol.split(":",1)[-1].upper()].append(symbol)
    return {t:v[0] for t,v in by.items() if len(v)==1}


def fill_recovery(stocks, scan, *, afterhours=True, include_analyst=True):
    """Use the already measured exact scanner fields, fill blank values only.
    Caller must ensure stock observation is the intended session (not historical replay).
    """
    requested = (VERIFIED_FIELDS[:-1] if afterhours else ()) + (("AnalystRating",) if include_analyst else ())
    targets = [s for s,row in stocks.items() if any(row.get(f) in (None,"") for f in requested)]
    filled = Counter(); errors=[]; requests=0
    for i in range(0,len(targets),100):
        batch=targets[i:i+100]
        try:
            requests+=1
            found=scan(list(requested),batch)
            for symbol,row in found.items():
                if symbol not in stocks or symbol not in batch: continue
                for field in requested:
                    value=decimal(row.get(field))
                    if value is None or stocks[symbol].get(field) not in (None,""): continue
                    if field in ("postmarket_open","postmarket_high","postmarket_low","postmarket_close") and value<=0: continue
                    if field=="postmarket_volume" and value<0: continue
                    stocks[symbol][field]=str(value)
                    filled[field]+=1
        except Exception as exc:
            errors.append(error(exc))
            if isinstance(exc,HTTPError) and exc.code in (401,403,429): break
    return {"status":"partial" if errors else "ok","targets":len(targets),"requests":requests,
            "filled":dict(filled),"errors":errors}


def published_settlement(html, cutoff):
    """Choose the most recent report already published at 4:40 PM Eastern."""
    from bs4 import BeautifulSoup
    soup=BeautifulSoup(html,"html.parser")
    choices=[]
    for table in soup.find_all("table"):
        head=table.find_previous(["h2","h3","h4"])
        year=re.search(r"\b(20\d\d)\b",head.get_text(" ",strip=True)) if head else None
        if not year or "settlement date" not in table.get_text(" ",strip=True).lower() or "publication date" not in table.get_text(" ",strip=True).lower():continue
        year=int(year.group())
        def parsed(text, y):
            m=re.search(r"([A-Za-z]+)\s+(\d{1,2})",text)
            if not m: return None
            for fmt in ("%B %d %Y","%b %d %Y"):
                try:return datetime.strptime(f"{m[1]} {m[2]} {y}",fmt).date()
                except ValueError: pass
        for tr in table.select("tr"):
            cells=tr.find_all("td")
            if len(cells)<3:continue
            settle=parsed(cells[0].get_text(" ",strip=True),year)
            pub=parsed(cells[2].get_text(" ",strip=True),year)
            if not settle or not pub:continue
            if pub<settle:pub=pub.replace(year=year+1)
            if datetime.combine(pub,clock(16,40),NY)<=cutoff:
                choices.append((settle,pub))
    if not choices:raise ValueError("No eligible FINRA settlement/publication date")
    return max(choices)


def finra_interest(stocks, day, cutoff):
    # Explicit official publication calendar, not guessed lag. Historical test
    # limits eligibility to the assigned day's end; never pull a later report.
    cutoff=min(cutoff,datetime.combine(day+timedelta(days=1),clock(0),CT))
    settle,pub=published_settlement(get(FINRA_SCHEDULE), cutoff)
    symbols=unique_symbols(stocks); tickers=sorted(symbols); values={}; matched=0; conflicts=0
    batches=0; errors=[]
    for i in range(0,len(tickers),200):
        batch=tickers[i:i+200]
        payload={"domainFilters":[{"fieldName":"symbolCode","values":batch}],
                 "dateRangeFilters":[{"fieldName":"settlementDate","startDate":str(settle),"endDate":str(settle)}],
                 "limit":1000}
        try:
            batches+=1
            # Identical public endpoint/fields already passed diagnostic.
            rows=json.loads(get(FINRA_INTEREST,payload,{"Accept":"application/json"}))
            if not isinstance(rows,list):raise ValueError("FINRA rows not list")
            if len(rows)>=1000:raise ValueError("FINRA response capped")
            by=defaultdict(list)
            for r in rows:
                t=str(r.get("symbolCode","")).upper()
                if t in batch and str(r.get("settlementDate"))==str(settle):by[t].append(r)
            for t,rs in by.items():
                if len(rs)!=1:
                    conflicts+=1;continue
                row=rs[0]; symbol=symbols[t]
                shares=decimal(row.get("currentShortPositionQuantity"));cover=decimal(row.get("daysToCoverQuantity"));change=decimal(row.get("changePercent"))
                if shares is None or shares<0:continue
                result={"short_interest_shares":str(shares),"short_interest_report_date":settle.strftime("%Y%m%d")}
                if cover is not None and cover>=0:result["days_to_cover"]=str(cover)
                if change is not None:result["short_interest_change"]=str(change)
                float_shares=decimal(stocks[symbol].get("float_shares_outstanding",stocks[symbol].get("float_shares")))
                if float_shares is not None and float_shares>0:
                    result["short_interest_percent_float"]=str(shares/float_shares*100)
                values[symbol]=result;matched+=1
            time.sleep(.25)
        except Exception as exc:
            errors.append(error(exc))
            # No IP rotation or extra calls after denial/limit.
            if isinstance(exc,HTTPError) and exc.code in (401,403,429):break
    return values, {"status":"partial" if errors or conflicts else "ok","matched":matched,"universe":len(stocks),
        "settlement_date":str(settle),"publication_date":str(pub),"requests":batches+1,"conflicts":conflicts,"errors":errors,
        "fill":dict(Counter(f for v in values.values() for f in v)),
        "float_note":"Latest available reported shares short / captured float, percent; float may be reported on a different date."}


def finra_volume(stocks, day, cutoff):
    key=day.strftime("%Y%m%d"); symbols=unique_symbols(stocks)
    raw=get("https://cdn.finra.org/equity/regsho/daily/CNMSshvol"+key+".txt")
    rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")),delimiter="|"))
    values={}; seen=set(); conflicts=set(); total=0
    for row in rows:
        if row.get("Date")!=key or not row.get("Symbol"):continue
        total+=1;t=row["Symbol"].upper()
        if t not in symbols:continue
        if t in seen:conflicts.add(t);continue
        seen.add(t)
        short=decimal(row.get("ShortVolume")); full=decimal(row.get("TotalVolume"))
        if short is None or full is None or full<=0 or not 0<=short<=full:continue
        values[symbols[t]]={"short_volume_ratio":str(short/full)}
    for t in conflicts:values.pop(symbols[t],None)
    return values,{"status":"partial" if conflicts else "ok","matched":len(values),"universe":len(stocks),
        "rows":total,"trade_date":str(day),"unit":"fraction of FINRA reported short volume / FINRA reported total off-exchange volume", "conflicts":len(conflicts)}


def timestamp(value):
    try:
        if isinstance(value,(int,float)) and not isinstance(value,bool):
            return datetime.fromtimestamp(value/1000 if value>10**11 else value,UTC)
        dt=datetime.fromisoformat(str(value).replace("Z","+00:00"))
        return dt if dt.tzinfo else None
    except (ValueError,TypeError,OverflowError,OSError):return None


def tt_story(row, symbols, day, cutoff, seen_at):
    posted=timestamp(row.get("time"));title=row.get("title");url=row.get("url");pub=row.get("site")
    if not posted or posted.astimezone(CT).date()!=day or posted>cutoff or not all(isinstance(x,str) and x.strip() for x in (title,url,pub)):return []
    if urlsplit(url).scheme not in ("http","https") or not urlsplit(url).hostname:return []
    category,significance,direction=classify(title)
    matched=set(str(t).upper() for t in row.get("tickers") or []) & symbols.keys()
    return [dict(symbol=symbols[t],ticker=t,exchange=symbols[t].split(":")[0],title=title,publisher=pub,url=url,
         source_url=url,source_id="tickertick:"+str(row.get("id") or url),published=posted.isoformat(),
         first_seen=seen_at.isoformat(),day=str(day),category=category,significance=significance,direction=direction)
         for t in sorted(matched)]


def tt_chunks(tickers):
    chunks=[];batch=[]
    for t in sorted(tickers):
        proposed=batch+[t]
        url=TT+"?"+urlencode({"q":"(or "+" ".join("tt:"+s.lower() for s in proposed)+")","n":200})
        if batch and (len(proposed)>80 or len(url)>1700):chunks.append(batch);batch=[t]
        else:batch=proposed
    if batch:chunks.append(batch)
    return chunks


def tickertick(stocks, day, cutoff, *, seconds=510, interval=7.2, pages=4):
    symbols=unique_symbols(stocks);chunks=tt_chunks(symbols);start=datetime.combine(day,clock(0),CT)
    deadline=time.monotonic()+seconds; next_request=time.monotonic(); output=[]; requests=0
    incomplete=0; finished=0; seen_rows=set(); errors=[]; stop=False
    # Round robin first pages so a high-volume batch cannot consume the entire budget.
    states=[{"tickers":batch,"last":None,"done":False,"pages":0} for batch in chunks]
    for p in range(pages):
        for state in states:
            if state["done"]:continue
            wait=max(0,next_request-time.monotonic())
            if time.monotonic()+wait+16>=deadline:stop=True;break
            if wait:time.sleep(wait)
            batch=state["tickers"];params={"q":"(or "+" ".join("tt:"+t.lower() for t in batch)+")","n":200}
            if state["last"]:params["last"]=state["last"]
            try:
                next_request=time.monotonic()+interval;requests+=1
                result=json.loads(get(TT+"?"+urlencode(params)));rows=result.get("stories")
                if not isinstance(rows,list):raise ValueError("TickerTick malformed response")
                state["pages"]+=1
                dates=[]
                for r in rows:
                    stamp=timestamp(r.get("time"))
                    if stamp:dates.append(stamp)
                    for article in tt_story(r,{t:symbols[t] for t in batch},day,cutoff,datetime.now(UTC)):
                        k=(article["symbol"],article["source_id"])
                        if k not in seen_rows:seen_rows.add(k);output.append(article)
                oldest=min(dates) if dates else None
                if not rows or oldest is not None and oldest<start:
                    state["done"]=True;finished+=1;continue
                last=result.get("last_id") or (rows[-1].get("id") if rows else None)
                if not last or last==state["last"]:
                    state["done"]=True;incomplete+=1;continue
                state["last"]=last
            except Exception as exc:
                errors.append(error(exc));state["done"]=True;incomplete+=1
                if isinstance(exc,HTTPError) and exc.code in (401,403,429):
                    stop=True;break
        if stop:break
    return output,{"status":"ok" if finished==len(states) else "partial","requests":requests,
                   "chunks":len(states),"complete_chunks":finished,"incomplete_chunks":len(states)-finished,
                   "queried_tickers":sum(len(s["tickers"]) for s in states if s["pages"]),
                   "records":len(output),"matched_tickers":len({s["symbol"] for s in output}),"errors":errors}


def run_isolated(source, stocks, day, cutoff, timeout, **options):
    """Wall-clock limit: child process is killed and reaped on expiry."""
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp); (path/"input.json").write_text(json.dumps(
            {"source":source,"stocks":stocks,"day":str(day),"cutoff":cutoff.isoformat(),"options":options},default=str))
        started=time.monotonic()
        try:
            env=dict(os.environ)
            # No repository token or unrelated credentials in the child.
            for key in list(env):
                if key.endswith(("_TOKEN","_KEY","_PASSWORD")) or key.startswith(("ACTIONS_ID_TOKEN","GITHUB_TOKEN")):env.pop(key,None)
            subprocess.run([sys.executable,str(Path(__file__).resolve()),str(path)],check=True,timeout=timeout,env=env,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            values,report=json.loads((path/"result.json").read_text())
        except subprocess.TimeoutExpired:values,report=({} if source!="tickertick" else []),{"status":"timeout"}
        except Exception as exc:values,report=({} if source!="tickertick" else []),error(exc)
        report["seconds"]=round(time.monotonic()-started,2)
        return values,report


def optional_source(state, source, stocks, day, cutoff, timeout, **options):
    """Resume the existing same-session checkpoint; never fail the core run."""
    blank = [] if source == "tickertick" else {}
    name = "enrichment_" + source
    try:
        cached = state.read(name, None)
        if cached is not None and cached.get("day") == str(day):
            values, report = cached["values"], cached["report"]
            if isinstance(values, type(blank)) and isinstance(report, dict):
                return values, {**report, "checkpoint_reused": True}
    except Exception:
        pass
    try:
        values, report = run_isolated(source, stocks, day, cutoff, timeout, **options)
        if not isinstance(values, type(blank)) or not isinstance(report, dict):
            raise ValueError("Invalid optional source result")
    except Exception as exc:
        return blank, error(exc)
    try:
        state.write(name, {"day":str(day), "values":values, "report":report})
    except Exception as exc:
        report["checkpoint_error"] = type(exc).__name__
    return values, report


def supplement_news(core_archive, news, extra, day):
    """Deduplicate after the core archive so no existing story is displaced."""
    incoming = [s for s in extra if s["symbol"] in news and s["day"] == str(day)]
    combined = archive_news(core_archive, incoming)
    additions = combined[len(core_archive):]
    # Copy affected rows, not the live checkpoint. Preserve provider failures.
    patched = dict(news)
    for story in additions:
        symbol = story["symbol"]
        if patched[symbol] is news[symbol]:
            original = news[symbol]
            patched[symbol] = {**original, "articles": list(original["articles"])}
        row = patched[symbol]
        row["articles"].append(story)
        if row["status"] == "confirmed_no_news":
            row["status"] = "headlines"
    return combined, patched, additions


def merge_fundamentals(stocks, values):
    """Retain original population and attach only approved fields."""
    aliases={"short_interest_shares":"short_interest","short_interest_percent_float":"short_interest_pct_of_float","days_to_cover":"short_interest_days_to_cover"}
    for symbol,fields in values.items():
        if symbol not in stocks:continue
        position_present = stocks[symbol].get("short_interest") not in (None, "")
        for field,value in fields.items():
            if field not in FINRA_FIELDS or (position_present and field != "short_volume_ratio"):continue
            raw=aliases.get(field,field)
            if stocks[symbol].get(raw) in (None,""):stocks[symbol][raw]=value


def tv_recovery(stocks,day,cutoff,*,afterhours=True):
    from source import checked_scan
    # Only run validated fields and return patches; never replace original values.
    working={s:dict(row) for s,row in stocks.items()}
    info=fill_recovery(working,checked_scan,afterhours=afterhours,include_analyst=False)
    fields=VERIFIED_FIELDS[:-1] if afterhours else ()
    return {s:{f:v[f] for f in fields if f in v and stocks[s].get(f) in (None,"") and v[f] not in (None,"")}
            for s,v in working.items()},info


def main():
    path=Path(sys.argv[1]);d=json.loads((path/"input.json").read_text())
    fn={"finra_interest":finra_interest,"finra_volume":finra_volume,"tickertick":tickertick,"tv_recovery":tv_recovery}[d["source"]]
    try:values,report=fn(d["stocks"],date.fromisoformat(d["day"]),datetime.fromisoformat(d["cutoff"]),**d["options"])
    except Exception as exc:values,report=({} if d["source"]!="tickertick" else []),error(exc)
    (path/"result.json").write_text(json.dumps([values,report],default=str))

if __name__=="__main__":main()
