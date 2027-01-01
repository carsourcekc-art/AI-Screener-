"""Reusable public wire collector and isolated comparison; never publishes stocks."""
import argparse
import csv
from datetime import date, datetime, time as daytime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import json
from pathlib import Path
import re
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

CENTRAL = ZoneInfo("America/Chicago")
BASE = "https://pressreleasefeed.org/api/v1"
PROVIDERS = {"businesswire": "Business Wire", "prnewswire": "PR Newswire",
             "accessnewswire": "ACCESS Newswire", "accesswire": "ACCESS Newswire",
             "globenewswire": "GlobeNewswire"}
BW = "Business Wire"
# Exactly the current direct production topic feeds, without changing production.
BW_FEEDS = tuple("https://feed.businesswire.com/rss/home/?rss=" + x for x in
                 ("G1QFDERJXkJeGVtWXQ==", "G1QFDERJXkJeGVtWWA==",
                  "G1QFDERJXkJeEF9YXA==", "G1QFDERJXkJeEFpQWg==", "G1QFDERJXkJeEFtRWA=="))


def norm(value):
    return " ".join(re.findall(r"[a-z0-9]+", unescape(str(value or "")).casefold()))


def provider(value):
    name = norm(value)
    exact = PROVIDERS.get(name.replace(" ", ""))
    if exact:
        return exact
    # Catalog may distinguish regional editions by suffix. Only accept the
    # four explicit brands, not arbitrary "newswire" names.
    for label, canonical in (("pr newswire","PR Newswire"),("prnewswire","PR Newswire"),
                             ("globe newswire","GlobeNewswire"),("globenewswire","GlobeNewswire"),
                             ("access newswire","ACCESS Newswire"),("accesswire","ACCESS Newswire"),
                             ("business wire","Business Wire"),("businesswire","Business Wire")):
        if name.startswith(label + " "):
            return canonical
    return None


def stamp(value):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = parsedate_to_datetime(str(value))
        except (ValueError, TypeError, OverflowError):
            return None
    return dt if dt and dt.utcoffset() is not None else None


def day_window(day):
    start = datetime.combine(day, daytime.min, CENTRAL)
    end = datetime.combine(day + timedelta(days=1), daytime.min, CENTRAL)
    return start, end


def inside(dt, day, cutoff):
    start, end = day_window(day)
    return dt is not None and start <= dt < end and dt <= cutoff


def url_key(url):
    p = urlsplit(str(url or ""))
    if p.scheme not in {"http","https"} or not p.hostname:
        return ""
    # Business Wire release ID is stable even when its headline slug changes.
    if p.hostname == "businesswire.com" or p.hostname.endswith(".businesswire.com"):
        m = re.search(r"/news/home/(\d+)(?:/|$)", p.path)
        if m:
            return "businesswire:" + m.group(1)
    return p.hostname.removeprefix("www.") + p.path.rstrip("/")


class Client:
    def __init__(self, seconds=180):
        self.deadline = time.monotonic() + seconds
        self.next_request = 0
        self.requests = 0
        self.retries = 0

    def _get_once(self, url):
        wait = max(0, self.next_request - time.monotonic())
        if time.monotonic() + wait >= self.deadline:
            raise TimeoutError("wire probe time budget exhausted")
        time.sleep(wait)
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("wire probe time budget exhausted")
        self.requests += 1
        self.next_request = time.monotonic() + .5
        with urlopen(Request(url, headers={"User-Agent":"Daily Screener research (https://github.com/carsourcekc-art/AI-Screener-)","Accept":"*/*"}), timeout=min(10, remaining)) as response:
            data = response.read(8_000_001)
        if len(data) > 8_000_000:
            raise ValueError("response too large")
        return data

    def get(self, url):
        # At most one retry per request. Never rotate IPs or retry access denial.
        for attempt in range(2):
            try:
                return self._get_once(url)
            except HTTPError as exc:
                if attempt or exc.code not in {429, 500, 502, 503, 504}:
                    raise
                delay = 15 if exc.code == 429 else 5
                retry = exc.headers.get("Retry-After") if exc.headers else None
                if retry:
                    try:
                        delay = max(delay, int(retry))
                    except ValueError:
                        try:
                            dt = parsedate_to_datetime(retry)
                            delay = max(delay, (dt-datetime.now(timezone.utc)).total_seconds())
                        except (ValueError, TypeError, OverflowError):
                            pass
                exc.close()
                if time.monotonic() + delay >= self.deadline:
                    raise
            except (URLError, TimeoutError):
                delay = 5
                if attempt or time.monotonic() + delay >= self.deadline:
                    raise
            self.retries += 1
            time.sleep(delay)

    def json(self, url):
        return json.loads(self.get(url))


