"""Optional same-session clinical and corporate disclosures. No paid APIs or models."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import json
import re
import time
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from xml.etree import ElementTree as ET
from difflib import SequenceMatcher

from bs4 import BeautifulSoup
from monthly import CENTRAL
from sec_access import SecBudget
from wire_probe import Client as WireClient, collect_bulk, apply_bulk_events, url_key

CLINICAL = ("clinical_trial_updates", "trial_phase_changes", "trial_status_changes",
            "results_posted", "upcoming_trial_milestones", "active_clinical_trial_catalyst_count")
CORPORATE = ("earnings_guidance", "corporate_actions", "dilution_financing",
             "contracts_awards", "partnerships", "insider_activity",
             "institutional_activist_activity", "regulatory_legal")
NEW_FIELDS = CLINICAL + CORPORATE
COUNT = CLINICAL[-1]
CT = "https://clinicaltrials.gov"
SEC = "https://www.sec.gov"
# Public feeds are rolling samples, never assumed to be exhaustive.
FEEDS = {
    "GlobeNewswire": ("https://www.globenewswire.com/RssFeed/orgclass/1",
                      *("https://www.globenewswire.com/RssFeed/subjectcode/" + str(n)
                        for n in (7, 13, 17, 22, 24, 25, 27, 29, 59, 73))),
    "Business Wire": tuple("https://feed.businesswire.com/rss/home/?rss=" + x for x in
                           ("G1QFDERJXkJeGVtWXQ==", "G1QFDERJXkJeGVtWWA==",
                            "G1QFDERJXkJeEF9YXA==", "G1QFDERJXkJeEFpQWg==", "G1QFDERJXkJeEFtRWA==")),
    "PR Newswire": ("https://www.prnewswire.com/rss/news-releases-list.rss",),
}
# ACCESS has no verified open wire-wide feed; do not scrape or bypass its access controls.
RULES = {
    "earnings_guidance": r"\b(?:reports? (?:first|second|third|fourth|quarterly|annual|fiscal|full.year|q[1-4])|financial results|earnings results|(?:raises?|cuts?|lowers?|withdraws?|updates?|reaffirms?|issues?) (?:\w+ ){0,5}(?:guidance|outlook))\b",
    "corporate_actions": r"\b(?:merger|acquisition|acquires?|buyout|tender offer|spin.off|going.private|reverse stock split|stock split|divestiture|bankruptcy)\b",
    "dilution_financing": r"\b(?:registered direct|private placement|public offering|secondary offering|at.the.market offering|shelf registration|financing agreement|convertible (?:notes?|debt)|equity financing|warrant exercise|credit facility)\b",
    "contracts_awards": r"\b(?:contracts?|purchase orders?|supply agreement|contract awards?|government awards?)\b",
    "partnerships": r"\b(?:partnership|collaboration agreement|strategic alliance|joint venture|licensing agreement|license agreement|partners with)\b",
    "insider_activity": r"\b(?:insider (?:buying|purchase|sale|selling)|(?:ceo|cfo|director) (?:buys|purchases|sells) shares)\b",
    "institutional_activist_activity": r"\b(?:activist investor|activist stake|schedule 13[DG]|institutional stake|beneficial ownership)\b",
    "regulatory_legal": r"\b(?:FDA (?:approval|clearance|rejects?|approves?|decision)|regulatory (?:approval|clearance|decision|action)|lawsuit|litigation|court ruling|judgment|settlement agreement|patent (?:grant|granted|issuance)|SEC investigation|delisting notice)\b",
}
SCHEDULE_ONLY = re.compile(r"\b(?:to (?:report|announce|release) (?:its |the )?(?:\w+ ){0,5}(?:results|earnings)|earnings (?:date|call|conference)|conference call to discuss|webcast to discuss)\b", re.I)


def normalize(name):
    s = re.sub(r"[^a-z0-9]+", " ", str(name or "").casefold()).strip()
    return re.sub(r"(?:\s+(?:inc|incorporated|corp|corporation|ltd|limited|llc|plc|company|co|sa|ag|nv))+$", "", s).strip()


def identities(stocks):
    names, tickers = defaultdict(set), defaultdict(set)
    for symbol, row in stocks.items():
        ticker = symbol.rsplit(":", 1)[-1].upper()
        tickers[ticker].add(symbol)
        name = normalize(row.get("description"))
        if len(name) >= 4:
            names[name].add(symbol)
    return names, tickers


def company_match(name, names):
    matches = names.get(normalize(name), set())
    if len(matches) == 1:
        return next(iter(matches))
    # Explicitly named parent only; never guess subsidiaries by fuzzy names.
    parent = re.search(r"(?:,\s*a\s+(.+?)\s+company|(?:a\s+)?subsidiary of\s+(.+?))\s*[.)]*$", str(name or ""), re.I)
    if parent:
        matches = names.get(normalize(parent.group(1) or parent.group(2)),set())
        if len(matches)==1:
            return next(iter(matches))
    return None


def headline_matches(title, text, names, tickers):
    # Exchange-labelled ticker or unique full company name in the title.
    explicit = set()
    for ticker in re.findall(r"\b(?:NASDAQ|NYSE(?: AMERICAN)?|AMEX)\s*[:：]\s*([A-Z][A-Z0-9.\-]{0,9})\b", text, re.I):
        matches = tickers.get(ticker.upper(), set())
        if len(matches) == 1:
            explicit.update(matches)
    title = " " + normalize(title) + " "
    named = {next(iter(symbols)) for name, symbols in names.items()
             if len(symbols) == 1 and len(name) >= 5 and " " + name + " " in title
             and (" " in name or title.startswith(" " + name + " "))}
    return explicit | named


def categories(title):
    result = [field for field, rule in RULES.items() if re.search(rule, title, re.I)]
    if SCHEDULE_ONLY.search(title) and "earnings_guidance" in result:
        result.remove("earnings_guidance")
    # Meetings, conferences and product releases alone are not catalysts.
    return result


def stamp(text):
    try:
        value = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        try:
            value = parsedate_to_datetime(str(text))
        except (ValueError, TypeError, OverflowError):
            return None
    return value if value and value.utcoffset() is not None else None


def same_day(value, day, cutoff):
    dt = stamp(value)
    return bool(dt and dt.astimezone(CENTRAL).date() == day and dt <= cutoff)


def plain(value):
    return " ".join(BeautifulSoup(unescape(value or ""), "html.parser").get_text(" ", strip=True).split())


def text_of(node, name):
    return next((child.text or "" for child in node if child.tag.rsplit("}", 1)[-1] == name), "")


def link_of(node):
    for child in node:
        if child.tag.rsplit("}", 1)[-1] == "link" and child.attrib.get("rel", "alternate") == "alternate":
            return child.attrib.get("href") or child.text or ""
    return ""


def valid_url(url):
    return urlsplit(url).scheme in {"http","https"} and bool(urlsplit(url).hostname)


class Budget:
    def __init__(self, seconds=180):
        self.deadline = time.monotonic() + seconds
        self.last_sec = 0

    def get(self, url):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("supplemental time budget exhausted")
        host = urlsplit(url).hostname or ""
        sec = host == "sec.gov" or host.endswith(".sec.gov")
        if sec:
            delay = max(0, .3 - (time.monotonic() - self.last_sec))
            if delay >= remaining:
                raise TimeoutError("SEC time budget exhausted")
            time.sleep(delay)
            self.last_sec = time.monotonic()
        # The public repository is the contact, not a private email address.
        agent = "Daily Screener research (https://github.com/carsourcekc-art/AI-Screener-)" if sec else "Daily Screener public research"
        with urlopen(Request(url, headers={"User-Agent": agent, "Accept": "*/*"}), timeout=min(8, max(.1, remaining))) as response:
            data = response.read(12_000_001)
        if len(data) > 12_000_000:
            raise ValueError("source response exceeded size limit")
        return data

    def json(self, url):
        return json.loads(self.get(url))


def event(posted, title, url, source, identifier=None, **detail):
    return {"posted": posted, "title": title, "url": url, "source": source,
            **({"id": identifier} if identifier else {}), **detail}


def add(output, symbol, field, item):
    rows = output[symbol].setdefault(field, [])
    # Exact ID and near-identical titles only; never merge all same-day events indiscriminately.
    for old in rows:
        same_id = item.get("id") and item.get("id") == old.get("id")
        same_title = (item["source"] != "ClinicalTrials.gov" and old["source"] != "ClinicalTrials.gov"
                      and item["source"] != "SEC EDGAR" and old["source"] != "SEC EDGAR"
                      and len(normalize(item["title"])) > 20
                      and SequenceMatcher(None, normalize(item["title"]), normalize(old["title"])).ratio() >= .92)
        # A filing and a press release can describe the same event with different
        # titles. Merge only when the filing evidence actually contains the
        # release's distinctive words, never solely by date and category.
        def specific_words(text):
            return {w for w in normalize(text).split() if len(w)>3 and w not in
                    {"company","announces","announced","reports","reported","entered","agreement","corporation"}}
        corroborated = False
        if (old["source"]=="SEC EDGAR") != (item["source"]=="SEC EDGAR"):
            filing, release = (old,item) if old["source"]=="SEC EDGAR" else (item,old)
            headline_words = specific_words(release["title"])
            evidence_words = specific_words(filing.get("detail"))
            if len(headline_words)>=5 and len(headline_words & evidence_words)/len(headline_words)>=.85:
                corroborated = True
        # Same Business Wire release ID survives title/slug and tracking changes.
        wire_id = url_key(item["url"]) if item["source"] == old["source"] == "Business Wire" else ""
        same_wire = wire_id.startswith("businesswire:") and wire_id == url_key(old["url"])
        if same_id or item["url"] == old["url"] or same_title or corroborated or same_wire:
            if item["url"] != old["url"] or item.get("via") and item.get("via") != old.get("via"):
                sources = old.setdefault("also_reported_by", [])
                evidence = {"source": item["source"], "url": item["url"], "posted": item["posted"], "title":item["title"]}
                if item.get("via"):
                    evidence["via"] = item["via"]
                if evidence not in sources:
                    sources.append(evidence)
            return
    rows.append(item)


def clinical_post(study, key):
    return study.get("protocolSection", {}).get("statusModule", {}).get(key, {}).get("date")


def clinical_prior(client, nct, day):
    # History API is an optional, undocumented site endpoint. Verify the prior
    # version's actual public posting date, not the version's submission date.
    base = f"{CT}/api/int/studies/{nct}"
    changes = client.json(base + "?history=true")["history"]["changes"]
    version = max(int(row["version"]) for row in changes)
    for index in range(version - 1, max(-1, version - 8), -1):
        previous = client.json(f"{base}/history/{index}")["study"]
        posted = clinical_post(previous, "lastUpdatePostDateStruct")
        if index == 0 and not posted:
            posted = clinical_post(previous, "studyFirstPostDateStruct")
        if (previous.get("protocolSection", {}).get("identificationModule", {}).get("nctId") == nct
                and posted and posted < day.isoformat()):
            return previous
    raise ValueError("prior public version not verified")


def clinical_events(study, prior, day):
    p = study["protocolSection"]
    status = p["statusModule"]
    nct = p["identificationModule"]["nctId"]
    today = day.isoformat()
    first = clinical_post(study, "studyFirstPostDateStruct") == today
    if clinical_post(study, "lastUpdatePostDateStruct") != today:
        return {}
    common = {"nct_id": nct, "study_title": p["identificationModule"].get("briefTitle", "")}
    def make(title, **detail):
        return event(today, title, f"{CT}/study/{nct}", "ClinicalTrials.gov", nct, **common, **detail)
    phase = p.get("designModule", {}).get("phases", [])
    current_status = status.get("overallStatus")
    out = {CLINICAL[0]: make("New trial registration" if first else "Trial record updated", phase=phase, status=current_status)}
    if prior:
        old = prior["protocolSection"]
        old_status = old["statusModule"]
        old_phase = old.get("designModule", {}).get("phases", [])
        if phase and old_phase and sorted(phase) != sorted(old_phase):
            out[CLINICAL[1]] = make("Trial phase changed", previous=old_phase, current=phase)
        if current_status and old_status.get("overallStatus") and current_status != old_status["overallStatus"]:
            out[CLINICAL[2]] = make("Trial status changed", previous=old_status["overallStatus"], current=current_status,
                                    reason=status.get("whyStopped"))
    if study.get("hasResults") and clinical_post(study, "resultsFirstPostDateStruct") == today:
        out[CLINICAL[3]] = make("Results first posted")
    if first or prior:
        milestones = []
        old_status = prior["protocolSection"]["statusModule"] if prior else {}
        for key, label in (("primaryCompletionDateStruct", "primary completion"), ("completionDateStruct", "study completion")):
            current = status.get(key, {})
            when = current.get("date", "")
            if (when and current.get("type") == "ESTIMATED" and when > today[:len(when)]
                    and current != old_status.get(key, {})):
                milestones.append({"type": label, "date": when, "precision": "day" if len(when)==10 else "month" if len(when)==7 else "year", "estimated": True})
        if milestones:
            out[CLINICAL[4]] = make("New or revised estimated milestone", milestones=milestones)
    return out


def compact_trial(study):
    p = study["protocolSection"]
    status = p["statusModule"]
    return {"protocolSection":{"identificationModule":{"nctId":p["identificationModule"]["nctId"]},
        "designModule":{"phases":p.get("designModule",{}).get("phases",[])},
        "statusModule":{k:status[k] for k in ("lastUpdatePostDateStruct","studyFirstPostDateStruct",
            "overallStatus","primaryCompletionDateStruct","completionDateStruct") if k in status}}}


def previous_registry_day(day):
    prior = day - timedelta(days=1)
    while prior.weekday() >= 5:
        prior -= timedelta(days=1)
    return prior


def collect_clinical(client, day, names, output, prior_state=None):
    # A successful empty response is not proof of zero when the public daily
    # refresh is stale or has not yet occurred.
    prior_state = prior_state or {}
    baseline = dict(prior_state.get("studies", {}))
    next_state = {"as_of":prior_state.get("as_of"), "studies":baseline}
    raw_refresh = client.json(CT + "/api/v2/version").get("dataTimestamp")
    try:
        refresh_day = datetime.fromisoformat(raw_refresh.replace("Z","+00:00")).date()
    except (AttributeError, ValueError):
        refresh_day = None
    if refresh_day is None or refresh_day < day:
        return {"status":"stale_or_unverified_refresh","refresh":raw_refresh}, False, set(), next_state
    # Only assert a comparison after an unbroken prior registry-day capture.
    continuous = prior_state.get("as_of") == previous_registry_day(day).isoformat()
    if not continuous:
        # No carry-forward across missing registry weekdays; older baselines
        # could conceal an intermediate change.
        baseline.clear()
    history_available = True
    failed_current = False
    matched = set()
    uncertain = set()
    scanned = 0
    token = None
    complete = False
    date = day.isoformat()
    for _ in range(20):
        params = {"filter.advanced": f"AREA[LastUpdatePostDate]RANGE[{date},{date}]", "pageSize": 100,
                  "fields": "NCTId,LeadSponsorName,CollaboratorName,LastUpdatePostDate"}
        if token:
            params["pageToken"] = token
        data = client.json(CT + "/api/v2/studies?" + urlencode(params))
        for study in data["studies"]:
            scanned += 1
            p = study["protocolSection"]
            sponsor = p.get("sponsorCollaboratorsModule", {})
            symbols = {company_match(sponsor.get("leadSponsor", {}).get("name"), names)}
            symbols.update(company_match(x.get("name"), names) for x in sponsor.get("collaborators", []))
            symbols.discard(None)
            if not symbols or clinical_post(study, "lastUpdatePostDateStruct") != date:
                continue
            nct = p["identificationModule"]["nctId"]
            if not re.fullmatch(r"NCT\d{8}", nct):
                continue
            matched.update(symbols)
            # Retrieve full official study data only for relevant issuers.
            try:
                full = client.json(f"{CT}/api/v2/studies/{nct}")
                if (clinical_post(full, "lastUpdatePostDateStruct") != date or
                        full.get("protocolSection", {}).get("identificationModule", {}).get("nctId") != nct):
                    uncertain.update(symbols)
                    failed_current = True
                    continue
            except Exception:
                uncertain.update(symbols)
                failed_current = True
                continue
            prior = None
            if clinical_post(full, "studyFirstPostDateStruct") != date:
                candidate = baseline.get(nct) if continuous else None
                old_posted = clinical_post(candidate, "lastUpdatePostDateStruct") if candidate else None
                if candidate and old_posted and old_posted < date:
                    prior = candidate
                elif history_available:
                    try:
                        prior = clinical_prior(client, nct, day)
                    except Exception as exc:
                        # A denial from the undocumented historical endpoint is
                        # not retried across every trial.
                        from urllib.error import HTTPError
                        if isinstance(exc, HTTPError) and exc.code in (401,403,429):
                            history_available = False
                        uncertain.update(symbols)
                else:
                    uncertain.update(symbols)
            baseline[nct] = compact_trial(full)
            for field, item in clinical_events(full, prior, day).items():
                for symbol in symbols:
                    add(output, symbol, field, item)
        token = data.get("nextPageToken")
        if not token:
            complete = True
            break
    seed_status = "not_needed"
    if complete and not failed_current and refresh_day == day and not continuous:
        seed_status = "partial"
        try:
            seed_token = None
            lower = (day - timedelta(days=7)).isoformat()
            upper = (day - timedelta(days=1)).isoformat()
            for _ in range(4):
                params = {"filter.advanced":f"AREA[LastUpdatePostDate]RANGE[{lower},{upper}]",
                    "pageSize":500,"fields":"NCTId,LeadSponsorName,CollaboratorName,LastUpdatePostDate,StudyFirstPostDate,OverallStatus,Phase,PrimaryCompletionDate,PrimaryCompletionDateType,CompletionDate,CompletionDateType"}
                if seed_token:
                    params["pageToken"] = seed_token
                data = client.json(CT + "/api/v2/studies?" + urlencode(params))
                for record in data["studies"]:
                    p = record["protocolSection"]
                    sponsor = p.get("sponsorCollaboratorsModule",{})
                    related = [sponsor.get("leadSponsor",{})] + sponsor.get("collaborators",[])
                    nct = p["identificationModule"]["nctId"]
                    published = clinical_post(record,"lastUpdatePostDateStruct")
                    if (nct not in baseline and published and lower<=published<=upper
                            and any(company_match(x.get("name"),names) for x in related)):
                        baseline[nct] = compact_trial(record)
                seed_token = data.get("nextPageToken")
                if not seed_token:
                    seed_status = "complete"
                    break
        except Exception:
            seed_status = "partial_or_unavailable"
    # Only carry forward coverage continuity when the assigned day's registry
    # publication was the current refresh, every page completed and all matched
    # study reads succeeded. A later refresh may obscure intervening versions.
    if complete and not failed_current and refresh_day == day:
        next_state["as_of"] = date
    else:
        next_state["as_of"] = None
    complete = complete and refresh_day == day
    return {"status": "complete" if complete and not uncertain and not failed_current else "partial",
            "refresh":raw_refresh,"scanned": scanned,"matched_issuers":len(matched),
            "history_unverified":len(uncertain),"history_endpoint_available":history_available,
            "baseline_records":len(baseline),"baseline_seed":seed_status}, complete, uncertain, next_state


def collect_feed(client, url, provider, day, cutoff, names, tickers, output):
    root = ET.fromstring(client.get(url))
    entries = [n for n in root.iter() if n.tag.rsplit("}", 1)[-1] in {"item", "entry"}]
    seen, accepted, oldest = 0, 0, None
    for node in entries:
        posted = text_of(node, "pubDate") or text_of(node, "published") or text_of(node, "date")
        dt = stamp(posted)
        if not dt:
            continue
        local = dt.astimezone(CENTRAL).date()
        oldest = min(oldest, local) if oldest else local
        if not same_day(posted, day, cutoff):
            continue
        seen += 1
        title = plain(text_of(node, "title"))
        link = link_of(node).strip()
        if not title or not valid_url(link):
            continue
        fields = categories(title)
        if not fields:
            continue
        body = plain(text_of(node, "description") or text_of(node, "summary"))[:1200]
        symbols = headline_matches(title, title + " " + body, names, tickers)
        for symbol in symbols:
            for field in fields:
                add(output, symbol, field, event(dt.isoformat(), title, link, provider))
                accepted += 1
    return {"status": "sampled" if entries else "empty_feed", "entries":len(entries),
            "same_day":seen, "matched":accepted, "oldest_date":str(oldest) if oldest else None,
            "window_may_be_truncated":oldest is None or oldest >= day}


def sec_item_fields(form, summary):
    result = set()
    base = form.removesuffix("/A")
    if base in {"4", "5"}:
        result.add("insider_activity")
    elif base in {"SC 13D", "SC 13G", "SCHEDULE 13D", "SCHEDULE 13G"}:
        result.add("institutional_activist_activity")
    elif base in {"S-1", "S-3", "F-1", "F-3", "424B3", "424B5"}:
        result.add("dilution_financing")
    elif base == "8-K":
        items = set(re.findall(r"\b(?:Item\s*)?([1-9]\.\d{2})\b", summary, re.I))
        if "2.02" in items:
            result.add("earnings_guidance")
        if items & {"1.03", "2.01"}:
            result.add("corporate_actions")
        if items & {"2.03", "3.02"}:
            result.add("dilution_financing")
        if "3.01" in items:
            result.add("regulatory_legal")
    return result


def sec_document(client, link, form):
    if urlsplit(link).scheme != "https" or urlsplit(link).hostname != "www.sec.gov" or not urlsplit(link).path.startswith("/Archives/"):
        return ""
    page = BeautifulSoup(client.get(link), "html.parser")
    for row in page.select("table tr"):
        cells = row.find_all("td")
        if len(cells) < 4 or cells[3].get_text(strip=True) != form:
            continue
        a = cells[2].find("a", href=True)
        if not a:
            continue
        target = urljoin(link, a["href"])
        if "/ix?doc=" in target or "/ixviewer/doc/action?doc=" in target:
            target = SEC + target.split("doc=", 1)[1]
        if urlsplit(target).scheme == "https" and urlsplit(target).hostname == "www.sec.gov" and urlsplit(target).path.startswith("/Archives/"):
            return plain(client.get(target).decode("utf-8", errors="replace"))[:120000]
    return ""


def collect_sec(client, day, cutoff, tickers, output):
    mapping = client.json(SEC + "/files/company_tickers.json")
    by_cik = defaultdict(set)
    for row in mapping.values():
        by_cik[str(int(row["cik_str"]))].update(tickers.get(row["ticker"].upper(), set()))
    seen = set()
    processed = 0
    failures = 0
    capped = []
    failed_forms = {}
    documents = []
    stop = False
    # Fetch form metadata first. Expensive document reads are deferred until
    # afterward so agreement enrichment cannot starve insider/ownership feeds.
    for form in ("8-K", "4", "SCHEDULE 13D", "SCHEDULE 13G", "6-K", "S-1", "S-3", "F-1", "F-3", "424B3", "424B5"):
        if stop:
            break
        finished = False
        for page in range(10):
            params = {"action":"getcurrent", "type":form, "owner":"include", "start":page*100, "count":100, "output":"atom"}
            try:
                root = ET.fromstring(client.get(SEC + "/cgi-bin/browse-edgar?" + urlencode(params)))
            except Exception as exc:
                failed_forms[form] = type(exc).__name__
                stop = getattr(client, "stopped", False) or isinstance(exc, TimeoutError) or isinstance(exc, HTTPError) and exc.code in {401,403,429}
                break
            entries = [n for n in root if n.tag.rsplit("}",1)[-1]=="entry"]
            if not entries:
                finished = True
                break
            older = False
            for node in entries:
                posted = text_of(node, "updated")
                dt = stamp(posted)
                if dt and dt.astimezone(CENTRAL).date() < day:
                    older = True
                if not same_day(posted, day, cutoff):
                    continue
                title = text_of(node, "title")
                match = re.search(r"^(.+?) - (.+) \((\d{1,10})\) \(([^)]+)\)", title)
                link = link_of(node)
                if not match or not valid_url(link):
                    continue
                actual, issuer, cik, role = match.groups()
                base = actual.removesuffix("/A")
                if base in {"4","5"} and role.casefold() != "issuer":
                    continue
                if base in {"SC 13D","SC 13G","SCHEDULE 13D","SCHEDULE 13G"} and role.casefold() != "subject":
                    continue
                symbols = by_cik.get(str(int(cik)), set())
                if len(symbols) != 1:
                    continue
                symbol = next(iter(symbols))
                if (symbol,link) in seen:
                    continue
                seen.add((symbol,link))
                summary = plain(text_of(node,"summary"))
                fields = sec_item_fields(actual, summary)
                for field in fields:
                    add(output, symbol, field, event(dt.isoformat(), f"{actual}: {issuer}", link, "SEC EDGAR",
                        identifier=link, form=actual, filing_summary=summary[:600],
                        registration_only=(base in {"S-1","S-3","F-1","F-3"})))
                if base=="6-K" or base=="8-K" and re.search(r"\b(?:1\.0[12]|2\.0[123]|3\.0[12]|7\.01|8\.01)\b",summary):
                    documents.append((symbol,actual,issuer,link,dt,summary))
                processed += 1
            if older or len(entries)<100:
                finished = True
                break
        if not finished:
            capped.append(form)
    checked = 0
    if not stop:
        for symbol, actual, issuer, link, dt, summary in documents:
            base = actual.removesuffix("/A")
            try:
                doc = sec_document(client, link, actual)
                checked += 1
                if not doc:
                    failures += 1
                    continue
                sections = re.split(r"(?i)\bItem\s+([1-9]\.\d{2})\b", doc)
                pairs = list(zip(sections[1::2],sections[2::2])) if len(sections)>1 else [("8.01",doc[:9000])] if base=="6-K" else []
                evidence = {}
                for code, section in pairs:
                    if code not in {"1.01","1.02","2.01","2.02","2.03","3.01","3.02","7.01","8.01"}:
                        continue
                    for sentence in re.split(r"(?<=[.!?])\s+",section[:3500]):
                        if not re.search(r"\b(entered|signed|executed|announced|awarded|approved|received|terminated|completed|filed|reported|raised|lowered|granted|settled|dismissed|agreed|issued)\b",sentence,re.I):
                            continue
                        for field in categories(sentence):
                            if field not in {"insider_activity","institutional_activist_activity"}:
                                evidence.setdefault(field,sentence[:350])
                for field, detail in evidence.items():
                    existing = next((item for item in output[symbol].get(field,[]) if item.get("id")==link),None)
                    if existing:
                        existing["detail"] = detail
                    else:
                        add(output,symbol,field,event(dt.isoformat(),f"{actual}: {issuer}",link,"SEC EDGAR",
                            identifier=link,form=actual,filing_summary=summary[:600],detail=detail))
            except Exception as exc:
                failures += 1
                if getattr(client, "stopped", False) or isinstance(exc,TimeoutError) or isinstance(exc,HTTPError) and exc.code in {401,403,429}:
                    break
    return {"status":"partial" if capped or failed_forms or failures or checked<len(documents) else "sampled",
            "matched_filings":processed,"unreadable_documents":failures,"documents_read":checked,
            "documents_queued":len(documents),"capped_forms":capped,"failed_forms":failed_forms}


def collect_daily(stocks, news, day, cutoff, *, client=None, prior_state=None):
    names, tickers = identities(stocks)
    output = defaultdict(dict)
    report = {}
    clinical_complete = False
    uncertain = set()
    next_state = prior_state or {}
    # Independent budgets prevent one optional source from blocking another or the core run.
    try:
        report["ClinicalTrials.gov"], clinical_complete, uncertain, next_state = collect_clinical(client or Budget(70), day, names, output, prior_state)
    except Exception as exc:
        report["ClinicalTrials.gov"] = {"status":"unavailable_or_partial", "error":type(exc).__name__, **({"http_status":exc.code} if isinstance(exc,HTTPError) else {})}
    sec_client = client or SecBudget(180)
    try:
        report["SEC EDGAR"] = collect_sec(sec_client, day, cutoff, tickers, output)
    except Exception as exc:
        report["SEC EDGAR"] = {"status":"unavailable_or_partial", "error":type(exc).__name__, **({"http_status":exc.code} if isinstance(exc,HTTPError) else {})}
    if isinstance(sec_client, SecBudget):
        report["SEC EDGAR"]["request_stats"] = sec_client.stats()
    for provider, urls in FEEDS.items():
        results = []
        feed_client = client or Budget(25)
        for url in urls:
            try:
                results.append(collect_feed(feed_client, url, provider, day, cutoff, names, tickers, output))
            except Exception as exc:
                results.append({"status":"unavailable", "error":type(exc).__name__,
                                **({"http_status":exc.code} if isinstance(exc,HTTPError) else {})})
                if isinstance(exc, TimeoutError) or isinstance(exc,HTTPError) and exc.code in {401,403,429}:
                    break
        report[provider] = {"feeds":results, "status":"sampled" if any(x["status"]=="sampled" for x in results) else "unavailable"}
    # Keep all direct feeds. Bulk supplements them; it never controls whether
    # core output is published and never asserts zero events on partial coverage.
    try:
        bulk_rows, bulk_report = collect_bulk(client or WireClient(180), day, cutoff)
        report["PressReleaseFeed"] = bulk_report
        bulk_report["matched_tickers"] = apply_bulk_events(bulk_rows, day, cutoff, names, tickers, output)
    except Exception as exc:
        report["PressReleaseFeed"] = {"status":"unavailable_or_partial", "error":type(exc).__name__,
                                      **({"http_status":exc.code} if isinstance(exc,HTTPError) else {})}
    bulk_report = report["PressReleaseFeed"]
    access_count = bulk_report.get("counts",{}).get("ACCESS Newswire",0)
    report["ACCESS Newswire"] = {"status":"sampled_via_bulk" if access_count else "unavailable_or_partial",
                                 "direct_status":"not_configured", "bulk_count":access_count,
                                 "bulk_status":bulk_report["status"]}
    # Reuse already collected headlines without another network request or altering old counts.
    for symbol, data in news.items():
        if symbol not in stocks:
            continue
        for story in data.get("articles", []):
            posted, url, title = story.get("published"), story.get("url"), story.get("title")
            if not title or not url or not valid_url(url) or not same_day(posted, day, cutoff):
                continue
            for field in categories(title):
                add(output, symbol, field, event(posted,title,url,story.get("publisher") or "TradingView"))
    # Count distinct trials with a substantive same-day catalyst, not all active trials.
    # An unverified comparison cannot produce a false zero.
    unique_names = {next(iter(s)) for s in names.values() if len(s)==1}
    for symbol in unique_names:
        if clinical_complete and symbol not in uncertain:
            row = output[symbol]
            ids = {x["nct_id"] for field in CLINICAL[1:5] for x in row.get(field, [])}
            ids.update(x["nct_id"] for x in row.get(CLINICAL[0], []) if x["title"]=="New trial registration")
            row[COUNT] = len(ids)
    return dict(output), report, next_state
