"""Apply human/ChatGPT-reviewed evidence to a new CSV without rewriting history.

No model, network or paid API is invoked here. A reviewer must first open the
original publisher page and verify issuer, publication date and each fact.
"""
from __future__ import annotations

import csv
from copy import deepcopy
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import ipaddress
import json
import math
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from .news_history import NEWS_BUCKETS, NEWS_USER_COLUMNS, calendar_age, bucket_for_publication

ET = ZoneInfo("America/New_York")
BLOCKED = {"bigdata.com", "tipranks.com", "thefly.com", "theflyonthewall.com"}
SOURCE_KINDS = {"issuer", "sec", "issuer_wire", "original_reporting"}
VALUE_FIELDS = {"LT Debt/Equity": "ratio", "Revenue Surprise %": "percentage_points",
                "EPS Growth This Year": "percentage_points"}
NEWS_FIELDS = tuple(bucket["title"] for bucket in NEWS_BUCKETS)
NEWS_CONTRACT_KEYS = ("news_contract_version", "news_window_days", "primary_news_window_days")


def news_contract_metadata(cutoff, version=2):
    """Version calendar buckets separately from immutable historical contracts."""
    end = timestamp(cutoff)
    if type(version) is not int:
        raise ValueError("Unsupported news contract version")
    if version == 1:
        return {"news_window_start": (end - timedelta(days=4)).isoformat()}
    if version != 2:
        raise ValueError("Unsupported news contract version")
    start = datetime.combine(end.astimezone(ET).date() - timedelta(days=28), time.min, ET)
    return {"news_contract_version": 2, "news_window_days": 28,
            "primary_news_window_days": 7, "news_window_start": start.isoformat()}


def validate_news_contract(metadata, *, historical_four_days=False):
    version = metadata.get("news_contract_version", 1)
    if type(version) is not int or version not in (1, 2):
        raise ValueError("Unsupported news contract version")
    cutoff, start = timestamp(metadata["cutoff"]), timestamp(metadata["news_window_start"])
    if start > cutoff:
        raise ValueError("Invalid news window")
    if version == 2 or historical_four_days:
        expected = news_contract_metadata(metadata["cutoff"], version)
        if start != timestamp(expected["news_window_start"]):
            raise ValueError("Evidence window does not match news contract")
        if version == 2 and any(metadata.get(key) != expected[key] for key in NEWS_CONTRACT_KEYS):
            raise ValueError("Weekly news needs the explicit 28-day research and 7-day primary windows")
    return version


def news_field(item, cutoff, metadata=None):
    """Resolve ownership from original publication, never from a supplied label."""
    if (metadata or {}).get("news_contract_version", 1) == 1:
        field = "News Title"
    else:
        precision = item.get("publication_precision")
        value = item.get("published_at") if precision == "timestamp" else item.get("published_date")
        field = bucket_for_publication(value, cutoff, precision=precision)
        if field is None:
            raise ValueError("News publication is outside the calendar-age research buckets")
    if item.get("field") not in (None, "", field):
        raise ValueError("News field does not match original publication bucket")
    return field


def _story_url_key(value):
    """Keep meaningful query parameters; tracking and fragments are not identity."""
    try:
        parsed = urlsplit(str(value or ""))
        host = parsed.hostname
    except ValueError:
        return None
    if not host:
        return None
    query = sorted((key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
                   if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"})
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/") or "/",
                       urlencode(query), ""))


