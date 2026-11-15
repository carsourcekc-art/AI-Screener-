"""Dated SEC share counts and equity financing evidence for retained tickers."""
from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
from threading import Event, Lock
import time
from urllib.parse import quote
from zoneinfo import ZoneInfo

import pandas as pd
from requests import RequestException

from .compact import atomic_json, immutable_csv


SHARE_CHANGE_FIELDS = {months: f"Shares Outstanding Change ({months} Months)" for months in (3, 6, 12)}
REPORTED_SHARES = "SEC Reported Shares Outstanding"
DIVIDEND_GROWTH = "Dividend Growth (1 Year)"
EVENT_DATE_FIELDS = {
    "SHELF_REGISTRATION": "Shelf Registration Filing Date",
    "ATM_PROGRAM": "ATM Program Filing Date",
    "OFFERING_ANNOUNCED": "Offering Announced Filing Date",
    "OFFERING_PRICED": "Offering Priced Filing Date",
    "OFFERING_COMPLETED": "Offering Completed Filing Date",
    "WARRANT": "Warrant Filing Date",
    "ACTUAL_ISSUANCE": "Actual Issuance Filing Date",
}
EVENT_AMOUNT_FIELDS = {
    "SHELF_REGISTRATION": "Shelf Registered Amount USD",
    "ATM_PROGRAM": "ATM Program Amount USD",
    "ACTUAL_ISSUANCE": "Actual Shares Issued",
}
SHARE_SUPPLY_FIELDS = (
    DIVIDEND_GROWTH, REPORTED_SHARES, *SHARE_CHANGE_FIELDS.values(),
    *EVENT_DATE_FIELDS.values(), *EVENT_AMOUNT_FIELDS.values(),
)
_POINT_FORMS = {"10-Q", "10-K", "20-F", "40-F"}
_REGISTRATION_FORMS = {"S-3", "S-3ASR", "F-3", "F-3ASR", "S-1", "F-1"}
_PROSPECTUS_FORMS = {"424B2", "424B3", "424B4", "424B5"}
_CURRENT_FORMS = {"8-K", "6-K"}
_EVENT_FORMS = _REGISTRATION_FORMS | _PROSPECTUS_FORMS | _CURRENT_FORMS
_FILING_NAME = re.compile(r"[A-Za-z0-9_.-]+\.html?")
_ACCESSION = re.compile(r"\d{10}-\d{2}-\d{6}")
_ISSUER_TICKER = "https://www.sec.gov/files/company_tickers.json"
_SHARE_BASIS = "Issuer-level shares as originally reported; share changes are not split adjusted"
_EDGAR_TZ = ZoneInfo("America/New_York")


