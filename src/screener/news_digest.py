"""Evidence-only Gemini digests over dated headlines already collected by the screener."""
from __future__ import annotations

from datetime import date, datetime, time as clock_time, timedelta, timezone
from zoneinfo import ZoneInfo
import json
import os
import re
import time
from typing import Any
from urllib.parse import urlparse

import pandas as pd
import requests


GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)
LOOKBACK = timedelta(days=4)
MAX_ARTICLES_PER_TICKER = 4
MAX_GEMINI_TICKERS = 40
MAX_GEMINI_INPUT_CHARS = 24_000
# Default request allowance covers a 500 ticker run at 40 tickers per request,
# including bounded retry room. The run coordinator may pass a smaller remainder.
MAX_GEMINI_BATCHES = 16
MAX_GEMINI_REQUESTS = 64
MAX_DIGEST_CHARS = 600
MAX_OUTPUT_TOKENS_PER_TICKER = 256
DIGEST_WARNING_LABELS = {
    "INVALID_EVIDENCE_REFERENCE": "Unverified: missing or invalid evidence references",
    "DIGEST_TOO_LONG": f"Over {MAX_DIGEST_CHARS} characters",
    "INVALID_EVIDENCE_REFERENCE_AND_TOO_LONG": (
        f"Unverified: missing or invalid evidence references; over {MAX_DIGEST_CHARS} characters"),
}

# Collector statuses that mean the feed could not establish an observed zero.
# Keep these outcomes visible when there is no dated evidence for Gemini.
UNAVAILABLE_NEWS_STATUSES = frozenset({
    "NEWS_SOURCE_FAILED", "NEWS_SOURCE_PARTIAL_NO_MATCH",
    "NEWS_SOURCE_UNVERIFIED", "NEWS_DISABLED",
})


def _ticker(value: Any) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip().upper().replace("-", ".")


def _blank(value: Any) -> bool:
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        pass
    return not str(value).strip()


def _is_gemini_digest(row: pd.Series) -> bool:
    """Keep only a completed Gemini digest when replaying the same evidence."""
    provider_value = row.get("Daily Digest Provider")
    method_value = row.get("Daily Digest Method")
    provider = "" if _blank(provider_value) else str(provider_value).strip().lower()
    method = "" if _blank(method_value) else str(method_value).strip()
    return (not _blank(row.get("Daily Digest"))
            and method == "gemini_headline_digest"
            and provider in {"", "gemini"})


def _published(value: Any) -> datetime | None:
    if _blank(value):
        return None
    parsed = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed.to_pydatetime()