def reviewed_value(item, cutoff, published):
    """Compute supported missing fields from explicitly dated, reviewed inputs."""
    field = item.get("field")
    if field not in VALUE_FIELDS or item.get("unit") != VALUE_FIELDS[field]:
        raise ValueError("Unsupported field or units")
    if not item.get("basis") or not item.get("definition_reference"):
        raise ValueError("Saved field definition and basis are required")
    if dated_bounds(item["as_of"])[1] > cutoff:
        raise ValueError("Field inputs are after the cutoff")
    inputs = item.get("inputs", {})
    def number(name):
        value = inputs[name]
        if isinstance(value, bool):
            raise ValueError("Boolean is not a financial input")
        value = float(value)
        if not math.isfinite(value):
            raise ValueError("Financial input must be finite")
        return value
    if field == "LT Debt/Equity":
        if date.fromisoformat(item["period_end"]) > cutoff.date():
            raise ValueError("Balance sheet period is after cutoff")
        debt, equity = number("long_term_debt"), number("stockholders_equity")
        if debt < 0 or equity == 0 or not item.get("currency"):
            raise ValueError("Invalid same-currency debt/equity inputs")
        value = debt / equity
    elif field == "Revenue Surprise %":
        if date.fromisoformat(item["period_end"]) > cutoff.date():
            raise ValueError("Revenue period is after cutoff")
        actual, consensus = number("actual_revenue"), number("consensus_revenue")
        public_source(item["consensus_url"])
        if consensus <= 0 or actual < 0 or not item.get("currency"):
            raise ValueError("Revenue and consensus need matching currency and period")
        if dated_bounds(item["consensus_as_of"])[1] >= published:
            raise ValueError("Consensus must predate the original result release")
        value = 100 * (actual - consensus) / consensus
    else:
        current, prior = number("annual_eps_estimate"), number("prior_year_eps")
        if prior <= 0 or item.get("eps_basis") not in {"GAAP", "adjusted"}:
            raise ValueError("EPS needs a positive prior base and matching accounting basis")
        year, previous = item["fiscal_year"], item["prior_fiscal_year"]
        if type(year) is not int or type(previous) is not int or year != previous + 1:
            raise ValueError("EPS fiscal years must be consecutive")
        if not date.fromisoformat(item["fiscal_year_start"]) <= cutoff.date() <= date.fromisoformat(item["fiscal_year_end"]):
            raise ValueError("EPS estimate must refer to the current fiscal year")
        public_source(item["estimate_url"])
        value = 100 * (current / prior - 1)
    if not math.isfinite(value):
        raise ValueError("Calculated value must be finite")
    return value


def timestamp(value):
    stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("A timestamp must include its timezone")
    return stamp


def dated_bounds(value):
    """Keep date-only precision; never invent an observation clock time.

    A date spans its full New York calendar day, as publication dates do.
    Comparisons use the latest possible time so ambiguous cutoff days reject.
    """
    if isinstance(value, str) and len(value) == 10:
        day = date.fromisoformat(value)
        return (datetime.combine(day, time.min, ET),
                datetime.combine(day + timedelta(days=1), time.min, ET) - timedelta(microseconds=1))
    stamp = timestamp(value)
    return stamp, stamp