def error(exc):
    return {"error":type(exc).__name__, "http_status":getattr(exc,"code",None)}


def collect_bulk(client, day, cutoff, *, selected=None):
    rows, report = [], {"status":"partial","pages":0,"reported_total":None,"invalid":0}
    seen = set()
    try:
        if selected is None:
            publishers = client.json(BASE + "/publishers")["data"]
            slugs = {}
            for x in publishers:
                source = provider(x.get("name")) or provider(x.get("slug"))
                if source and x.get("slug"):
                    slugs[x["slug"]] = source
        else:
            slugs = selected
        report["publishers"] = slugs
        report["missing_publishers"] = sorted(set(PROVIDERS.values()) - set(slugs.values())) if selected is None else []
        if not slugs:
            raise ValueError("no target publishers found")
        start, end = day_window(day)
        # Use the API's documented UTC whole-second timestamps. Round the upper
        # bound up so subsecond releases are never lost; inside() enforces the
        # actual cutoff and excludes the next Central day.
        upper = min(end, cutoff).astimezone(timezone.utc)
        if upper.microsecond:
            upper = upper.replace(microsecond=0) + timedelta(seconds=1)
        utc = lambda dt: dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        params = {"publisher":",".join(sorted(slugs)), "since":utc(start),
                  "until":utc(upper), "per_page":100}
        for page in range(1,501):
            result = client.json(BASE+"/releases?"+urlencode(dict(params,page=page)))
            entries, meta = result["data"], result["meta"]
            total = meta["total"]
            if not isinstance(total,int) or total < 0 or meta["page"]!=page or meta["per_page"]!=100:
                raise ValueError("invalid pagination metadata")
            if report["reported_total"] is None:
                report["reported_total"] = total
            elif total != report["reported_total"]:
                raise ValueError("daily result count changed during page scan")
            report["pages"] = page
            if len(entries)>100:
                raise ValueError("oversize page")
            for x in entries:
                identifier = x["id"]
                if not identifier or identifier in seen:
                    raise ValueError("duplicate or missing page ID")
                seen.add(identifier)
                dt = stamp(x.get("published_at"))
                source = slugs.get(x.get("publisher",{}).get("slug"))
                if not dt or not source or not x.get("title") or not url_key(x.get("url")):
                    report["invalid"] += 1
                    continue
                if not inside(dt,day,cutoff):
                    continue
                rows.append({"id":identifier,"source":source,"posted":dt.isoformat(),
                             "title":x["title"],"url":x["url"],"company":x.get("company"),
                             "tickers":x.get("tickers") or [],"summary":x.get("summary") or ""})
            if len(seen)==total:
                report["status"] = "complete_query" if not report["invalid"] and not report["missing_publishers"] else "partial"
                break
            if len(seen)>total or len(entries)<100:
                raise ValueError("truncated page scan")
        report["retrieved_ids"] = len(seen)
    except Exception as exc:
        report.update(error(exc))
        # A rejected combined filter must not lose all four publishers. Try
        # each known slug once using the same client and existing time budget.
        if (selected is None and getattr(exc, "code", None) == 400
                and report.get("pages") == 0 and len(report.get("publishers", {})) > 1):
            report["combined_http_status"] = 400
            report["publisher_results"] = {}
            report["reported_total"] = 0
            for slug, source in sorted(report["publishers"].items()):
                batch, sub = collect_bulk(client, day, cutoff, selected={slug:source})
                report["publisher_results"][slug] = {k:sub.get(k) for k in
                    ("status", "http_status", "pages", "reported_total")}
                rows.extend(batch)
                report["pages"] += sub["pages"]
                report["invalid"] += sub["invalid"]
                if isinstance(sub["reported_total"], int) and report["reported_total"] is not None:
                    report["reported_total"] += sub["reported_total"]
                else:
                    report["reported_total"] = None
                if sub.get("http_status") in {401,403,429} or sub.get("error") == "TimeoutError":
                    break
            if (len(report["publisher_results"]) == len(report["publishers"])
                    and not report["missing_publishers"]
                    and all(sub["status"] == "complete_query" for sub in report["publisher_results"].values())):
                report["status"] = "complete_query"
                report.pop("http_status", None)
                report.pop("error", None)
    report["requests"] = getattr(client, "requests", None)
    report["retries"] = getattr(client, "retries", None)
    report["counts"] = {p:sum(x["source"]==p for x in rows) for p in sorted(set(PROVIDERS.values()))}
    return rows, report


