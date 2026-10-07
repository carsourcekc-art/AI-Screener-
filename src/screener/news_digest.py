"""Bounded Alpha Vantage news intake and evidence-only Gemini digests."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
import re
from typing import Any

import pandas as pd
import requests


ALPHA_VANTAGE_URL = "https://www.alphavantage.co/query"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)
LOOKBACK = timedelta(days=4)
MAX_ARTICLES_PER_TICKER = 3
MAX_GEMINI_TICKERS = 200
MAX_GEMINI_INPUT_CHARS = 120_000


class _AlphaVantageResponseError(Exception):
    """Provider response category safe to expose in row status values."""

    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


def _information_category(value: Any) -> str:
    """Classify common Alpha Vantage information responses without exposing their text."""
    message = str(value).casefold()
    if ("invalid" in message or "not valid" in message) and ("key" in message or "apikey" in message):
        return "KEY_REJECTED"
    if any(term in message for term in ("premium", "subscription", "plan restriction", "upgrade")):
        return "PLAN_ACCESS"
    if any(term in message for term in ("rate limit", "per minute", "per day", "frequency", "call limit")):
        return "RATE_LIMIT"
    return "INFORMATION"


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
    if not value:
        return None
    try:
        return datetime.strptime(str(value), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _records(
    feed: list[dict[str, Any]], symbols: set[str], now: datetime
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, dict[str, int]]]:
    result: dict[str, list[dict[str, Any]]] = {symbol: [] for symbol in symbols}
    for item in feed:
        if not isinstance(item, dict):
            continue
        published = _published(item.get("time_published"))
        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
        url = str(item.get("url") or "").strip()
        if not title or not url.startswith("https://") or published is None:
            continue
        if not now - LOOKBACK <= published <= now + timedelta(minutes=5):
            continue
        for sentiment in item.get("ticker_sentiment") or []:
            if not isinstance(sentiment, dict):
                continue
            symbol = _ticker(sentiment.get("ticker"))
            if symbol not in result:
                continue
            try:
                relevance = float(sentiment.get("relevance_score", 0))
            except (TypeError, ValueError):
                relevance = 0.0
            if relevance < 0.1:
                continue
            records = result[symbol]
            if any(record["url"] == url for record in records):
                continue
            records.append({
                "title": title,
                "url": url,
                "published_at_utc": published.isoformat(),
                "publisher": str(item.get("source") or "Alpha Vantage"),
                "summary": re.sub(r"\s+", " ", str(item.get("summary") or "")).strip()[:500],
                "relevance_score": relevance,
                "sentiment": str(sentiment.get("ticker_sentiment_label") or ""),
            })
    counts: dict[str, dict[str, int]] = {}
    for symbol, records in result.items():
        records.sort(key=lambda record: record["published_at_utc"], reverse=True)
        counts[symbol] = {
            "lookback": len(records),
            "24h": sum(
                now - datetime.fromisoformat(record["published_at_utc"]) <= timedelta(hours=24)
                for record in records
            ),
        }
        del records[MAX_ARTICLES_PER_TICKER:]
        for index, record in enumerate(records, start=1):
            record["evidence_id"] = f"{symbol}-{index}"
    return result, counts


def _gemini_digests(records: dict[str, list[dict[str, Any]]], api_key: str) -> tuple[dict[str, str], str]:
    grouped = [(symbol, articles) for symbol, articles in records.items() if articles]
    if not grouped:
        return {}, "NO_QUALIFYING_NEWS"
    grouped.sort(key=lambda pair: pair[1][0]["published_at_utc"], reverse=True)
    if len(grouped) > MAX_GEMINI_TICKERS:
        return {}, "AI_INPUT_LIMIT"
    evidence = [{"ticker": symbol, "articles": articles} for symbol, articles in grouped]
    data = json.dumps(evidence, ensure_ascii=False, separators=(",", ":"))
    if len(data) > MAX_GEMINI_INPUT_CHARS:
        return {}, "AI_INPUT_LIMIT"
    prompt = (
        "Write a factual 1-2 sentence daily news digest for each ticker using only the supplied "
        "article evidence. Do not add outside facts, forecasts, or investment advice. Keep each "
        "digest concise and include the supporting evidence IDs in brackets, such as [XYZ-1]. "
        "Return JSON only in this shape: {\"digests\":[{\"ticker\":\"XYZ\","
        "\"digest\":\"...\"}]}. If the evidence does not support a useful summary, omit that ticker.\n\n"
        f"Evidence JSON:\n{data}"
    )
    response = requests.post(
        GEMINI_URL,
        headers={"x-goog-api-key": api_key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 8192},
        },
        timeout=(5, 45),
    )
    response.raise_for_status()
    body = response.json()
    text = body["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(text)
    digests: dict[str, str] = {}
    valid = {symbol for symbol, _ in grouped}
    valid_evidence = {
        symbol: {article["evidence_id"] for article in articles}
        for symbol, articles in grouped
    }
    for entry in parsed.get("digests", []):
        symbol = _ticker(entry.get("ticker"))
        digest = re.sub(r"\s+", " ", str(entry.get("digest") or "")).strip()
        citations = set(re.findall(r"\[([^\[\]\s]+)\]", digest))
        if symbol in valid and digest and citations and citations.issubset(valid_evidence[symbol]):
            digests[symbol] = digest[:800]
    if not digests:
        return {}, "NO_VALID_DIGESTS"
    return digests, "OK" if len(digests) == len(grouped) else "PARTIAL"


def enrich_news_frame(
    frame: pd.DataFrame,
    *,
    alpha_key: str | None = None,
    gemini_key: str | None = None,
    now: datetime | None = None,
) -> pd.DataFrame:
    """Enrich blank news cells from one market-wide API fetch and one Gemini batch.

    All network/model errors become per-row statuses; they do not stop screening.
    Existing news and digest values are kept intact.
    """
    out = frame.copy()
    columns = [
        "News Status", "News AV Status", "News Evidence JSON", "Daily Digest AI Status",
        "News Count 24H", "News Count Lookback", "News Source Method",
        "News Time", "News Title", "News Title 2", "News Title 3",
        "News URL", "News URL 2", "News URL 3", "News Published At",
        "Daily Digest",
    ]
    for column in columns:
        if column not in out.columns:
            out[column] = 0 if column in ("News Count 24H", "News Count Lookback") else ""
    if "Ticker" not in out.columns:
        out["News Status"] = "TICKER_COLUMN_MISSING"
        out["Daily Digest AI Status"] = "SKIPPED"
        return out
    if not alpha_key:
        out["News AV Status"] = out["News AV Status"].fillna("").replace("", "ALPHA_VANTAGE_KEY_MISSING")
        out["Daily Digest AI Status"] = out["Daily Digest AI Status"].fillna("").replace("", "SKIPPED")
        return out

    now = now or datetime.now(timezone.utc)
    try:
        response = requests.get(
            ALPHA_VANTAGE_URL,
            params={"function": "NEWS_SENTIMENT", "sort": "LATEST", "limit": 1000, "apikey": alpha_key},
            timeout=(5, 25),
        )
        response.raise_for_status()
        body = response.json()
        if not isinstance(body, dict):
            raise _AlphaVantageResponseError("INVALID_RESPONSE")
        if "Note" in body:
            raise _AlphaVantageResponseError("RATE_LIMIT")
        if "Information" in body:
            raise _AlphaVantageResponseError(_information_category(body["Information"]))
        if "Error Message" in body:
            raise _AlphaVantageResponseError("API_ERROR")
        feed = body.get("feed")
        if not isinstance(feed, list):
            raise _AlphaVantageResponseError("INVALID_RESPONSE")
    except Exception as exc:
        response_status = getattr(getattr(exc, "response", None), "status_code", None)
        if response_status is not None:
            category = str(response_status)
        elif isinstance(exc, _AlphaVantageResponseError):
            category = exc.category
        elif isinstance(exc, requests.Timeout):
            category = "TIMEOUT"
        elif isinstance(exc, requests.ConnectionError):
            category = "CONNECTION"
        else:
            category = "REQUEST"
        status = f"ALPHA_VANTAGE_ERROR_{category}"
        out["News AV Status"] = out["News AV Status"].fillna("").replace("", status)
        out["Daily Digest AI Status"] = out["Daily Digest AI Status"].fillna("").replace("", "SKIPPED")
        return out

    symbols = {_ticker(value) for value in out["Ticker"].tolist() if _ticker(value)}
    records, counts = _records(feed, symbols, now)
    ai_status = "GEMINI_API_KEY_MISSING" if not gemini_key else "NO_QUALIFYING_NEWS"
    digests: dict[str, str] = {}
    if gemini_key and any(records.values()):
        try:
            digests, ai_status = _gemini_digests(records, gemini_key)
        except Exception as exc:
            code = getattr(getattr(exc, "response", None), "status_code", None)
            ai_status = f"GEMINI_ERROR_{code or type(exc).__name__.upper()}"

    for index, row in out.iterrows():
        symbol = _ticker(row.get("Ticker"))
        has_existing_news = any(
            not _blank(row.get(column))
            for column in ("News Title", "News Title 2", "News Title 3", "News URL", "Daily Digest")
        )
        articles = records.get(symbol, [])
        av_status = "OK" if counts.get(symbol, {}).get("lookback", 0) else "NO_QUALIFYING_NEWS"
        out.at[index, "News AV Status"] = av_status
        if _blank(row.get("News Status")):
            out.at[index, "News Status"] = "EXISTING_SOURCE" if has_existing_news else av_status
        out.at[index, "News Evidence JSON"] = json.dumps(articles, ensure_ascii=False) if articles else "[]"
        out.at[index, "News Count Lookback"] = counts.get(symbol, {}).get("lookback", 0)
        out.at[index, "News Count 24H"] = counts.get(symbol, {}).get("24h", 0)
        if articles:
            for slot, article in enumerate(articles, start=1):
                suffix = "" if slot == 1 else f" {slot}"
                for field, value in (("News Title", article["title"]), ("News URL", article["url"])):
                    column = field + suffix
                    if _blank(row.get(column)):
                        out.at[index, column] = value
                if slot == 1 and _blank(row.get("News Published At")):
                    out.at[index, "News Published At"] = article["published_at_utc"]
                if slot == 1 and _blank(row.get("News Time")):
                    out.at[index, "News Time"] = article["published_at_utc"]
        if _blank(row.get("News Source Method")) and articles:
            out.at[index, "News Source Method"] = "ALPHA_VANTAGE_NEWS_SENTIMENT"
        current_digest = row.get("Daily Digest")
        if _blank(current_digest) and symbol in digests:
            out.at[index, "Daily Digest"] = digests[symbol]
        out.at[index, "Daily Digest AI Status"] = (
            "OK" if symbol in digests else ai_status if articles else "NO_QUALIFYING_NEWS"
        )
    return out


def enrich_from_environment(frame: pd.DataFrame) -> pd.DataFrame:
    return enrich_news_frame(
        frame,
        alpha_key=os.getenv("ALPHA_VANTAGE"),
        gemini_key=os.getenv("GEMINI_API_KEY"),
    )