def _date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _number(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def _timestamp(value):
    try:
        stamp = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return stamp.astimezone(timezone.utc) if stamp.tzinfo is not None else None


@dataclass(frozen=True)
class Filing:
    accession: str
    form: str
    filed: date
    accepted: datetime | None
    document: str
    items: str


def _filings(payload, cutoff):
    recent = payload.get("filings", {}).get("recent", {})
    day = cutoff.astimezone(_EDGAR_TZ).date()
    columns = ("accessionNumber", "form", "filingDate", "acceptanceDateTime", "primaryDocument", "items")
    for index, accession in enumerate(recent.get("accessionNumber", [])):
        row = {key: recent[key][index] for key in columns if index < len(recent.get(key, []))}
        filed, accepted = _date(row.get("filingDate")), _timestamp(row.get("acceptanceDateTime"))
        if not filed or not isinstance(accession, str) or not _ACCESSION.fullmatch(accession) or not row.get("form"):
            continue
        if filed <= day and (accepted <= cutoff if accepted else filed < day):
            yield Filing(accession, row["form"], filed, accepted, row.get("primaryDocument") or "", row.get("items") or "")


def _fact_records(payload, namespace, tag, unit, cutoff, filings, *, duration):
    records = payload.get("facts", {}).get(namespace, {}).get(tag, {}).get("units", {}).get(unit, [])
    by_period = defaultdict(list)
    day = cutoff.astimezone(_EDGAR_TZ).date()
    for fact in records:
        start, end, filed = (_date(fact.get(key)) for key in ("start", "end", "filed"))
        value, accession = _number(fact.get("val")), fact.get("accn", "")
        if not isinstance(accession, str) or not _ACCESSION.fullmatch(accession):
            continue
        accepted = filings.get(accession).accepted if accession in filings else None
        if (value is None or value < 0 or not end or not filed or end > filed
                or filed > day or fact.get("form") not in _POINT_FORMS
                or not (accepted <= cutoff if accepted else filed < day)):
            continue
        if duration:
            if not start or not 350 <= (end - start).days <= 380:
                continue
        elif start or value <= 0 or not float(value).is_integer():
            continue
        by_period[(start, end)].append((filed, accepted, value, accession))
    series = []
    for (start, end), candidates in by_period.items():
        earliest_day = min(item[0] for item in candidates)
        original = [item for item in candidates if item[0] == earliest_day]
        if len({item[2] for item in original}) != 1:
            continue
        filed, accepted, value, accession = min(original, key=lambda item: item[3])
        series.append({"start": start, "end": end, "filed": filed, "accepted": accepted,
                       "value": value, "accession": accession})
    return sorted(series, key=lambda item: item["end"], reverse=True)


def _share_facts(payload, cutoff, filings):
    values = {}
    day = cutoff.astimezone(_EDGAR_TZ).date()
    series = _fact_records(payload, "dei", "EntityCommonStockSharesOutstanding", "shares",
                           cutoff, filings, duration=False)
    if not series:
        series = _fact_records(payload, "us-gaap", "CommonStockSharesOutstanding", "shares",
                               cutoff, filings, duration=False)
    if series and (day - series[0]["end"]).days <= 460:
        current = series[0]
        values[REPORTED_SHARES] = int(current["value"])
        values[REPORTED_SHARES + " Basis"] = _SHARE_BASIS
        values[REPORTED_SHARES + " As Of"] = current["end"].isoformat()
        values[REPORTED_SHARES + " Filed"] = current["filed"].isoformat()
        values[REPORTED_SHARES + " Accession"] = current["accession"]
        if current["accepted"]:
            values[REPORTED_SHARES + " Available At UTC"] = current["accepted"].isoformat()
        if (day - current["end"]).days <= 145:
            for months, field in SHARE_CHANGE_FIELDS.items():
                anchor = (pd.Timestamp(current["end"]) - pd.DateOffset(months=months)).date()
                eligible = [item for item in series[1:] if abs((item["end"] - anchor).days) <= 45]
                if eligible:
                    baseline = min(eligible, key=lambda item: (abs((item["end"] - anchor).days), item["end"]))
                    values[field] = 100 * (current["value"] / baseline["value"] - 1)
                    values[field + " Baseline Shares"] = int(baseline["value"])
                    values[field + " Baseline Date"] = baseline["end"].isoformat()
                    values[field + " Baseline Filed"] = baseline["filed"].isoformat()
                    values[field + " Baseline Accession"] = baseline["accession"]
    dividends = _fact_records(payload, "us-gaap", "CommonStockDividendsPerShareDeclared",
                              "USD/shares", cutoff, filings, duration=True)
    if dividends and (day - dividends[0]["end"]).days <= 460:
        current = dividends[0]
        prior = next((item for item in dividends[1:]
                      if abs((current["start"] - item["end"]).days - 1) <= 7), None)
        if prior and prior["value"] > 0:
            values.update({
                DIVIDEND_GROWTH: 100 * (current["value"] / prior["value"] - 1),
                DIVIDEND_GROWTH + " Basis": "SEC common cash dividends declared per share, consecutive fiscal years",
                DIVIDEND_GROWTH + " Period End": current["end"].isoformat(),
                DIVIDEND_GROWTH + " Baseline Period End": prior["end"].isoformat(),
                DIVIDEND_GROWTH + " Filed": max(current["filed"], prior["filed"]).isoformat(),
                DIVIDEND_GROWTH + " Accession": current["accession"],
                DIVIDEND_GROWTH + " Baseline Accession": prior["accession"],
            })
    return values


class _FilingText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0
        self.links = {}
        self.href = None
        self.link_text = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "ix:header"}:
            self.hidden += 1
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.link_text = []

    def handle_endtag(self, tag):
        if tag in {"script", "style", "ix:header"}:
            self.hidden = max(0, self.hidden - 1)
        if tag == "a":
            if self.href and _FILING_NAME.fullmatch(self.href) and re.search(
                r"\b(?:exhibit\s*)?99\.1\b|press release", " ".join(self.link_text), re.I
            ):
                self.links[self.href] = None
            self.href = None

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.parts.append(data.strip())
            if self.href:
                self.link_text.append(data)

    @property
    def text(self):
        return re.sub(r"\s+", " ", " ".join(self.parts))