def value(node, key):
    for child in node:
        if child.tag.rsplit("}",1)[-1] == key:
            return child.text or child.attrib.get("href","")
    return ""


def collect_business_wire(client, day, cutoff):
    rows, feeds = {}, []
    for url in BW_FEEDS:
        try:
            root = ET.fromstring(client.get(url))
            entries = [n for n in root.iter() if n.tag.rsplit("}",1)[-1] in {"item","entry"}]
            times = []
            invalid = 0
            count = 0
            for node in entries:
                dt = stamp(value(node,"pubDate") or value(node,"published") or value(node,"updated"))
                title, link = unescape(value(node,"title")), value(node,"link")
                if not dt or not title or not url_key(link):
                    invalid += 1
                    continue
                times.append(dt)
                if not inside(dt,day,cutoff):
                    continue
                count += 1
                rows[url_key(link)] = {"source":BW,"posted":dt.isoformat(),"title":title,"url":link,
                                       "summary":unescape(value(node,"description")),"tickers":[]}
            feeds.append({"status":"sampled","entries":len(entries),"same_day":count,"invalid":invalid,
                          "oldest":min(times).isoformat() if times else None,
                          "newest":max(times).isoformat() if times else None,
                          "oldest_reaches_prior_day":bool(times and min(times)<day_window(day)[0])})
        except Exception as exc:
            feeds.append({"status":"unavailable",**error(exc)})
            if getattr(exc,"code",None) in {401,403,429}:
                break
    return list(rows.values()), {"status":"rolling_sample","feeds":feeds,"unique_same_day":len(rows)}


def universe(path, day):
    if not path or not Path(path).exists():
        return {}
    with open(path, newline="", encoding="utf-8-sig") as stream:
        return {x["ticker"].upper():x["company"] for x in csv.DictReader(stream)
                if x["trade_date"]==day.isoformat() and x.get("ticker") and x.get("company")}


def matched_tickers(row, companies, *, provider_tickers=False):
    # Count an explicit exchange ticker or a distinctive issuer; no directory filtering.
    # Provider-linked tickers are reported separately, not presumed to identify the issuer.
    text = row["title"]+" "+row.get("summary","")
    explicit = set(re.findall(r"\b(?:NASDAQ|NYSE(?: AMERICAN)?|AMEX)\s*:\s*([A-Z][A-Z0-9.\-]{0,9})\b",text,re.I))
    issuer = norm(row.get("company"))
    title = " "+norm(row["title"])+" "
    def company_name(x):
        return re.sub(r"(?: (?:inc|incorporated|corp|corporation|ltd|limited|llc|plc|company|co|sa|ag|nv))+$","",norm(x))
    inferred = set()
    for ticker,name in companies.items():
        n = company_name(name)
        if len(n)>=5 and ((issuer and company_name(issuer)==n) or
                         (" "+n+" " in title and (" " in n or title.startswith(" "+n+" ")))):
            inferred.add(ticker)
    if provider_tickers:
        explicit.update(row.get("tickers") or [])
    return ({x.upper() for x in explicit} | inferred) & set(companies)