def public_source(value):
    parsed = urlsplit(str(value))
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host or parsed.username or parsed.password:
        raise ValueError("Evidence needs a public HTTPS source URL")
    if host == "localhost" or "." not in host or any(host == x or host.endswith("." + x) for x in BLOCKED):
        raise ValueError("Excluded evidence host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return value
    if not address.is_global:
        raise ValueError("Private source addresses are excluded")
    return value


def normalize_evidence_schema(item):
    """Repair exact, unambiguous schema aliases without inventing source facts.

    Return a copy and repair notes. Conflicting aliases remain an individual
    rejected candidate; the original object and every source value are retained.
    The ordinary evidence validators still decide eligibility after this step.
    """
    if not isinstance(item, dict):
        raise ValueError("Evidence must be an object")
    result, notes = deepcopy(item), []

    if "actual_reviewer" in result:
        alias = result["actual_reviewer"]
        if not isinstance(alias, str) or not alias.strip():
            raise ValueError("actual_reviewer alias must identify the actual reviewer")
        canonical = result.get("reviewed_by")
        if canonical not in (None, "") and canonical != alias:
            raise ValueError("Conflicting actual_reviewer and reviewed_by")
        if canonical in (None, ""):
            result["reviewed_by"] = alias
            notes.append("Copied explicit actual_reviewer to reviewed_by")
    if (result.get("kind") in (None, "") and result.get("field") in NEWS_FIELDS
            and isinstance(result.get("summary"), str) and result["summary"].strip()):
        result["kind"] = "news"
        notes.append("Identified news from exact news field and explicit summary")

    def iso_date(value):
        return (isinstance(value, str) and len(value) == 10
                and date.fromisoformat(value).isoformat() == value)

    if "publication_date" in result:
        alias = result["publication_date"]
        if not iso_date(alias):
            raise ValueError("publication_date alias must be an explicit ISO date")
        canonical = result.get("published_date")
        if canonical not in (None, "") and canonical != alias:
            raise ValueError("Conflicting publication_date and published_date")
        if canonical in (None, ""):
            result["published_date"] = alias
            notes.append("Copied explicit publication_date to published_date")
    if "date_precision" in result:
        alias = result["date_precision"]
        if alias not in ("date", "timestamp"):
            raise ValueError("date_precision alias must be date or timestamp")
        canonical = result.get("publication_precision")
        if canonical not in (None, "") and canonical != alias:
            raise ValueError("Conflicting date_precision and publication_precision")
        if canonical in (None, ""):
            result["publication_precision"] = alias
            notes.append("Copied date_precision to publication_precision")
    if result.get("publication_precision") in (None, ""):
        valid_date = valid_timestamp = False
        try:
            valid_date = iso_date(result.get("published_date"))
        except (ValueError, TypeError):
            pass
        try:
            timestamp(result.get("published_at"))
            valid_timestamp = True
        except (ValueError, TypeError):
            pass
        if valid_date == valid_timestamp:
            raise ValueError("Cannot infer publication precision without exactly one valid publication field")
        result["publication_precision"] = "date" if valid_date else "timestamp"
        notes.append("Inferred publication precision from the sole explicit valid publication field")
    if result.get("kind") == "field_value" and result.get("field") == "Earnings Date":
        if (result.get("confirmation") != "issuer_confirmed"
                or result.get("event_basis") not in ("results_release", "earnings_call")
                or not iso_date(result.get("value"))):
            raise ValueError("Earnings Date alias needs an explicit issuer-confirmed event and ISO date")
        result["kind"] = "earnings_date"
        notes.append("Reclassified exact issuer-confirmed Earnings Date field_value as earnings_date")
    return result, notes


def reviewed_item(item, cutoff, window_start, news_contract=None):
    if item.get("reviewed") is not True or not item.get("reviewed_by"):
        raise ValueError("Candidate is missing independent review")
    if item.get("source_kind") not in SOURCE_KINDS:
        raise ValueError("Source type is not approved")
    public_source(item.get("url", ""))
    if not str(item.get("issuer_evidence", "")).strip():
        raise ValueError("Issuer identity evidence is required")
    if not str(item.get("publication_evidence", "")).strip():
        raise ValueError("Original publication evidence is required")
    timestamp(item.get("checked_at_utc"))
    precision = item.get("publication_precision")
    if precision == "timestamp":
        low = high = timestamp(item.get("published_at"))
    elif precision == "date":
        day = date.fromisoformat(item.get("published_date", ""))
        low = datetime.combine(day, time.min, ET)
        high = datetime.combine(day + timedelta(days=1), time.min, ET) - timedelta(seconds=1)
    else:
        raise ValueError("Publication precision must be date or timestamp")
    weekly_news = item.get("kind") == "news" and (news_contract or {}).get("news_contract_version") == 2
    if high > cutoff and not (weekly_news and precision == "date" and low.astimezone(ET).date() == cutoff.astimezone(ET).date()):
        raise ValueError("Publication may be after the historical cutoff")
    if item.get("kind") == "news":
        news_field(item, cutoff, news_contract)
        if low < window_start:
            raise ValueError("Publication may precede the news window")
        if not str(item.get("summary", "")).strip():
            raise ValueError("News needs a short factual summary")
    elif item.get("kind") == "earnings_date":
        earnings = date.fromisoformat(item.get("value", ""))
        if item.get("confirmation") != "issuer_confirmed" or earnings < cutoff.astimezone(ET).date():
            raise ValueError("Earnings date must be upcoming and issuer-confirmed")
        if item.get("event_basis") not in {"results_release", "earnings_call"}:
            raise ValueError("Distinguish results release from earnings call")
    elif item.get("kind") == "field_value":
        reviewed_value(item, cutoff, low)
    else:
        raise ValueError("Unsupported reviewed evidence kind")
    return low, high


def apply_reviewed(frame, evidence, *, compatibility=False):
    """Return preserved rows plus missing-only additions and an auditable report."""
    rows = [dict(row) for row in frame]
    by_ticker = {row["Ticker"]: row for row in rows}
    if len(by_ticker) != len(rows) or not all(by_ticker):
        raise ValueError("Baseline tickers must be unique and nonblank")
    cutoff, start = timestamp(evidence["cutoff"]), timestamp(evidence["news_window_start"])
    contract_version = validate_news_contract(evidence)
    report = {"rows_before": len(rows), "news_added": 0, "current_news_added": 0,
              "news_added_by_period": {field: 0 for field in NEWS_FIELDS}, "earnings_dates_added": 0,
              "fields_added": {}, "rejected": [], "kept_existing": [], "applied": [],
              "schema_repairs": [],
              "scope": "Reviewed source supplement; no claim of complete news coverage"}
    def publication_order(indexed):
        _, item = indexed
        if not isinstance(item, dict) or item.get("kind") not in (None, "", "news"):
            return float("-inf")
        try:
            normalized, _ = normalize_evidence_schema(item)
            value = normalized.get("published_at") if normalized["publication_precision"] == "timestamp" else normalized["published_date"]
            return dated_bounds(value)[0].timestamp()
        except (KeyError, TypeError, ValueError, OverflowError):
            return float("-inf")
    indexed_items = list(enumerate(evidence.get("items", [])))
    # Only new contracts choose the latest valid publication per missing bucket.
    # Historical imports keep their saved item ordering unchanged.
    if contract_version == 2:
        indexed_items.sort(key=publication_order, reverse=True)
    for item_index, raw_item in indexed_items:
        item = raw_item if isinstance(raw_item, dict) else {}
        symbol = str(item.get("ticker", ""))
        context = {"ticker": symbol, "field": item.get("field") or (
            "News Title" if item.get("kind") == "news" else "Earnings Date"),
            "kind": item.get("kind"), "item_index": item_index,
            "evidence_id": item.get("evidence_id", item.get("url"))}
        try:
            item, repairs = normalize_evidence_schema(raw_item)
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            report["rejected"].append({**context, "reason": str(exc)})
            continue
        if repairs:
            report["schema_repairs"].append({**context, "normalized_kind": item.get("kind"),
                                             "repairs": repairs})
        if symbol not in by_ticker:
            report["rejected"].append({**context, "reason": "Ticker absent from baseline"})
            continue
        try:
            low, _ = reviewed_item(item, cutoff, start, evidence)
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            report["rejected"].append({**context, "reason": str(exc)})
            continue
        row = by_ticker[symbol]
        is_news = item["kind"] == "news"
        is_value = item["kind"] == "field_value"
        field = item["field"] if is_value else news_field(item, cutoff, evidence) if is_news else "Earnings Date"
        context["field"] = field
        if compatibility and field == "Revenue Surprise %":
            field = "Revenue Surprise"
        if str(row.get(field) or "").strip():
            report["kept_existing"].append({"ticker": symbol, "field": field})
            continue
        if is_news and contract_version == 2:
            story_key = _story_url_key(item["url"])
            duplicate = next((bucket["title"] for bucket in NEWS_BUCKETS
                              if bucket["title"] != field and str(row.get(bucket["title"]) or "").strip()
                              and _story_url_key(row.get(bucket["url"])) == story_key), None)
            if duplicate:
                report["rejected"].append({**context, "reason": "Same source story already saved in " + duplicate})
                continue
        exact = item["publication_precision"] == "timestamp"
        published = item.get("published_at") if exact else item["published_date"]
        if is_news:
            bucket = next(bucket for bucket in NEWS_BUCKETS if bucket["title"] == field)
            row.update({field: item["summary"], bucket["date"]: low.astimezone(ET).strftime("%m/%d/%y"),
                        bucket["days"]: f"{calendar_age(published, cutoff, precision=item['publication_precision'])}d",
                        bucket["url"]: item["url"], bucket["published"]: published,
                        bucket["status"]: "VERIFIED_CHATGPT_SUPPLEMENT_PARTIAL"})
            report["news_added"] += 1
            report["news_added_by_period"][field] += 1
            report["current_news_added"] += field == "News Title"
        if is_news and field == "News Title":
            row.update({"News Title": item["summary"], "News URL": item["url"],
                "News Published At": item["published_at"] if exact else "",
                "News Published Date": low.astimezone(ET).date().isoformat(),
                "News Publication Precision": item["publication_precision"],
                "News Time": low.astimezone(ET).strftime("%Y-%m-%d %I:%M %p ET") if exact else f"{published} (time unavailable)",
                "News Status": "VERIFIED_CHATGPT_SUPPLEMENT_PARTIAL", "News Coverage Scope": "reviewed_original_publisher_only",
                "News Source Method": "ChatGPT web research; original publisher independently reviewed",
                "News Publication Cutoff UTC": cutoff.astimezone(timezone.utc).isoformat(),
                "News Enriched At UTC": item["checked_at_utc"], "News Keyless Pending": "True",
                "Daily Digest AI Status": "PENDING_GEMINI_AFTER_CHATGPT_SUPPLEMENT",
                "News Count Basis": "At least one reviewed article; total news coverage remains unknown"})
            if exact:
                row["News Age (Hours)"] = round((cutoff-low).total_seconds()/3600, 2)
            else:
                row["News Age (Hours)"] = ""
            try:
                row["News Count Lookback"] = max(1, int(float(row.get("News Count Lookback") or 0)))
            except (ValueError, TypeError):
                row["News Count Lookback"] = 1
            if low >= cutoff - timedelta(hours=24):
                try:
                    row["News Count 24H"] = max(1, int(float(row.get("News Count 24H") or 0)))
                except (ValueError, TypeError):
                    row["News Count 24H"] = 1
        elif is_value:
            value = reviewed_value(item, cutoff, low)
            row[field] = f"{value:.2f}%" if compatibility and item["unit"] == "percentage_points" else value
            row[field + " ChatGPT Source"] = item["url"]
            row[field + " ChatGPT As Of"] = item["as_of"]
            row[field + " ChatGPT Basis"] = item["basis"]
            report["fields_added"][field] = report["fields_added"].get(field, 0) + 1
        elif not is_news:
            row.update({"Earnings Date": item["value"], "Earnings Date Source": item["url"],
                        "Earnings Date Confirmation": "issuer_confirmed", "Earnings Date Event Basis": item["event_basis"],
                        "Earnings Date Announcement Published": published,
                        "Earnings Date Verified At UTC": item["checked_at_utc"]})
            report["earnings_dates_added"] += 1
        row["ChatGPT Supplement Cutoff"] = evidence["cutoff"]
        evidence_id = item.get("evidence_id", item["url"])
        saved_ids = str(row.get("ChatGPT Supplement Evidence ID") or "").split(" | ")
        row["ChatGPT Supplement Evidence ID"] = " | ".join(dict.fromkeys(x for x in [*saved_ids, evidence_id] if x))
        report["applied"].append({"ticker": symbol, "field": field, "source": item["url"],
                                  "precision": item["publication_precision"], "evidence_id": evidence_id})
    changed_tickers = {item["ticker"] for item in report["applied"]}
    for symbol in changed_tickers:
        row = by_ticker[symbol]
        if "Populated Field Count" in row:
            row["Populated Field Count"] = sum(bool(str(value or "").strip()) or value == 0
                for name, value in row.items() if name != "Populated Field Count")
    report["rows_after"] = len(rows)
    return rows, report


def apply_file(input_path, evidence_path, output_path, *, compatibility=False):
    source, evidence_file, destination = map(Path, (input_path, evidence_path, output_path))
    if destination.resolve() == source.resolve() or destination.exists():
        raise ValueError("Choose a new output file; historical files cannot be overwritten")
    raw = source.read_bytes()
    evidence = json.loads(evidence_file.read_text())
    digest = hashlib.sha256(raw).hexdigest()
    hash_key = "compatibility_baseline_sha256" if compatibility else "baseline_sha256"
    if digest != evidence.get(hash_key):
        raise ValueError("Baseline hash does not match reviewed evidence")
    with source.open(newline="") as handle:
        reader = csv.DictReader(handle)
        columns, frame = list(reader.fieldnames or []), list(reader)
    rows, report = apply_reviewed(frame, evidence, compatibility=compatibility)
    if evidence.get("news_contract_version") == 2:
        columns.extend(name for name in NEWS_USER_COLUMNS if name not in columns)
    if not compatibility or evidence.get("news_contract_version") == 2:
        for row in rows:
            for name in row:
                if name not in columns and (not compatibility or name in NEWS_USER_COLUMNS):
                    columns.append(name)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore" if compatibility else "raise")
        writer.writeheader()
        writer.writerows(rows)
    report.update(baseline_sha256=digest, input_columns=len(frame[0]) if frame else 0,
                  output_columns=len(columns), compatibility=compatibility,
                  output_sha256=hashlib.sha256(destination.read_bytes()).hexdigest())
    destination.with_suffix(".report.json").write_text(json.dumps(report, indent=2)+"\n")
    return report

