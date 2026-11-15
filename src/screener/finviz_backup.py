"""Bounded current Finviz snapshots for compatible missing fields."""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import time

import pandas as pd

_SYMBOL = re.compile(r"^[A-Z0-9][A-Z0-9.-]{0,11}$")
_MULTIPLIER = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000, "T": 1_000_000_000_000}
TRANSACTION_STATUS = "FINVIZ_REPORTED_OWNERSHIP_CHANGE_PERIOD_UNKNOWN"
SOURCE = "Finviz (public quote page)"
DEFINITION_URL = "https://finviz.com/help/screener"
TRANSACTION_FIELDS = {
    "Insider Transactions": ("Insider Trans", "Percent change in total insider ownership"),
    "Institutional Transactions": ("Inst Trans", "Percent change in total institutional ownership"),
}
PRIMARY_FIELDS = {
    "Inst Own": "Institutional Ownership", "EPS next Q": "EPS Next Q", "Recom": "Analyst Recom",
    "EPS Q/Q": "EPS Growth Quarter Over Quarter", "EPS this Y": "EPS Growth This Year",
    "LT Debt/Eq": "LT Debt/Equity", "Debt/Eq": "Total Debt/Equity", "Sales Q/Q": "Sales Growth Quarter Over Quarter",
    "EV/EBITDA": "EV/EBITDA", "Current Ratio": "Current Ratio", "Quick Ratio": "Quick Ratio",
    "Gross Margin": "Gross Margin", "Oper. Margin": "Operating Margin", "Profit Margin": "Profit Margin",
    "Short Ratio": "Short Ratio", "Insider Own": "Insider Ownership", "Short Float": "Short Float",
    "SMA200": "200-Day Simple Moving Average", "52W High": "52-Week High",
    "Perf Half Y": "Performance (Half Year)", "Perf YTD": "Performance (YTD)", "Perf Year": "Performance (Year)",
}
LONG_TERM_QUOTE_FIELDS = {
    "PEG": "PEG", "P/C": "Price/Cash", "P/FCF": "Price/Free Cash Flow", "EV/Sales": "EV/Sales",
    "ROIC": "ROIC", "EPS Y/Y TTM": "EPS Growth TTM", "Sales Y/Y TTM": "Sales Growth TTM",
    "EPS next Y": "EPS Growth Next Year", "EPS next 5Y": "EPS Growth Next 5 Years",
    "Payout": "Payout Ratio", "Perf 3Y": "Performance (3 Years)", "Perf 5Y": "Performance (5 Years)",
}
LONG_TERM_PAIRED_FIELDS = {
    "EPS past 3/5Y": ("EPS Growth Past 3 Years", "EPS Growth Past 5 Years"),
    "Sales past 3/5Y": ("Sales Growth Past 3 Years", "Sales Growth Past 5 Years"),
    "Dividend Gr. 3/5Y": ("Dividend Growth (3 Years)", "Dividend Growth (5 Years)"),
}
LONG_TERM_RATIOS = ("PEG", "Price/Cash", "Price/Free Cash Flow", "EV/Sales")
LONG_TERM_FIELDS = (*LONG_TERM_QUOTE_FIELDS.values(), "Dividend Yield",
                    *(field for pair in LONG_TERM_PAIRED_FIELDS.values() for field in pair))
LONG_TERM_PERCENT_FIELDS = tuple(field for field in LONG_TERM_FIELDS if field not in LONG_TERM_RATIOS)
PREFERRED_FIELDS = (*PRIMARY_FIELDS.values(), *TRANSACTION_FIELDS, *LONG_TERM_FIELDS)
FIELDS = ("Shares Float", *PREFERRED_FIELDS)
_PERCENT = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)\s*%"
_MISSING_PERCENT = r"[-–—]|N/?A"


def parse_number(value, *, shares=False):
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip().replace(",", "")
    if text.lower() in {"", "-", "n/a", "na", "none"}:
        return None
    if shares and text.endswith("%"):
        return None
    text = text.rstrip("%").strip()
    scale = _MULTIPLIER.get(text[-1:].upper(), 1)
    if scale != 1:
        text = text[:-1]
    try:
        result = float(text) * scale
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) and (not shares or result >= 0) else None