def compare(bulk, direct, companies):
    candidate = [x for x in bulk if x["source"]==BW]
    by_url = {url_key(x["url"]):x for x in candidate}
    titles = {}
    for x in candidate:
        titles.setdefault(norm(x["title"]),[]).append(x)
    matches, missing = [], []
    used = set()
    for x in direct:
        y = by_url.get(url_key(x["url"]))
        method = "original_url"
        if y is None:
            choices = titles.get(norm(x["title"]),[])
            if len(choices)==1:
                y=choices[0]
                method="exact_title"
        if y is not None and y["id"] not in used:
            used.add(y["id"])
            matches.append({"direct":x,"bulk":y,"method":method})
        else:
            missing.append(x)
    extras = [x for x in candidate if x["id"] not in used]
    direct_stocks = set().union(*(matched_tickers(x,companies) for x in direct))
    bulk_stocks = set().union(*(matched_tickers(x,companies) for x in candidate))
    provider_stocks = set().union(*(matched_tickers(x,companies,provider_tickers=True) for x in candidate))
    return {"direct_count":len(direct),"bulk_business_wire_count":len(candidate),
            "match_count":len(matches),"direct_missing":len(missing),"bulk_only":len(extras),
            "sample_recall_percent":round(100*len(matches)/len(direct),2) if direct else None,
            "nano_mid_universe":len(companies),"direct_nano_mid_tickers":sorted(direct_stocks),
            "bulk_nano_mid_tickers":sorted(bulk_stocks),"bulk_provider_linked_tickers":sorted(provider_stocks),
            "direct_nano_mid_missing_in_bulk":sorted(direct_stocks-bulk_stocks),
            "missing":missing,"matches":matches,"bulk_only_rows":extras}


def apply_bulk_events(rows, day, cutoff, names, tickers, output):
    """Apply verified same-day rows using the existing catalyst fields."""
    from daily_events import add, categories, company_match, event, headline_matches
    matched = set()
    for row in rows:
        if not inside(stamp(row["posted"]),day,cutoff):
            continue
        symbols = headline_matches(row["title"], row["title"]+" "+row.get("summary",""), names, tickers)
        issuer = company_match(row.get("company"),names)
        if issuer:
            symbols.add(issuer)
        for symbol in symbols:
            for field in categories(row["title"]):
                add(output,symbol,field,event(row["posted"],row["title"],row["url"],row["source"],
                                              identifier=row["id"],via="PressReleaseFeed"))
                matched.add(symbol)
    return len(matched)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date",type=date.fromisoformat,required=True)
    parser.add_argument("--universe")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    cutoff=datetime.now(timezone.utc)
    # Independent budgets: denial of either source cannot prevent the other.
    direct, bw_report=collect_business_wire(Client(75),args.date,cutoff)
    bulk, bulk_report=collect_bulk(Client(180),args.date,cutoff)
    companies=universe(args.universe,args.date)
    comparison=compare(bulk,direct,companies)
    report={"date":args.date.isoformat(),"cutoff":cutoff.isoformat(),"bulk":bulk_report,
            "business_wire":bw_report,"comparison":comparison,"bulk_rows":bulk,
            "note":"Direct RSS is a rolling sample, not a full-day census. A match is not proof of complete coverage. Empty samples cannot validate coverage."}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print(json.dumps({**{k:v for k,v in report.items() if k!="bulk_rows"},"comparison":{k:v for k,v in comparison.items() if k not in {"missing","matches","bulk_only_rows"}}},indent=2))


if __name__=="__main__":
    main()
