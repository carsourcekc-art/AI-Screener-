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
MAX_ARTICLES_PER_TICKER = 3
MAX_GEMINI_TICKERS = 40
MAX_GEMINI_INPUT_CHARS = 24_000
# Default request allowance covers a 500 ticker run at 40 tickers per request,
# including bounded retry room. The run coordinator may pass a smaller remainder.
MAX_GEMINI_BATCHES = 16
MAX_GEMINI_REQUESTS = 64
MAX_DIGEST_CHARS = 300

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
            if not direct_issuer_title(title, symbol, company):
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
    """Keep per-ticker rejection reasons without changing the batch interface."""
    def __init__(self):
        super().__init__()
        self.rejection_statuses = {}
        self.batch_reports = []


def _citation_ids(digest):
    groups = re.findall(r"\[([^\[\]]*)\]", digest)
    if not groups or digest.count("[") != len(groups) or digest.count("]") != len(groups):
        return None
    tokens = [token for group in groups for token in re.split(r"[\s,;]+", group.strip())]
    return set(tokens) if tokens and all(tokens) else None


def _bounded_evidence_text(prefix, articles, text_key):
    chosen = articles[:2]
    references = [f" [{item['evidence_id']}]" for item in chosen]
    budget = max(0, (MAX_DIGEST_CHARS - len(prefix) - sum(map(len, references))
                     - 2 * max(0, len(chosen) - 1)) // max(1, len(chosen)))
    return prefix + "; ".join(str(item[text_key])[:budget].rstrip(" .") + reference
                               for item, reference in zip(chosen, references))


def _gemini_digest_batch(
    grouped: list[tuple[str, list[dict[str, Any]]]], api_key: str
) -> tuple[dict[str, str], str]:
    data = json.dumps(
        [{"ticker": symbol, "headlines": articles} for symbol, articles in grouped],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    prompt = (
        "Write one factual, concise sentence for each ticker, summarizing only the dated "
        "headlines and source-supplied summaries/descriptions provided. Use a supplied summary "
        "when useful. You have no article text beyond that supplied summary: do not imply "
        "you read linked articles, add outside facts, forecasts, sentiment, or investment "
        "advice. Use at most 300 characters including references. Keep the evidence ID for each supported statement in brackets, such as "
        "[XYZ-1]. Return JSON with a top-level digests array; each entry has string fields "
        "ticker and digest. Omit a ticker if its headlines do not support a useful summary.\n\n"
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
                "maxOutputTokens": min(6400, max(1024, len(grouped) * 160)),
            },
        },
        timeout=(5, 45),
    )
    response.raise_for_status()
    payload = response.json()
    text = payload["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(text)
    if not isinstance(parsed, dict) or not isinstance(parsed.get("digests"), list):
        raise ValueError("Gemini response has no digest array")
    valid = {symbol for symbol, _ in grouped}
    valid_evidence = {
        symbol: {article["evidence_id"] for article in articles}
        for symbol, articles in grouped
    }
    digests = DigestResults()
    digests.rejection_statuses = {symbol: "MODEL_OMITTED_TICKER" for symbol in valid}
    for entry in parsed.get("digests", []):
        if not isinstance(entry, dict):
            continue
        symbol = _ticker(entry.get("ticker"))
        digest = re.sub(r"\s+", " ", str(entry.get("digest") or "")).strip()
        citations = _citation_ids(digest)
        if symbol not in valid:
            continue
        if len(digest) > MAX_DIGEST_CHARS:
            digests.rejection_statuses[symbol] = "DIGEST_TOO_LONG"
            continue
        if symbol in valid and digest and citations and citations.issubset(valid_evidence[symbol]):
            digests[symbol] = digest
            digests.rejection_statuses.pop(symbol, None)
        else:
            digests.rejection_statuses[symbol] = "INVALID_EVIDENCE_REFERENCE"
    digests.batch_reports.append({"tickers_submitted": len(grouped), "input_characters": len(data),
        "http_seconds": round(time.monotonic() - started, 3), "accepted": len(digests),
        "ticker_outcomes": {symbol: "OK" if symbol in digests else digests.rejection_statuses[symbol] for symbol in valid},
        "usage": payload.get("usageMetadata", {}),
        "finish_reason": payload.get("candidates", [{}])[0].get("finishReason")})
    if not digests:
        return digests, "NO_VALID_DIGESTS"
    return digests, "OK" if len(digests) == len(grouped) else "PARTIAL"


def _gemini_digests(
    records: dict[str, list[dict[str, Any]]], api_key: str,
    priority_tickers: set[str] | None = None,
    max_requests: int | None = None,
    on_batch=None,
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
            if ledger is not None:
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
                break
            except Exception as exc:
                code = getattr(getattr(exc, "response", None), "status_code", None)
                failure = f"GEMINI_ERROR_{code or type(exc).__name__.upper()}"
                retry_after = getattr(getattr(exc, "response", None), "headers", {}).get("Retry-After")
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
            statuses[symbol] = (
                "OK" if symbol in batch_digests
                else (getattr(batch_digests, "rejection_statuses", {}).get(symbol)
                      or ("NO_DIGEST_RETURNED" if batch_status == "PARTIAL" else batch_status))
            )
        if on_batch is not None:
            on_batch(digests, dict(statuses), calls)

    successes = sum(status == "OK" for status in statuses.values())
    if successes == len(statuses) and len(statuses) == len(grouped):
        overall = "OK"
    elif successes:
        overall = "PARTIAL"
    else:
        overall = next(iter(statuses.values()), "NO_VALID_DIGESTS")
    return digests, statuses, overall, calls


def enrich_news_frame(
    frame: pd.DataFrame,
    *,
    gemini_key: str | None = None,
    now: datetime | None = None,
    priority_tickers: set[str] | None = None,
    lookback_days: int = 4,
    max_requests: int | None = None,
    on_checkpoint=None,
) -> pd.DataFrame:
    """Summarize current dated collector headlines without fetching another news feed.

    Existing headline fields and digests are preserved. Gemini receives bounded
    batches containing only headlines, their collector dates, source method, and URLs.
    """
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
    original_digest_by_index = {
        index: not _blank(row.get("Daily Digest"))
        for index, row in out.iterrows()
    }
    records_by_index: dict[Any, list[dict[str, Any]]] = {}
    records_by_ticker: dict[str, list[dict[str, Any]]] = {}
    for index, row in out.iterrows():
        symbol = _ticker(row.get("Ticker"))
        if not symbol:
            continue
        records = _headline_records(row, symbol, now, lookback_days=lookback_days)
        records_by_index[index] = records
        if records and _blank(row.get("Daily Digest")):
            # Duplicate tickers are combined only when their evidence IDs do not collide.
            existing = records_by_ticker.setdefault(symbol, [])
            existing_ids = {item["evidence_id"] for item in existing}
            existing.extend(item for item in records if item["evidence_id"] not in existing_ids)

    digests: dict[str, str] = {}
    methods: dict[str, str] = {}
    providers: dict[str, str] = {}
    for symbol, articles in records_by_ticker.items():
        summaries = [item for item in articles if len(item.get("source_summary", "")) >= 40]
        if summaries:
            digests[symbol] = _bounded_evidence_text("Source summary: ", summaries, "source_summary")
            methods[symbol], providers[symbol] = "source_summary", "news_api"
    ai_status_by_ticker: dict[str, str] = {}
    ai_status = "GEMINI_API_KEY_MISSING" if not gemini_key else "NO_QUALIFYING_NEWS"
    # API summaries are evidence for Gemini. Keep their labeled text only as a
    # fallback if Gemini is absent, omits the ticker or returns invalid text.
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
                for successful_symbol in successes:
                    methods[successful_symbol] = "gemini_headline_digest"
                    providers[successful_symbol] = "gemini"
                for idx, candidate in out.iterrows():
                    symbol = _ticker(candidate.get("Ticker"))
                    if symbol in successes and _blank(candidate.get("Daily Digest")):
                        out.at[idx, "Daily Digest"] = successes[symbol]
                        out.at[idx, "Daily Digest AI Status"] = "OK"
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
            if priority_tickers is None:
                ai_digests, ai_status_by_ticker, ai_status, calls_used = _gemini_digests(
                    gemini_records, gemini_key, max_requests=max_requests,
                    on_batch=checkpoint_batch)
            else:
                ai_digests, ai_status_by_ticker, ai_status, calls_used = _gemini_digests(
                    gemini_records, gemini_key, priority_tickers, max_requests,
                    on_batch=checkpoint_batch)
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
        elif _blank(row.get("Daily Digest")) and records:
            out.at[index, "Daily Digest"] = _bounded_evidence_text("Headline roundup: ", records, "title")
            out.at[index, "Daily Digest Method"] = "headline_roundup_fallback"
            out.at[index, "Daily Digest Provider"] = "source_headlines"
        out.at[index, "Daily Digest AI Status"] = (
            "EXISTING_DIGEST" if original_digest_by_index.get(index, False)
            else "SOURCE_SUMMARY" if symbol in digests and methods.get(symbol) == "source_summary"
            else "OK" if symbol in digests and methods.get(symbol) == "gemini_headline_digest"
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
