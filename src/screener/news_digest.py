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
MAX_GEMINI_INPUT_CHARS = 60_000
MAX_GEMINI_BATCHES = 4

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
    source = str(row.get("News Source Method") or "").strip()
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
        })
    return records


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
        "headlines provided. You have headlines and links, not article text: do not imply "
        "you read the linked articles, add outside facts, forecasts, sentiment, or investment "
        "advice. Keep the evidence ID for each supported statement in brackets, such as "
        "[XYZ-1]. Return JSON with a top-level digests array; each entry has string fields "
        "ticker and digest. Omit a ticker if its headlines do not support a useful summary.\n\n"
        f"Headline evidence JSON:\n{data}"
    )
    response = requests.post(
        GEMINI_URL,
        headers={"x-goog-api-key": api_key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": 4096,
            },
        },
        timeout=(5, 45),
    )
    response.raise_for_status()
    text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(text)
    valid = {symbol for symbol, _ in grouped}
    valid_evidence = {
        symbol: {article["evidence_id"] for article in articles}
        for symbol, articles in grouped
    }
    digests: dict[str, str] = {}
    for entry in parsed.get("digests", []):
        if not isinstance(entry, dict):
            continue
        symbol = _ticker(entry.get("ticker"))
        digest = re.sub(r"\s+", " ", str(entry.get("digest") or "")).strip()
        citations = set(re.findall(r"\[([^\[\]\s]+)\]", digest))
        if symbol in valid and digest and citations and citations.issubset(valid_evidence[symbol]):
            digests[symbol] = digest[:800]
    if not digests:
        return {}, "NO_VALID_DIGESTS"
    return digests, "OK" if len(digests) == len(grouped) else "PARTIAL"


def _gemini_digests(
    records: dict[str, list[dict[str, Any]]], api_key: str,
    priority_tickers: set[str] | None = None,
) -> tuple[dict[str, str], dict[str, str], str]:
    """Send bounded batches while retaining each ticker's independent outcome."""
    grouped = [(symbol, articles) for symbol, articles in records.items() if articles]
    if not grouped:
        return {}, {}, "NO_QUALIFYING_NEWS"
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

    digests: dict[str, str] = {}
    calls = 0
    for batch in batches:
        if calls >= MAX_GEMINI_BATCHES:
            statuses.update({symbol: "AI_INPUT_LIMIT" for symbol, _ in batch})
            continue
        batch_digests = None
        # One retry for a transient server failure, counted inside the existing
        # four-call limit. The current batch keeps priority over archive batches.
        for attempt in range(2):
            calls += 1
            try:
                batch_digests, batch_status = _gemini_digest_batch(batch, api_key)
                break
            except Exception as exc:
                code = getattr(getattr(exc, "response", None), "status_code", None)
                failure = f"GEMINI_ERROR_{code or type(exc).__name__.upper()}"
                if attempt == 0 and code in {502, 503, 504} and calls < MAX_GEMINI_BATCHES:
                    time.sleep(2)
                    continue
                statuses.update({symbol: failure for symbol, _ in batch})
                break
        if batch_digests is None:
            continue
        digests.update(batch_digests)
        for symbol, _ in batch:
            statuses[symbol] = (
                "OK" if symbol in batch_digests
                else "NO_DIGEST_RETURNED" if batch_status == "PARTIAL"
                else batch_status
            )

    successes = sum(status == "OK" for status in statuses.values())
    if successes == len(statuses) and len(statuses) == len(grouped):
        overall = "OK"
    elif successes:
        overall = "PARTIAL"
    else:
        overall = next(iter(statuses.values()), "NO_VALID_DIGESTS")
    return digests, statuses, overall


def enrich_news_frame(
    frame: pd.DataFrame,
    *,
    gemini_key: str | None = None,
    now: datetime | None = None,
    priority_tickers: set[str] | None = None,
    lookback_days: int = 4,
) -> pd.DataFrame:
    """Summarize current dated collector headlines without fetching another news feed.

    Existing headline fields and digests are preserved. Gemini receives bounded
    batches containing only headlines, their collector dates, source method, and URLs.
    """
    out = frame.copy()
    columns = [
        "News Status", "News Evidence JSON", "Daily Digest AI Status",
        "News Published At 2", "News Published At 3", "Daily Digest",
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
    ai_status_by_ticker: dict[str, str] = {}
    ai_status = "GEMINI_API_KEY_MISSING" if not gemini_key else "NO_QUALIFYING_NEWS"
    if gemini_key and records_by_ticker:
        try:
            if priority_tickers is None:
                digests, ai_status_by_ticker, ai_status = _gemini_digests(records_by_ticker, gemini_key)
            else:
                digests, ai_status_by_ticker, ai_status = _gemini_digests(records_by_ticker, gemini_key, priority_tickers)
        except Exception as exc:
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
        out.at[index, "Daily Digest AI Status"] = (
            "OK" if symbol in digests and _blank(row.get("Daily Digest"))
            else "EXISTING_DIGEST" if not _blank(row.get("Daily Digest"))
            else ai_status_by_ticker.get(symbol, ai_status) if records
            else str(out.at[index, "News Status"])
            if str(out.at[index, "News Status"]) in UNAVAILABLE_NEWS_STATUSES
            else "NO_QUALIFYING_NEWS"
        )
    return out


def enrich_from_environment(frame: pd.DataFrame) -> pd.DataFrame:
    priority = None
    if "Current Filter Match" in frame and "Ticker" in frame:
        from .profiles import truth_values
        priority = {_ticker(value) for value in frame.loc[truth_values(frame["Current Filter Match"]), "Ticker"]}
    return enrich_news_frame(frame, gemini_key=os.getenv("GEMINI_API_KEY"), priority_tickers=priority)