def map_fundamentals(payload):
    if not isinstance(payload, dict):
        return {}
    result = {}
    for source, target in (("Float", "Shares Float"), *PRIMARY_FIELDS.items()):
        raw = payload.get(source)
        if source == "52W High" and isinstance(raw, str):
            percentages = re.findall(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)\s*%", raw)
            raw = percentages[-1] if percentages else None
        value = parse_number(raw, shares=target == "Shares Float")
        if (value is not None and (target != "Shares Float" or value > 0)
                and (target != "Insider Ownership" or value <= 100)):
            result[target] = value
    # These are Finviz's own reported total-ownership changes, not an estimate
    # calculated from Form 4 activity or a sample of institutional holders.
    # Require the explicit percent unit so an unlabeled amount cannot become
    # a percentage. Ownership can fall by at most 100%; increases are unbounded.
    for target, (source, _) in TRANSACTION_FIELDS.items():
        raw = payload.get(source)
        if isinstance(raw, str) and re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)\s*%", raw.strip()):
            value = float(raw.strip().rstrip("%").strip())
            if math.isfinite(value) and value >= -100:
                result[target] = value
    for source, target in LONG_TERM_QUOTE_FIELDS.items():
        raw = str(payload.get(source, "")).strip()
        if target in LONG_TERM_PERCENT_FIELDS and not re.fullmatch(_PERCENT, raw):
            continue
        value = parse_number(raw)
        if value is not None:
            result[target] = value
    for source, targets in LONG_TERM_PAIRED_FIELDS.items():
        raw = str(payload.get(source, "")).strip()
        match = re.fullmatch(fr"({_PERCENT}|{_MISSING_PERCENT})\s+({_PERCENT}|{_MISSING_PERCENT})", raw, re.I)
        if match:
            for target, part in zip(targets, match.groups()):
                if part.endswith("%"):
                    result[target] = parse_number(part)
    for label in ("Dividend Est.", "Dividend TTM"):
        match = re.search(fr"\(\s*({_PERCENT})\s*\)$", str(payload.get(label, "")).strip())
        if match and (value := parse_number(match[1])) is not None and value >= 0:
            result["Dividend Yield"] = value
            result["__dividend_yield_basis__"] = label
            break
    return result


def _inline(symbol, quote_factory=None):
    try:
        if quote_factory is None:
            import requests
            from .finviz_page import QuoteParser
            response = requests.get("https://finviz.com/quote.ashx", params={"t": symbol, "p": "d"},
                                    headers={"User-Agent": "Mozilla/5.0 (compatible; personal market research)",
                                             "Accept": "text/html"}, timeout=15)
            response.raise_for_status()
            parser = QuoteParser()
            parser.feed(response.text)
            payload = parser.snapshot()
            news_rows = parser.news_rows
        else:
            payload = quote_factory(symbol).ticker_fundament(raw=True, output_format="dict")
            news_rows = []
        if isinstance(payload, dict) and payload.get("Ticker"):
            if str(payload["Ticker"]).strip().upper() != symbol:
                return {}, "TICKER_MISMATCH"
        values = map_fundamentals(payload)
        if news_rows:
            values["__news__"] = _news_records(news_rows)
        return values, "OK" if values else "EMPTY_RESPONSE"
    except Exception as exc:
        if type(exc).__name__ == "FinvizBlockedError":
            return {}, "SOURCE_BLOCKED"
        cause = exc
        status = None
        for _ in range(4):
            status = getattr(getattr(cause, "response", None), "status_code", None)
            if status or cause is None:
                break
            cause = getattr(cause, "__cause__", None)
        return {}, "HTTP_" + str(status) if status else "SOURCE_FAILED_" + type(exc).__name__


def _news_records(rows, now=None):
    now = now or datetime.now(ZoneInfo("America/New_York"))
    day = None
    output = []
    for row in rows:
        if not row.get("cells") or not row.get("links"):
            continue
        parts = row["cells"][0].strip().split()
        if not parts:
            continue
        first = parts[0]
        try:
            if first.lower() == "today":
                day = now.date()
            elif first.lower() == "yesterday":
                day = now.date() - timedelta(days=1)
            elif re.fullmatch(r"[A-Za-z]{3}-\d{1,2}-\d{2,4}", first):
                day = datetime.strptime(first, "%b-%d-%Y" if len(first.split("-")[-1]) == 4 else "%b-%d-%y").date()
            if day is None:
                continue
            clock = datetime.strptime(parts[-1], "%I:%M%p").time()
            stamp = datetime.combine(day, clock, ZoneInfo("America/New_York"))
        except ValueError:
            continue
        for link in row["links"]:
            if link.get("title") and link.get("url", "").startswith(("https://", "http://")):
                output.append({"title": link["title"], "url": link["url"], "published_at": stamp.isoformat(),
                               "source": SOURCE, "provenance": "source_supplied_not_publisher_checked"})
                break
    return output