def _headline_records(
    row: pd.Series, symbol: str, now: datetime, *,
    lookback_days: int = 4, strict_cutoff: bool = False,
) -> list[dict[str, Any]]:
    if type(lookback_days) is not int or lookback_days < 1:
        raise ValueError("lookback_days must be a positive integer")
    lookback = timedelta(days=lookback_days)
    # New recent-news contract uses New York calendar ages 0..7. Old
    # four-day runs retain their original elapsed-time evidence window.
    window_start = (datetime.combine(now.astimezone(ZoneInfo("America/New_York")).date()
                    - lookback, clock_time.min, ZoneInfo("America/New_York"))
                    if lookback_days == 7 else now - lookback)
    source = str(row.get("News Source Method") or row.get("News Source") or "").strip()
    records = []
    for slot in range(1, MAX_ARTICLES_PER_TICKER + 1):
        suffix = "" if slot == 1 else f" {slot}"
        title = re.sub(r"\s+", " ", str(row.get(f"News Title{suffix}") or "")).strip()
        url = str(row.get(f"News URL{suffix}") or "").strip()
        date_column = "News Published At" if slot == 1 else f"News Published At {slot}"
        raw_publication = row.get(date_column)
        raw_text = "" if _blank(raw_publication) else str(raw_publication).strip()
        # A source date in the timestamp column is still a date, never UTC midnight.
        raw_date = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_text))
        published = None if raw_date else _published(raw_publication)
        if strict_cutoff and published is not None:
            try:
                original = datetime.fromisoformat(raw_text.replace("Z", "+00:00"))
            except ValueError:
                continue
            if original.tzinfo is None or original.utcoffset() is None:
                continue
        parsed_url = urlparse(url)
        if (
            not title
            or parsed_url.scheme not in {"https", "http"}
            or not parsed_url.netloc
        ):
            continue
        company = row.get("Company")
        if not _blank(company):
            from .issuer_matching import direct_issuer_title
            slot_source = row.get(f"News Source{suffix}")
            if not (isinstance(slot_source, str) and slot_source == "Finviz (public quote page)") and not direct_issuer_title(title, symbol, company):
                continue
        dated = {}
        if published is not None:
            if published < window_start or published > now + (timedelta() if strict_cutoff else timedelta(minutes=5)):
                continue
            dated["published_at_utc"] = published.isoformat()
        elif raw_date or row.get(f"News Publication Precision{suffix}") == "date":
            # A date is not a clock time. Include it only when the whole local
            # publication day fits inside the evidence window.
            try:
                day = date.fromisoformat(raw_text if raw_date else str(row.get(f"News Published Date{suffix}", "")))
            except (TypeError, ValueError):
                continue
            start = datetime.combine(day, clock_time.min, ZoneInfo("America/New_York"))
            end = datetime.combine(day + timedelta(days=1), clock_time.min, ZoneInfo("America/New_York")) - timedelta(seconds=1)
            if start < window_start or end > now:
                continue
            dated.update(published_date=day.isoformat(), publication_precision="date")
        else:
            continue
        records.append({
            "evidence_id": f"{symbol}-{slot}",
            **dated,
            "title": title[:500],
            "url": url,
            "source_method": source[:120],
            "source_summary": _news_slot_text(row, ("News Summary", "News Article Summary"), slot, 600),
            "source": _news_slot_text(row, ("News Source",), slot, 120),
            "provenance": _news_slot_text(row, ("News Provenance",), slot, 160),
        })
    return records


def _news_slot_text(row: pd.Series, bases: tuple[str, ...], slot: int, limit: int) -> str:
    suffix = "" if slot == 1 else f" {slot}"
    # Numbered current articles and weekly buckets are different stories.
    # Only metadata from the exact current article slot may accompany it.
    candidates = [base + suffix for base in bases]
    for column in candidates:
        value = row.get(column)
        if not _blank(value):
            return re.sub(r"\s+", " ", str(value)).strip()[:limit]
    return ""


class DigestResults(dict):
    """Keep the returned text and its independent validation outcome."""
    def __init__(self):
        super().__init__()
        self.ticker_outcomes = {}
        self.batch_reports = []


def _citation_ids(digest):
    groups = re.findall(r"\[([^\[\]]*)\]", digest)
    if not groups or digest.count("[") != len(groups) or digest.count("]") != len(groups):
        return None
    tokens = [token for group in groups for token in re.split(r"[\s,;]+", group.strip())]
    return set(tokens) if tokens and all(tokens) else None