_EQUITY = r"(?:common stock|ordinary shares|common shares|class [a-z] shares|class [a-z] common stock|ADSs)"
_ISSUER = r"(?:we|the company|the registrant|the issuer)"
_OFFERING = r"(?:public offering|registered direct offering|private placement|underwritten offering|offering of)"
_AMOUNT = r"\$\s*(\d[\d,]*(?:\.\d+)?)\s*(billion|million|thousand)?\b"
_CAPACITY = re.compile(r"\b(?:up to|not to exceed)\s*" + _AMOUNT, re.I)
_ISSUANCE = re.compile(
    rf"\b{_ISSUER}\s+(?:has\s+)?(?:issued and sold|sold and issued|issued|sold)\s+"
    rf"(\d{{1,3}}(?:,\d{{3}})+|\d+)\s+(?:shares of\s+)?{_EQUITY}\b", re.I
)


def _capacity(text, evidence):
    surrounding = text[max(0, evidence.start() - 120):evidence.end() + 280]
    matches = list(_CAPACITY.finditer(surrounding))
    if len(matches) != 1:
        return None
    number, magnitude = matches[0].groups()
    value = float(number.replace(",", "")) * {None: 1, "thousand": 1e3, "million": 1e6, "billion": 1e9}[
        magnitude.lower() if magnitude else None
    ]
    return int(value) if math.isfinite(value) and value > 0 else None


def _document_events(text, form, issuer_name):
    # These are explicit disclosures. Generic dilution or risk factor language
    # and amounts described as available capacity do not establish issuance.
    events = {}
    shelf = re.search(r"\bshelf registration statement\b", text, re.I)
    if form in _REGISTRATION_FORMS and shelf and re.search(r"\bRule\s+415\b", text, re.I):
        events["SHELF_REGISTRATION"] = (_capacity(text, shelf), "Registration filing")
    atm = re.search(r"\bat[- ]the[- ]market (?:equity )?(?:offering|program|sales agreement)\b", text, re.I)
    if atm and re.search(r"\b(?:may offer and sell|sales agreement|equity distribution agreement)\b", text, re.I):
        events["ATM_PROGRAM"] = (_capacity(text, atm), "Disclosed ATM program")
    issuer_name = issuer_name.strip() if isinstance(issuer_name, str) else ""
    name = re.sub(r"[, ]+(?:incorporated|corporation|corp\.?|inc\.?|ltd\.?|plc|llc|limited)\s*$",
                  "", issuer_name, flags=re.I)
    issuer = rf"(?:{_ISSUER}|{re.escape(issuer_name)}|{re.escape(name)})" if len(name) > 3 else _ISSUER
    action_pattern = re.compile(
        rf"\b{issuer}\s+(?:\([^)]{{1,80}}\)\s*)?(?:has\s+|today\s+)*"
        rf"(announced|commenced|priced|closed|completed|consummated)\b[^.;]{{0,150}}\b{_OFFERING}", re.I,
    )
    for action in action_pattern.finditer(text):
        if not re.search(_EQUITY, text[max(0, action.start() - 40):action.end() + 140], re.I):
            continue
        verb = action[1].lower()
        context = action[0]
        if verb in {"announced", "commenced"}:
            if re.search(r"\b(?:the pricing of|that it (?:has )?priced)\b", context, re.I):
                verb = "priced"
            elif re.search(r"\b(?:the closing of|that it (?:has )?(?:closed|completed))\b", context, re.I):
                verb = "closed"
        stage = {"announced": "ANNOUNCED", "commenced": "ANNOUNCED", "priced": "PRICED",
                 "closed": "COMPLETED", "completed": "COMPLETED", "consummated": "COMPLETED"}[verb]
        events["OFFERING_" + stage] = (None, "Explicit equity offering disclosure")
    warrant = re.search(
        rf"\b{_ISSUER}\s+(?:has\s+)?(?:issued|agreed to issue|will issue|offered)\b[^.;]{{0,145}}"
        r"\b(?:pre[- ]funded |common stock |purchase )?warrants\b", text, re.I
    )
    if warrant:
        events["WARRANT"] = (None, "Warrants offered, agreed or issued as disclosed")
    if form in _CURRENT_FORMS:
        matches = {int(match[1].replace(",", "")) for match in _ISSUANCE.finditer(text)}
        if len(matches) == 1 and (shares := matches.pop()) > 0:
            events["ACTUAL_ISSUANCE"] = (shares, "Explicit completed issuance of common equity")
    return events