def fetch_finviz_fields(ticker, *, quote_factory=None, timeout_seconds=20):
    symbol = str(ticker or "").strip().upper()
    if not _SYMBOL.fullmatch(symbol):
        return {}, "INVALID_TICKER"
    if quote_factory is not None:
        return _inline(symbol, quote_factory)
    try:
        # Includes imports, DNS, scraper constructor, HTTP and parsing in a hard
        # wall limit. The wrapper's own transport settings cannot extend it.
        reply = subprocess.run([sys.executable, "-m", "screener.finviz_backup", "--fetch", symbol],
            capture_output=True, text=True, timeout=max(.05, float(timeout_seconds)), check=False)
        value = json.loads(reply.stdout)
        if reply.returncode or not isinstance(value, dict) or not isinstance(value.get("values"), dict):
            return {}, "SOURCE_FAILED_WORKER"
        return value["values"], str(value.get("status") or "SOURCE_FAILED_WORKER")
    except subprocess.TimeoutExpired:
        return {}, "SOURCE_TIMEOUT"
    except (OSError, ValueError, TypeError):
        return {}, "SOURCE_FAILED_WORKER"


def _missing(value):
    return value is None or (isinstance(value, str) and value.strip().lower() in {"", "nan", "none", "na", "n/a"}) or bool(pd.isna(value))