def _gemini_digest_batch(
    grouped: list[tuple[str, list[dict[str, Any]]]], api_key: str
) -> tuple[dict[str, str], str]:
    data = json.dumps(
        [{"ticker": symbol, "headlines": articles} for symbol, articles in grouped],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    prompt = (
        "Write a concise factual digest for each supplied ticker key, summarizing only the dated "
        "headlines and source-supplied summaries/descriptions provided. Use a supplied summary "
        "when useful. You have no article text beyond that supplied summary: do not imply "
        "you read linked articles, add outside facts, forecasts, sentiment, or investment "
        f"advice. Use at most {MAX_DIGEST_CHARS} characters including references. "
        "Keep the evidence ID for each supported statement in brackets, such as "
        "[XYZ-1]. Return JSON with a top-level digests array; each entry has string fields "
        "ticker and digest. Echo each ticker key exactly, including a bucket suffix if present. "
        "Each suffixed key is a separate time bucket; never combine evidence between keys. "
        "Omit a ticker key if its headlines do not support a useful summary.\n\n"
        f"Headline evidence JSON:\n{data}"
    )
    started = time.monotonic()
    response = requests.post(
        GEMINI_URL,
        headers={"x-goog-api-key": api_key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": max(1024, min(MAX_GEMINI_TICKERS, len(grouped))
                                       * MAX_OUTPUT_TOKENS_PER_TICKER),
            },
        },
        timeout=(5, 45),
    )
    response.raise_for_status()
    payload = response.json()
    text = payload["candidates"][0]["content"]["parts"][0]["text"]
    digests = DigestResults()
    report = {"tickers_submitted": len(grouped), "input_characters": len(data),
              "http_seconds": round(time.monotonic() - started, 3),
              "usage": payload.get("usageMetadata", {}),
              "finish_reason": payload.get("candidates", [{}])[0].get("finishReason")}
    digests.batch_reports.append(report)
    try:
        parsed = json.loads(text)
        if not isinstance(parsed, dict) or not isinstance(parsed.get("digests"), list):
            raise ValueError("Gemini response has no digest array")
    except (TypeError, ValueError) as exc:
        # There is no safe ticker mapping for this text; retain it in the receipt.
        status = "GEMINI_ERROR_" + type(exc).__name__.upper()
        report.update(outcome=status, unparsed_response=text, accepted=0, retained_with_warnings=0)
        return digests, status
    valid = {symbol for symbol, _ in grouped}
    valid_evidence = {
        symbol: {article["evidence_id"] for article in articles}
        for symbol, articles in grouped
    }
    digests.ticker_outcomes = {symbol: "MODEL_OMITTED_TICKER" for symbol, _ in grouped}
    unmatched_digests = []
    for entry in parsed.get("digests", []):
        if not isinstance(entry, dict):
            continue
        symbol = _ticker(entry.get("ticker"))
        digest = entry.get("digest")
        if not isinstance(digest, str) or not digest.strip():
            continue
        if symbol not in valid:
            unmatched_digests.append({"ticker": symbol, "digest": digest,
                                      "outcome": "UNEXPECTED_TICKER"})
            continue
        citations = _citation_ids(digest)
        invalid_reference = not citations or not citations.issubset(valid_evidence[symbol])
        too_long = len(digest) > MAX_DIGEST_CHARS
        status = ("INVALID_EVIDENCE_REFERENCE_AND_TOO_LONG" if invalid_reference and too_long
                  else "INVALID_EVIDENCE_REFERENCE" if invalid_reference
                  else "DIGEST_TOO_LONG" if too_long else "OK")
        if symbol in digests:
            # Keep every alternate in the receipt; prefer a valid digest in the CSV.
            if digests.ticker_outcomes[symbol] == "OK" or status != "OK":
                unmatched_digests.append({"ticker": symbol, "digest": digest, "outcome": status,
                                          "reason": "DUPLICATE_TICKER"})
                continue
            unmatched_digests.append({"ticker": symbol, "digest": digests[symbol],
                                      "outcome": digests.ticker_outcomes[symbol],
                                      "reason": "DUPLICATE_TICKER"})
        digests[symbol] = digest
        digests.ticker_outcomes[symbol] = status
    accepted = sum(status == "OK" for status in digests.ticker_outcomes.values())
    report.update(accepted=accepted, retained_with_warnings=len(digests) - accepted,
                  unmatched_digests=unmatched_digests, ticker_outcomes=digests.ticker_outcomes)
    if not digests:
        return digests, "NO_VALID_DIGESTS"
    return digests, "OK" if accepted == len(grouped) else "PARTIAL"