def _filing_url(cik, filing):
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{filing.accession.replace('-', '')}/"


def _event_evidence(cik, filing, read, issuer_name):
    root = _filing_url(cik, filing)
    if not _FILING_NAME.fullmatch(filing.document):
        raise ValueError("SEC_UNSUPPORTED_PRIMARY_DOCUMENT")
    url = root + quote(filing.document)
    parser = _FilingText()
    parser.feed(read(url, document=True))
    results = {kind: (amount, basis, url) for kind, (amount, basis) in
               _document_events(parser.text, filing.form, issuer_name).items()}
    reasons = {"MULTIPLE_EXHIBITS"} if len(parser.links) > 1 else set()
    if filing.form in _CURRENT_FORMS and parser.links:
        exhibit = _FilingText()
        exhibit_url = root + quote(next(iter(parser.links)))
        try:
            exhibit.feed(read(exhibit_url, document=True))
        except (RequestException, TimeoutError, ValueError) as exc:
            reason = str(exc) if str(exc).startswith("SEC_") else type(exc).__name__
            return results, reasons | {reason}
        for kind, (amount, basis) in _document_events(exhibit.text, filing.form, issuer_name).items():
            old = results.get(kind)
            if old and amount is not None and old[0] is not None and amount != old[0]:
                reasons.add("CONFLICTING_ISSUANCE_EVIDENCE")
                if kind == "ACTUAL_ISSUANCE":
                    del results[kind]
                else:
                    results[kind] = (None, basis, old[2])
            elif old is None or (old[0] is None and amount is not None):
                results[kind] = (amount, basis, exhibit_url)
    return results, reasons


def _financing_events(cik, filings, read, cutoff, issuer_name):
    first_day = cutoff.astimezone(_EDGAR_TZ).date() - timedelta(days=365)
    recent = sorted((filing for filing in filings.values()
                     if first_day <= filing.filed and filing.form in _EVENT_FORMS
                     and (filing.form != "8-K" or not filing.items or
                          set(re.findall(r"\d\.\d\d", filing.items)) & {"1.01", "3.02", "8.01", "9.01"})),
                    key=lambda filing: (filing.filed, filing.accepted or datetime.min.replace(tzinfo=timezone.utc)),
                    reverse=True)
    selected = recent[:8]
    events = []
    reasons = {"PER_ISSUER_FILING_CAP"} if len(selected) < len(recent) else set()
    scanned = 0
    attempted = 0
    for filing in selected:
        attempted += 1
        try:
            matches, filing_reasons = _event_evidence(cik, filing, read, issuer_name)
        except (RequestException, TimeoutError, ValueError) as exc:
            reason = str(exc) if str(exc).startswith("SEC_") else type(exc).__name__
            reasons.add(reason)
            if reason in {"SEC_BUDGET_EXHAUSTED", "SEC_BLOCKED"}:
                break
            continue
        scanned += 1
        reasons.update(filing_reasons)
        events.extend({
            "event_type": kind, "filing_date": filing.filed.isoformat(),
            "available_at_utc": filing.accepted.isoformat() if filing.accepted else "",
            "form": filing.form, "accession": filing.accession, "source_url": url,
            "amount": amount, "unit": "shares" if kind == "ACTUAL_ISSUANCE" else
            "USD" if kind in EVENT_AMOUNT_FIELDS else "", "basis": basis,
        } for kind, (amount, basis, url) in matches.items())
        if reasons & {"SEC_BUDGET_EXHAUSTED", "SEC_BLOCKED"}:
            break
    if reasons:
        status = "PARTIAL"
    elif not recent:
        status = "NO_CANDIDATE_FILINGS"
    else:
        status = "MATCHES_FOUND" if events else "NO_MATCH_IN_SCANNED_FILINGS"
    return events, {"status": status, "candidates": len(recent), "attempted": attempted,
                    "scanned": scanned, "unvisited": len(recent) - attempted,
                    "reasons": sorted(reasons)}