def enrich_retained_finviz(frame, session, destination, *, fetcher=None, current_session=None,
                           seconds=1200, clock=time.monotonic, sleep=time.sleep, cutoff=None):
    """Prefer tested Finviz fields; keep other sources when Finviz is blank."""
    from .compact import atomic_json
    from .calendar import latest_completed_session
    output = Path(destination)
    result = frame.copy()
    report = {"attempted": 0, "retries": 0, "filled": [], "errors": [], "attempts": [], "skipped": [],
              "unavailable": [],
              "status": "COMPLETE", "source_date": None,
              "snapshot_basis": "current undated quote snapshot; not proven available at historical cutoff"}
    started = clock()
    deadline = started + max(0, seconds)
    current_session = str(current_session or latest_completed_session().strftime("%Y-%m-%d"))
    eligible = []
    for index, row in result.iterrows():
        wanted = [field for field in FIELDS if field != "Shares Float" or _missing(row.get(field))]
        eligible.append((index, str(row.get("Ticker") or ""), wanted))
    report["eligible_rows"] = len(eligible)
    def save():
        report["duration_seconds"] = round(clock() - started, 3)
        report["unvisited_rows"] = max(0, len(eligible) - report["attempted"])
        report["unavailable_field_pairs"] = len(report["unavailable"])
        if report["attempted"] == len(eligible):
            report["coverage_status"] = ("ALL_ROWS_VISITED_WITH_FIELD_GAPS" if report["unavailable"]
                                         else "ALL_ROWS_VISITED")
        else:
            report["coverage_status"] = "ROWS_UNVISITED"
        try:
            atomic_json(output / "finviz_final_report.json", report)
        except OSError:
            report["report_write_errors"] = report.get("report_write_errors", 0) + 1
    if str(session) != current_session:
        report.update(status="HISTORICAL_SESSION_SKIPPED", skipped_reason="CURRENT_UNDATED_SNAPSHOT_NOT_HISTORICAL")
        report["skipped"] = [{"ticker": ticker, "reason": report["skipped_reason"]} for _, ticker, _ in eligible]
        save()
        return result, report
    new_columns = {field: float("nan") for field in FIELDS if field not in result}
    new_columns.update({
        field + " " + suffix: None
        for field in LONG_TERM_FIELDS
        for suffix in ("Source", "Status", "Retrieved At", "Source Date", "Available At UTC", "Snapshot Basis", "Source URL")
        if field + " " + suffix not in result
    })
    result = pd.concat([result, pd.DataFrame(new_columns, index=result.index)], axis=1).copy()
    fetcher = fetcher or fetch_finviz_fields
    stopped = None
    last = None
    for index, ticker, wanted in eligible:
        if stopped:
            report["skipped"].append({"ticker": ticker, "reason": stopped})
            continue
        wait = max(0, 1.0 - (clock() - last)) if last is not None else 0
        if clock() + wait + .1 >= deadline:
            report["skipped"].append({"ticker": ticker, "reason": "BUDGET_EXHAUSTED"})
            continue
        if wait:
            sleep(wait)
        last = clock()
        remaining = max(.05, min(20, deadline - clock()))
        values, status = fetcher(ticker, timeout_seconds=remaining)
        report["attempted"] += 1
        observed = datetime.now(timezone.utc).isoformat()
        report["attempts"].append({"ticker": ticker, "status": status, "wanted": wanted,
                                   "retrieved_at": observed})
        for field in wanted:
            value = values.get(field)
            if value is None:
                report["unavailable"].append({"ticker": ticker, "field": field,
                    "reason": "FIELD_NOT_RETURNED_OR_INVALID" if status == "OK" else status})
                continue
            if field == "Shares Float" and not _missing(result.at[index, field]):
                continue
            result.at[index, field] = value
            metadata = {"Source": SOURCE, "Status": "CURRENT_SNAPSHOT_SOURCE_DATE_UNKNOWN",
                        "Retrieved At": observed, "Source Date": "", "Available At UTC": observed,
                        "Snapshot Basis": report["snapshot_basis"]}
            if field in LONG_TERM_FIELDS:
                metadata["Source URL"] = "https://finviz.com/quote.ashx?t=" + ticker
            if field == "Dividend Yield":
                metadata["Snapshot Basis"] = values.get("__dividend_yield_basis__", report["snapshot_basis"])
            if field in TRANSACTION_FIELDS:
                source_field, definition = TRANSACTION_FIELDS[field]
                metadata.update({"Status": TRANSACTION_STATUS, "Source Field": source_field,
                    "Source Definition": definition, "Definition URL": DEFINITION_URL,
                    "Source URL": "https://finviz.com/quote.ashx?t=" + ticker,
                    "Reporting Period": "Unknown; not supplied by quote snapshot",
                    "Period Start": "", "Period End": "",
                    "Basis": "Finviz reported ownership change; not independently reconstructed"})
            for suffix, meta in metadata.items():
                column = field + " " + suffix
                if column not in result:
                    result[column] = None
                if result[column].dtype.kind not in {"O", "U", "S"}:
                    result[column] = result[column].astype(object)
                result.at[index, column] = meta
            if field == "Shares Float":
                result.at[index, "Float Source"] = metadata["Source"]
                result.at[index, "Float Date"] = ""
            report["filled"].append({"ticker": ticker, "field": field, "value": value})
        if values.get("__news__"):
            from .news_history import NEWS_BUCKETS, news_slot, eligible_stories
            end = cutoff or datetime.now(timezone.utc)
            candidates = eligible_stories(values["__news__"], end, require_verified=False)
            used_urls = set()
            for bucket in NEWS_BUCKETS:
                for number in range(1, 5):
                    slot = news_slot(bucket, number)
                    old = result.at[index, slot["url"]] if slot["url"] in result else None
                    if not _missing(old):
                        used_urls.add(str(old))
                for number in range(1, 5):
                    slot = news_slot(bucket, number)
                    old = result.at[index, slot["title"]] if slot["title"] in result else None
                    if not _missing(old):
                        existing_url = result.at[index, slot["url"]] if slot["url"] in result else None
                        match = next((item for item in candidates if str(item["title"]).strip().casefold() == str(old).strip().casefold()), None)
                        if _missing(existing_url) and match is not None:
                            if slot["url"] not in result:
                                result[slot["url"]] = None
                            result.at[index, slot["url"]] = match["url"]
                            used_urls.add(match["url"])
                        continue
                    story = next((item for item in candidates if bucket["min_age"] <= item["age"] <= bucket["max_age"] and item["url"] not in used_urls), None)
                    if story is None:
                        break
                    used_urls.add(story["url"])
                    for key, value in {"title": story["title"], "url": story["url"], "published": story["published_at"],
                                       "date": story["date"].strftime("%m/%d/%y"), "days": f'{story["age"]}d',
                                       "source": SOURCE, "provenance": "source_supplied_not_publisher_checked",
                                       "status": "DATED_SOURCE_HEADLINE"}.items():
                        column = slot[key]
                        if column not in result:
                            result[column] = None
                        if result[column].dtype.kind not in {"O", "U", "S"}:
                            result[column] = result[column].astype(object)
                        result.at[index, column] = value
        if status != "OK":
            report["errors"].append({"ticker": ticker, "status": status})
            if status in {"HTTP_401", "HTTP_403", "HTTP_429", "SOURCE_BLOCKED", "SOURCE_FAILED_ModuleNotFoundError"}:
                stopped = "SOURCE_BLOCKED_OR_RATE_LIMITED"
        save()
    if report["skipped"] or report["unavailable"]:
        report["status"] = "PARTIAL"
    elif not eligible:
        report.update(status="NO_ELIGIBLE_ROWS", skipped_reason="NO_COMPATIBLE_MISSING_FIELDS")
    save()
    return result, report


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--fetch" or not _SYMBOL.fullmatch(sys.argv[2]):
        raise SystemExit(2)
    values, status = _inline(sys.argv[2])
    print(json.dumps({"values": values, "status": status}))