def _gemini_digests(
    records: dict[str, list[dict[str, Any]]], api_key: str,
    priority_tickers: set[str] | None = None,
    max_requests: int | None = None,
    on_batch=None,
    account_quota=None,
) -> tuple[dict[str, str], dict[str, str], str, int]:
    """Send bounded batches while retaining each ticker's independent outcome."""
    grouped = [(symbol, articles) for symbol, articles in records.items() if articles]
    if not grouped:
        return {}, {}, "NO_QUALIFYING_NEWS", 0
    grouped.sort(key=lambda pair: pair[1][0].get("published_at_utc") or pair[1][0].get("published_date", ""), reverse=True)
    if priority_tickers is not None:
        # Stable partition: preserve recency within each group, but do not let
        # a larger research universe consume the current strategy's call budget.
        grouped.sort(key=lambda pair: pair[0] not in priority_tickers)

    batches: list[list[tuple[str, list[dict[str, Any]]]]] = []
    statuses: dict[str, str] = {}
    pending: list[tuple[str, list[dict[str, Any]]]] = []
    for item in grouped:
        item_json = json.dumps(
            {"ticker": item[0], "headlines": item[1]},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if len(item_json) + 2 > MAX_GEMINI_INPUT_CHARS:
            statuses[item[0]] = "AI_INPUT_LIMIT"
            continue
        candidate = pending + [item]
        candidate_json = json.dumps(
            [{"ticker": symbol, "headlines": articles} for symbol, articles in candidate],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if pending and (
            len(candidate) > MAX_GEMINI_TICKERS
            or len(candidate_json) > MAX_GEMINI_INPUT_CHARS
        ):
            batches.append(pending)
            pending = [item]
        else:
            pending = candidate
    if pending:
        batches.append(pending)

    digests = DigestResults()
    calls = 0
    ledger = None
    ledger_error = False
    provider_stop = None
    usage_path = os.getenv("SCREENER_GEMINI_USAGE_PATH", "").strip()
    try:
        configured_budget = int(os.getenv("SCREENER_GEMINI_REQUEST_BUDGET", str(
            MAX_GEMINI_BATCHES if max_requests is None else max_requests)))
    except (TypeError, ValueError):
        configured_budget = MAX_GEMINI_BATCHES
        ledger_error = bool(usage_path)
    request_budget = min(MAX_GEMINI_REQUESTS, max(0, configured_budget))
    if max_requests is not None:
        try:
            request_budget = min(request_budget, max(0, int(max_requests)))
        except (TypeError, ValueError):
            request_budget = min(request_budget, MAX_GEMINI_BATCHES)
    if usage_path and not ledger_error:
        try:
            from .digest_budget import GeminiRequestBudget
            ledger = GeminiRequestBudget(
                usage_path,
                int(os.getenv("SCREENER_GEMINI_REQUEST_BUDGET", str(MAX_GEMINI_BATCHES))),
                run_id=os.getenv("SCREENER_GEMINI_RUN_ID", ""),
                cutoff=os.getenv("SCREENER_SOURCE_CUTOFF", ""),
            )
            ledger.used()  # Validate the shared state before any provider call.
        except Exception:
            ledger_error = True
    if account_quota is not None:
        if ledger is None:
            ledger_error = True
        else:
            # Reserve the per-run attempt within the account-wide atomic guard.
            account_quota.gemini_budget = ledger
    for batch in batches:
        if provider_stop:
            statuses.update({symbol: provider_stop for symbol, _ in batch})
            if on_batch is not None:
                on_batch(digests, dict(statuses), calls)
            continue
        if ledger_error:
            statuses.update({symbol: "GEMINI_REQUEST_BUDGET_LEDGER_ERROR" for symbol, _ in batch})
            if on_batch is not None:
                on_batch(digests, dict(statuses), calls)
            continue
        if calls >= request_budget:
            statuses.update({symbol: "GEMINI_REQUEST_BUDGET_EXHAUSTED" for symbol, _ in batch})
            if on_batch is not None:
                on_batch(digests, dict(statuses), calls)
            continue
        batch_digests = None
        # One retry for a transient server failure, counted inside the approved
        # run request budget. The current batch keeps priority over later batches.
        for attempt in range(2):
            reservation = None
            if account_quota is not None:
                # Byte length plus generous prompt/object overhead bounds input
                # tokens without needing a provider tokenizer or extra call.
                input_bytes = len(json.dumps(batch, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
                output_tokens = max(1024, min(MAX_GEMINI_TICKERS, len(batch)) * MAX_OUTPUT_TOKENS_PER_TICKER)
                blocked, reservation = account_quota.reserve(input_bytes + 2048 + 32 * len(batch) + output_tokens,
                                                               account_quota.run_deadline)
                if blocked:
                    provider_stop = blocked
                    statuses.update({symbol: blocked for symbol, _ in batch})
                    break
            elif ledger is not None:
                try:
                    if not ledger.reserve():
                        statuses.update({symbol: "GEMINI_REQUEST_BUDGET_EXHAUSTED" for symbol, _ in batch})
                        break
                except Exception:
                    statuses.update({symbol: "GEMINI_REQUEST_BUDGET_LEDGER_ERROR" for symbol, _ in batch})
                    ledger_error = True
                    break
            calls += 1
            try:
                batch_digests, batch_status = _gemini_digest_batch(batch, api_key)
                if account_quota is not None:
                    reports = getattr(batch_digests, "batch_reports", [])
                    account_quota.finish(reservation, {"usage": reports[0].get("usage", {}) if reports else {}})
                break
            except Exception as exc:
                response = getattr(exc, "response", None)
                code = getattr(response, "status_code", None)
                failure = f"GEMINI_ERROR_{code or type(exc).__name__.upper()}"
                headers = getattr(response, "headers", {})
                retry_after = headers.get("Retry-After")
                if account_quota is not None:
                    account_quota.finish(reservation, {"http_status": code, "rate_limits": headers})
                digests.batch_reports.append({"request_number": calls, "tickers_submitted": len(batch),
                    "outcome": failure, "retry_after": retry_after})
                try:
                    wait = max(0.0, float(retry_after)) if retry_after is not None else 2.0
                except (ValueError, TypeError):
                    wait = None
                if code in {401, 403, 429} or retry_after is not None and (wait is None or wait > 5):
                    provider_stop = f"GEMINI_PROVIDER_STOPPED_AFTER_{code or 'COOLDOWN'}"
                if not provider_stop and attempt == 0 and code in {502, 503, 504} and calls < request_budget:
                    time.sleep(max(2, wait or 0))
                    continue
                statuses.update({symbol: failure for symbol, _ in batch})
                break
        if batch_digests is None:
            if on_batch is not None:
                on_batch(digests, dict(statuses), calls)
            continue
        digests.update(batch_digests)
        digests.batch_reports.extend(getattr(batch_digests, "batch_reports", []))
        for symbol, _ in batch:
            outcome = getattr(batch_digests, "ticker_outcomes", {}).get(symbol)
            statuses[symbol] = outcome or ("OK" if symbol in batch_digests
                else "NO_DIGEST_RETURNED" if batch_status == "PARTIAL" else batch_status)
        if on_batch is not None:
            on_batch(digests, dict(statuses), calls)

    successes = sum(status == "OK" for status in statuses.values())
    if successes == len(statuses) and len(statuses) == len(grouped):
        overall = "OK"
    elif digests:
        overall = "PARTIAL"
    else:
        overall = next(iter(statuses.values()), "NO_VALID_DIGESTS")
    return digests, statuses, overall, calls



def _weekly_records(row, symbol, now, week):
    """Dated evidence from this bucket only, at the saved New York cutoff."""
    from .news_history import NEWS_BUCKETS, calendar_age, publication_eligible, news_slot
    if week == 1:
        records = _headline_records(row, symbol, now, lookback_days=7, strict_cutoff=True)
    else:
        bucket = NEWS_BUCKETS[week - 1]
        source_row = {"Ticker": symbol, "Company": row.get("Company")}
        for number in range(1, 5):
            slot = news_slot(bucket, number)
            raw = row.get(slot["published"])
            age = calendar_age(raw, now)
            if age is None or not bucket["min_age"] <= age <= bucket["max_age"] or not publication_eligible(raw, now):
                continue
            suffix = "" if number == 1 else f" {number}"
            for key, field in (("title", "News Title"), ("url", "News URL"),
                               ("published", "News Published At"), ("summary", "News Summary"),
                               ("source", "News Source"), ("provenance", "News Provenance")):
                source_row[field + suffix] = row.get(slot[key])
        records = _headline_records(pd.Series(source_row), symbol, now,
                                    lookback_days=29, strict_cutoff=True)
        for number, item in enumerate(records, 1):
            item["evidence_id"] = f"{symbol}-{week}w-{number}"
    for item in records:
        item.update(ticker=symbol, bucket=f"{week}w", cutoff=now.isoformat())
    return records


def _enrich_weekly_frame(frame, *, gemini_key, now, priority_tickers, max_requests, on_checkpoint):
    """Batch ticker/bucket items through the one atomic run request ledger."""
    from .news_history import NEWS_BUCKETS, WEEKLY_DIGEST_COLUMNS
    out = frame.copy()
    legacy = ("Daily Digest", "Daily Digest Method", "Daily Digest Provider", "Daily Digest AI Status",
              "News Evidence JSON")
    for column in (*WEEKLY_DIGEST_COLUMNS, *legacy, "News Status"):
        out[column] = out[column].astype(object) if column in out else ""
    if "Ticker" not in out:
        for week in range(1, 5):
            out[f"Digest {week}w AI Status"] = "TICKER_COLUMN_MISSING"
        out["Daily Digest AI Status"] = "SKIPPED"
        return out
    normalized = out["Ticker"].map(_ticker)
    duplicates = normalized[normalized.ne("") & normalized.duplicated(keep=False)]
    if not duplicates.empty:
        raise ValueError("Duplicate normalized digest tickers: " + ", ".join(sorted(set(duplicates))))
    now = now or datetime.now(timezone.utc)
    retained, records_by_item, row_items = {}, {}, {}
    def completed(row, prefix):
        return (not _blank(row.get(prefix)) and row.get(prefix + " Method") == "gemini_headline_digest"
                and (_blank(row.get(prefix + " Provider")) or str(row.get(prefix + " Provider")).lower() == "gemini"))
    for index, row in out.iterrows():
        symbol = _ticker(row.get("Ticker"))
        for week in range(1, 5):
            prefix = f"Digest {week}w"
            # The first bucket and Daily Digest are the same summary.
            if week == 1 and not completed(row, prefix) and _is_gemini_digest(row):
                for suffix in ("", " Method", " Provider", " AI Status"):
                    out.at[index, prefix + suffix] = row.get("Daily Digest" + suffix, "")
            keep = completed(out.loc[index], prefix)
            retained[index, week] = keep
            records = _weekly_records(row, symbol, now, week) if symbol else []
            key = symbol if week == 1 else f"{symbol}:{week}W"
            row_items[index, week] = (key, records)
            if not keep or _blank(out.at[index, prefix + " Evidence JSON"]):
                out.at[index, prefix + " Evidence JSON"] = json.dumps(records, ensure_ascii=False)
            if not keep or _blank(out.at[index, prefix + " Cutoff"]):
                out.at[index, prefix + " Cutoff"] = now.isoformat()
            if not keep:
                for suffix in ("", " Method", " Provider"):
                    out.at[index, prefix + suffix] = ""
                if records:
                    records_by_item[key] = records
    def sync_aliases():
        for suffix in ("", " Method", " Provider", " AI Status"):
            out["Daily Digest" + suffix] = out["Digest 1w" + suffix]
        out["News Evidence JSON"] = out["Digest 1w Evidence JSON"]
    default_status = "GEMINI_API_KEY_MISSING" if not gemini_key else "NO_QUALIFYING_NEWS"
    def apply_results(successes, statuses):
        for (index, week), (key, records) in row_items.items():
            prefix = f"Digest {week}w"
            if retained[index, week]:
                status = out.at[index, prefix + " AI Status"]
                if status not in DIGEST_WARNING_LABELS:
                    out.at[index, prefix + " AI Status"] = "EXISTING_DIGEST"
            elif key in successes:
                out.at[index, prefix] = successes[key]
                out.at[index, prefix + " Method"] = "gemini_headline_digest"
                out.at[index, prefix + " Provider"] = "gemini"
                out.at[index, prefix + " AI Status"] = statuses.get(key, "OK")
            else:
                news_status = out.at[index, NEWS_BUCKETS[week - 1]["status"]] if NEWS_BUCKETS[week - 1]["status"] in out else ""
                out.at[index, prefix + " AI Status"] = (statuses.get(key, default_status) if records
                    else news_status if news_status in UNAVAILABLE_NEWS_STATUSES else "NO_QUALIFYING_NEWS")
        sync_aliases()
    apply_results({}, {})
    calls = 0
    checkpoint_error = False
    def checkpoint(successes, statuses, request_count):
        nonlocal calls, checkpoint_error
        calls = request_count
        apply_results(successes, statuses)
        out.attrs["gemini_request_count"] = calls
        out.attrs["gemini_batch_reports"] = list(getattr(successes, "batch_reports", []))
        out.attrs["gemini_bucket_outcomes"] = dict(statuses)
        out.attrs["gemini_ticker_outcomes"] = {key: status for key, status in statuses.items() if ":" not in key}
        if on_checkpoint:
            try:
                on_checkpoint(out.copy())
            except Exception:
                checkpoint_error = True
                raise
    if gemini_key and records_by_item:
        priority = ({key for key in records_by_item if key.rsplit(":", 1)[0] in priority_tickers}
                    if priority_tickers is not None else None)
        try:
            successes, statuses, overall, calls = _gemini_digests(records_by_item, gemini_key,
                priority_tickers=priority, max_requests=max_requests, on_batch=checkpoint)
            checkpoint(successes, statuses, calls)
        except Exception as exc:
            # Already checkpointed successes survive a later batch/write error.
            for index, week in row_items:
                field = f"Digest {week}w AI Status"
                if (_blank(out.at[index, f"Digest {week}w"])
                        and out.at[index, field] != "NO_QUALIFYING_NEWS"):
                    out.at[index, field] = "GEMINI_ERROR_" + type(exc).__name__.upper()
            sync_aliases()
    out.attrs["gemini_request_count"] = calls
    if checkpoint_error:
        out.attrs["digest_checkpoint_error"] = True
    elif on_checkpoint:
        on_checkpoint(out)
    return out

def enrich_news_frame(
    frame: pd.DataFrame,
    *,
    gemini_key: str | None = None,
    now: datetime | None = None,
    priority_tickers: set[str] | None = None,
    lookback_days: int = 4,
    max_requests: int | None = None,
    on_checkpoint=None,
    account_quota=None,
) -> pd.DataFrame:
    """Summarize current dated collector headlines without fetching another news feed.

    Existing headline fields and digests are preserved. Gemini receives bounded
    batches containing only headlines, their collector dates, source method, and URLs.
    """
    if lookback_days == 7:
        return _enrich_weekly_frame(frame, gemini_key=gemini_key, now=now,
            priority_tickers=priority_tickers, max_requests=max_requests, on_checkpoint=on_checkpoint)
    out = frame.copy()
    columns = [
        "News Status", "News Evidence JSON", "Daily Digest AI Status",
        "News Published At 2", "News Published At 3", "Daily Digest",
        "Daily Digest Method", "Daily Digest Provider",
    ]
    for column in columns:
        if column not in out.columns:
            out[column] = ""
        else:
            out[column] = out[column].astype("object")
    if "Ticker" not in out.columns:
        out["News Status"] = "TICKER_COLUMN_MISSING"
        out["Daily Digest AI Status"] = "SKIPPED"
        return out

    now = now or datetime.now(timezone.utc)
    original_digest_by_index = {}
    for index, row in out.iterrows():
        keep = _is_gemini_digest(row)
        original_digest_by_index[index] = keep
        if not keep:
            # Source summaries, headline roundups and unverified old text are
            # evidence or historical inputs; Gemini owns the Daily Digest.
            out.at[index, "Daily Digest"] = ""
            out.at[index, "Daily Digest Method"] = ""
            out.at[index, "Daily Digest Provider"] = ""
    records_by_index: dict[Any, list[dict[str, Any]]] = {}
    records_by_ticker: dict[str, list[dict[str, Any]]] = {}
    for index, row in out.iterrows():
        symbol = _ticker(row.get("Ticker"))
        if not symbol:
            continue
        records = _headline_records(row, symbol, now, lookback_days=lookback_days)
        records_by_index[index] = records
        if records and not original_digest_by_index[index]:
            # Duplicate tickers are combined only when their evidence IDs do not collide.
            existing = records_by_ticker.setdefault(symbol, [])
            existing_ids = {item["evidence_id"] for item in existing}
            existing.extend(item for item in records if item["evidence_id"] not in existing_ids)

    digests: dict[str, str] = {}
    methods: dict[str, str] = {}
    providers: dict[str, str] = {}
    ai_status_by_ticker: dict[str, str] = {}
    ai_status = "GEMINI_API_KEY_MISSING" if not gemini_key else "NO_QUALIFYING_NEWS"
    # API summaries are evidence for Gemini only. Missing model output stays
    # blank; returned text is retained with any validation warning.
    gemini_records = dict(records_by_ticker)
    calls_used = 0
    request_count_seen = 0
    checkpoint_callback_failed = False
    if gemini_key and gemini_records:
        try:
            def checkpoint_batch(successes, statuses, request_count):
                nonlocal request_count_seen, checkpoint_callback_failed
                request_count_seen = request_count
                digests.update(successes)
                ai_status_by_ticker.update(statuses)
                for successful_symbol in successes:
                    methods[successful_symbol] = "gemini_headline_digest"
                    providers[successful_symbol] = "gemini"
                for idx, candidate in out.iterrows():
                    symbol = _ticker(candidate.get("Ticker"))
                    if symbol in successes and _blank(candidate.get("Daily Digest")):
                        out.at[idx, "Daily Digest"] = successes[symbol]
                        out.at[idx, "Daily Digest AI Status"] = statuses.get(symbol, "OK")
                        out.at[idx, "Daily Digest Method"] = "gemini_headline_digest"
                        out.at[idx, "Daily Digest Provider"] = "gemini"
                out.attrs["gemini_request_count"] = request_count
                out.attrs["gemini_batch_reports"] = list(getattr(successes, "batch_reports", []))
                if on_checkpoint is not None:
                    try:
                        on_checkpoint(out.copy())
                    except Exception:
                        checkpoint_callback_failed = True
                        raise
            quota_options = {} if account_quota is None else {"account_quota": account_quota}
            if priority_tickers is None:
                ai_digests, ai_status_by_ticker, ai_status, calls_used = _gemini_digests(
                    gemini_records, gemini_key, max_requests=max_requests,
                    on_batch=checkpoint_batch, **quota_options)
            else:
                ai_digests, ai_status_by_ticker, ai_status, calls_used = _gemini_digests(
                    gemini_records, gemini_key, priority_tickers, max_requests,
                    on_batch=checkpoint_batch, **quota_options)
            digests.update(ai_digests)
            out.attrs["gemini_batch_reports"] = list(getattr(ai_digests, "batch_reports", []))
            for symbol in ai_digests:
                methods[symbol], providers[symbol] = "gemini_headline_digest", "gemini"
        except Exception as exc:
            calls_used = request_count_seen
            code = getattr(getattr(exc, "response", None), "status_code", None)
            ai_status = f"GEMINI_ERROR_{code or type(exc).__name__.upper()}"

    for index, row in out.iterrows():
        symbol = _ticker(row.get("Ticker"))
        records = records_by_index.get(index, [])
        if _blank(row.get("News Status")):
            out.at[index, "News Status"] = (
                "EXISTING_SOURCE" if records
                else "NEWS_SOURCE_FAILED" if not _blank(row.get("News Error"))
                else "NO_QUALIFYING_NEWS"
            )
        out.at[index, "News Evidence JSON"] = json.dumps(records, ensure_ascii=False)
        if _blank(row.get("Daily Digest")) and symbol in digests:
            out.at[index, "Daily Digest"] = digests[symbol]
            out.at[index, "Daily Digest Method"] = methods.get(symbol, "")
            out.at[index, "Daily Digest Provider"] = providers.get(symbol, "")
        saved_status = row.get("Daily Digest AI Status")
        out.at[index, "Daily Digest AI Status"] = (
            (saved_status if saved_status in DIGEST_WARNING_LABELS else "EXISTING_DIGEST")
            if original_digest_by_index.get(index, False)
            else ai_status_by_ticker.get(symbol, "OK") if symbol in digests
            else ai_status_by_ticker.get(symbol, ai_status) if records
            else str(out.at[index, "News Status"])
            if str(out.at[index, "News Status"]) in UNAVAILABLE_NEWS_STATUSES
            else "NO_QUALIFYING_NEWS"
        )
    out.attrs["gemini_request_count"] = calls_used
    out.attrs["gemini_ticker_outcomes"] = {
        symbol: ai_status_by_ticker.get(symbol, ai_status) for symbol in gemini_records}
    if checkpoint_callback_failed:
        out.attrs["digest_checkpoint_error"] = True
    elif on_checkpoint is not None:
        on_checkpoint(out)
    return out


def enrich_from_environment(frame: pd.DataFrame) -> pd.DataFrame:
    priority = None
    if "Current Filter Match" in frame and "Ticker" in frame:
        from .profiles import truth_values
        priority = {_ticker(value) for value in frame.loc[truth_values(frame["Current Filter Match"]), "Ticker"]}
    return enrich_news_frame(frame, gemini_key=os.getenv("GEMINI_API_KEY"), priority_tickers=priority)