def enrich_share_supply(frame, cutoff, destination, *, sec, contact, seconds=360):
    """Keep one row per retained ticker and publish financing evidence separately."""
    destination = Path(destination)
    cutoff = pd.Timestamp(cutoff).tz_convert("UTC").to_pydatetime()
    deadline = time.monotonic() + seconds
    blocked = Event()
    fields = pd.DataFrame(index=frame.index, columns=SHARE_SUPPLY_FIELDS, dtype=object)
    tickers = frame["Ticker"].astype(str).str.upper().str.replace(".", "-", regex=False)
    grouped = defaultdict(list)
    status = {}
    request_counts = Counter()
    requests_lock = Lock()
    event_rows = []

    def read(url, *, document=False):
        if blocked.is_set():
            raise ValueError("SEC_BLOCKED")
        if time.monotonic() >= deadline:
            raise TimeoutError("SEC_BUDGET_EXHAUSTED")
        headers = {"User-Agent": f"AI-Screener/1.0 {contact}", "Accept-Encoding": "gzip, deflate"}
        with requests_lock:
            request_counts["documents" if document else "json"] += 1
        with sec.get(url, headers=headers, timeout=12, deadline=deadline, stream=True) as reply:
            if reply.status_code in {403, 429}:
                blocked.set()
            if reply.status_code != 200:
                raise ValueError(f"SEC_HTTP_{reply.status_code}")
            limit = 4_000_000 if document else 32_000_000
            chunks = bytearray()
            for chunk in reply.iter_content(chunk_size=65536):
                if len(chunks) + len(chunk) > limit:
                    raise ValueError("SEC_RESPONSE_LIMIT")
                if time.monotonic() >= deadline:
                    raise TimeoutError("SEC_BUDGET_EXHAUSTED")
                chunks.extend(chunk)
        if document:
            return chunks.decode("utf-8", errors="replace")
        payload = json.loads(chunks)
        if not isinstance(payload, dict):
            raise ValueError("SEC_INVALID_JSON")
        return payload

    def issuer(cik):
        report = {"cik": cik, "facts": "UNAVAILABLE", "filings": "UNAVAILABLE"}
        if blocked.is_set() or time.monotonic() >= deadline:
            report["filings"] = report["facts"] = "SEC_BLOCKED" if blocked.is_set() else "SEC_BUDGET_EXHAUSTED"
            return {}, None, {}, report
        facts_url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010}.json"
        submissions_url = f"https://data.sec.gov/submissions/CIK{cik:010}.json"
        filings = {}
        submissions = None
        values = {}
        try:
            submissions = read(submissions_url)
            if str(submissions.get("cik", "")).lstrip("0") != str(cik):
                submissions = None
                raise ValueError("SEC_CIK_MISMATCH")
            filings = {item.accession: item for item in _filings(submissions, cutoff)}
        except (RequestException, TimeoutError, ValueError) as exc:
            report["filings"] = str(exc) if str(exc).startswith("SEC_") else type(exc).__name__
        try:
            facts = read(facts_url)
            if str(facts.get("cik", "")).lstrip("0") != str(cik):
                raise ValueError("SEC_CIK_MISMATCH")
            values = _share_facts(facts, cutoff, filings)
            report["facts"] = "MATCHES_FOUND" if values else "NO_COMPARABLE_FACTS"
            for field in (REPORTED_SHARES, DIVIDEND_GROWTH, *SHARE_CHANGE_FIELDS.values()):
                if field in values:
                    values[field + " Source URL"] = facts_url
        except (RequestException, TimeoutError, ValueError) as exc:
            report["facts"] = str(exc) if str(exc).startswith("SEC_") else type(exc).__name__
        issuer_name = submissions.get("name", "") if submissions is not None else None
        first_day = cutoff.astimezone(_EDGAR_TZ).date() - timedelta(days=365)
        candidates = {accession: filing for accession, filing in filings.items()
                      if filing.form in _EVENT_FORMS and filing.filed >= first_day}
        archives = submissions.get("filings", {}).get("files", []) if submissions is not None else []
        if any((end := _date(item.get("filingTo"))) and end >= first_day for item in archives):
            report["older_filing_index_in_window"] = True
        return values, issuer_name, candidates, report

    def scan_issuer(item):
        cik, (values, issuer_name, filings, report) = item
        events = []
        if issuer_name is not None:
            events, scan = _financing_events(cik, filings, read, cutoff, issuer_name)
            report.update(filings=scan["status"], candidate_filings=scan["candidates"],
                          attempted_filings=scan["attempted"], scanned_filings=scan["scanned"],
                          unvisited_filings=scan["unvisited"], filing_scan_reasons=scan["reasons"])
            if report.get("older_filing_index_in_window"):
                report["filings"] = "PARTIAL"
                report["filing_scan_reasons"] = sorted(set(report["filing_scan_reasons"]) |
                                                       {"OLDER_FILING_INDEX_NOT_LOADED"})
            for event in events:
                kind = event["event_type"]
                field = EVENT_DATE_FIELDS[kind]
                if field in values:
                    continue
                values[field] = event["filing_date"]
                values[field + " Source URL"] = event["source_url"]
                values[field + " Available At UTC"] = event["available_at_utc"]
                if kind in EVENT_AMOUNT_FIELDS and event["amount"] is not None:
                    values[EVENT_AMOUNT_FIELDS[kind]] = event["amount"]
        return values, events, report

    try:
        if not contact:
            raise ValueError("SEC_CONTACT_MISSING")
        ticker_map = defaultdict(set)
        for item in read(_ISSUER_TICKER).values():
            if not isinstance(item, dict):
                continue
            ticker, cik = item.get("ticker"), item.get("cik_str")
            if isinstance(ticker, str) and type(cik) is int and 0 < cik < 10**10:
                ticker_map[ticker.upper().replace(".", "-")].add(cik)
        for index, ticker in tickers.items():
            candidates = ticker_map.get(ticker, set())
            if len(candidates) == 1:
                grouped[next(iter(candidates))].append(index)
            else:
                status[index] = {"facts": "CIK_UNRESOLVED", "filings": "CIK_UNRESOLVED"}
    except (RequestException, TimeoutError, ValueError) as exc:
        error = str(exc) if str(exc).startswith("SEC_") else type(exc).__name__
        status = {index: {"facts": error, "filings": error} for index in frame.index}

    with ThreadPoolExecutor(max_workers=6) as pool:
        # Fetch comparable share facts for the entire cohort before optional
        # document scans can consume the remaining SEC time.
        sources = list(zip(grouped, pool.map(issuer, grouped)))
        for cik, (values, events, report) in zip(grouped, pool.map(scan_issuer, sources)):
            for index in grouped[cik]:
                status[index] = report
                event_rows.extend({"ticker": frame.at[index, "Ticker"], "cik": cik, **event} for event in events)
                for field, value in values.items():
                    if field not in fields:
                        fields[field] = None
                    fields.at[index, field] = value
    fields["SEC Share Facts Status"] = [status[index]["facts"] for index in frame.index]
    fields["SEC Financing Filings Status"] = [status[index]["filings"] for index in frame.index]
    immutable_csv(destination / "sec_financing_events.csv", pd.DataFrame(event_rows, dtype=object, columns=[
        "ticker", "cik", "event_type", "filing_date", "available_at_utc", "form", "accession",
        "source_url", "amount", "unit", "basis",
    ]))
    reports = [{"ticker": frame.at[index, "Ticker"], **status[index]} for index in frame.index]
    partial = any(row["facts"] not in {"MATCHES_FOUND", "NO_COMPARABLE_FACTS"}
                  or row["filings"] not in {"MATCHES_FOUND", "NO_CANDIDATE_FILINGS", "NO_MATCH_IN_SCANNED_FILINGS"}
                  for row in reports)
    report = {"status": "PARTIAL" if partial else "COMPLETE_SCAN", "cutoff": cutoff.isoformat(),
              "request_attempts": dict(request_counts), "events": len(event_rows),
              "filing_scan_reason_rows": dict(Counter(reason for row in reports
                                                      for reason in row.get("filing_scan_reasons", []))),
              "rows": reports}
    atomic_json(destination / "sec_share_supply_report.json", report)
    return fields, report
