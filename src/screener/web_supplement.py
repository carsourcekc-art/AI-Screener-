"""Verified ChatGPT candidate imports; environment keys never enable API searches."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from collectors.keyless_fields import checkpoint, merge_verified_news_fields
from collectors.news_ledger import RollingFeedResult, canonical_url, verify_article
from collectors.news_sources import publication_time, _public_url
from .source_runtime import BoundedHttpClient
from .news_digest import _blank

MISSING_FIELDS = ("Earnings Date", "Revenue Surprise", "EPS Growth This Year", "LT Debt/Equity", "Insider Transactions")
MARKET_DOMAINS = {"reuters.com", "apnews.com", "cnbc.com", "federalreserve.gov", "bls.gov", "bea.gov", "treasury.gov"}
EXCLUDED_DOMAINS = {"bigdata.com", "tipranks.com", "thefly.com", "theflyonthewall.com"}
GROUPS = {
    "Offering/Dilution Flag": (["offering", "dilution", "registered direct", "private placement", "at-the-market"], "Offering/Dilution"),
    "FDA/Clinical Flag": (["fda", "clinical", "trial", "phase 1", "phase 2", "phase 3"], "FDA/Clinical"),
    "Earnings/Guidance Flag": (["earnings", "revenue", "guidance", "financial results"], "Earnings/Guidance"),
    "M&A Flag": (["acquisition", "merger", "buyout", "acquire"], "M&A"),
    "Contract/Partnership Flag": (["contract", "award", "order", "partnership", "agreement"], "Contract/Partnership"),
    "Analyst News Flag": (["upgrade", "downgrade", "price target", "rating"], "Analyst Action"),
}


def _domain_in(url, domains):
    host = (urlparse(url).hostname or "").lower()
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def _allowed_url(url):
    return _public_url(url) and not _domain_in(url, EXCLUDED_DOMAINS)


def _sources(payload):
    urls, texts, searches = set(), [], 0
    for item in payload.get("output", []):
        if item.get("type") == "web_search_call":
            searches += 1
            urls.update(canonical_url(s.get("url", "")) for s in item.get("action", {}).get("sources", []) if s.get("url"))
        if item.get("type") == "message":
            for part in item.get("content", []):
                if part.get("type") == "output_text":
                    texts.append(part.get("text", ""))
                    urls.update(canonical_url(a["url"]) for a in part.get("annotations", []) if a.get("type") == "url_citation" and a.get("url"))
    text = "\n".join(texts).strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    return json.loads(text), {url for url in urls if _allowed_url(url)}, searches


def discover(query, cutoff, *, api_key, model="gpt-6-luna", http=None):
    """One low-reasoning Responses request, with at most two hosted tool calls."""
    prompt = (
        f"Research cutoff is {cutoff.isoformat()}. News window starts {(cutoff-timedelta(days=4)).isoformat()}. "
        "Search the web. Return JSON only with articles and field_candidates arrays. "
        "Articles: ticker, title, url, published_at (original timezone-aware publication time). "
        "Return at most 3 relevant articles; omit undated, unrelated, promotional and speculative items. "
        "Use source URLs from the actual web search. Field candidates: ticker, field, value, as_of, url, evidence. "
        "Do not estimate or calculate missing financial numbers, mix periods or imply consensus without a source. "
        "Prefer issuer newsrooms and SEC filings. Do not use Bigdata, TipRanks or The Fly. "
        "Omit anything unproved. All returned facts must have been available by the cutoff.\n" + query
    )
    response = (http or requests).post(
        "https://api.openai.com/v1/responses",
        headers={"Authorization": "Bearer " + api_key},
        json={"model": model, "reasoning": {"effort": "low"}, "store": False,
              "tools": [{"type": "web_search", "search_context_size": "low",
                         "filters": {"blocked_domains": sorted(EXCLUDED_DOMAINS)}}],
              "tool_choice": {"type": "web_search"}, "max_tool_calls": 2,
              "include": ["web_search_call.action.sources"], "max_output_tokens": 2400, "input": prompt},
        timeout=(5, 50),
    )
    response.raise_for_status()
    payload = response.json()
    result, urls, search_count = _sources(payload)
    if not search_count:
        raise ValueError("No web search was performed")
    articles = [dict(row, discovery_method="GPT web search") for row in result.get("articles", [])[:3]
                if isinstance(row, dict) and canonical_url(row.get("url", "")) in urls]
    fields = [row for row in result.get("field_candidates", [])[:5]
              if isinstance(row, dict) and row.get("field") in MISSING_FIELDS
              and canonical_url(row.get("url", "")) in urls]
    return {"articles": articles, "field_candidates": fields,
            "usage": payload.get("usage", {}), "web_search_calls": search_count,
            "response_id": payload.get("id"), "source_urls": sorted(urls)}


def verify_candidate(item, row, cutoff, client, *, market=False):
    """Model/plugin metadata is insufficient: independently fetch the original page."""
    url = item.get("url", "")
    if not _allowed_url(url):
        return None, "INVALID_URL"
    if not market and str(item.get("ticker", "")).upper().replace("-", ".") != str(row.get("Ticker", "")).upper().replace("-", "."):
        return None, "TICKER_MISMATCH"
    host = (urlparse(url).hostname or "").lower()
    if market and not any(host == domain or host.endswith("." + domain) for domain in MARKET_DOMAINS):
        return None, "UNREVIEWED_MARKET_PUBLISHER"
    try:
        response = client.get(url, allow_redirects=True, timeout=8)
        response.raise_for_status()
        if not _allowed_url(response.url) or market and not _domain_in(response.url, MARKET_DOMAINS):
            return None, "UNREVIEWED_REDIRECT"
        story, reason = verify_article(
            response.content, response.url, row.get("Ticker", ""), row.get("Company", ""),
            issuer_host=(urlparse(response.url).hostname if market else None),
        )
        if not story:
            return None, reason
        stamp = publication_time(story["content"]["pubDate"])
        if not stamp or not cutoff - timedelta(days=4) <= stamp <= cutoff:
            return None, "OUTSIDE_NEWS_WINDOW"
        return story, "VERIFIED_ORIGINAL_PUBLICATION"
    except Exception as exc:
        return None, type(exc).__name__


def supplement(frame, cutoff, destination, cache_dir, *, max_tickers=5, model="gpt-6-luna",
               candidates_path=None, progress=None, on_checkpoint=None,
               api_key=None, discoverer=None, client=None):
    out = frame.copy()
    destination, cache_dir = Path(destination), Path(cache_dir)
    destination.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    report = {"model": model, "reasoning": "low", "requests": 0, "web_search_calls": 0,
              "verified_articles": 0, "field_candidates_applied": 0, "rows": [], "market_headlines": [],
              "status": "CHATGPT_HANDOFF_REQUIRED", "scope": "ChatGPT web/plugin findings require publisher verification; numeric candidates remain research only"}
    client = client or BoundedHttpClient(request_limit=40, deadline_seconds=390,
                                         min_interval_seconds=.5, max_body_bytes=2_000_000)
    manual = []
    if candidates_path and Path(candidates_path).exists():
        supplied = json.loads(Path(candidates_path).read_text())
        if supplied.get("target_session") == cutoff.astimezone(ZoneInfo("America/New_York")).date().isoformat():
            manual = supplied.get("articles", [])[:30]
        else:
            report["manual_import_status"] = "SESSION_MISMATCH"
    # Mike's supplement runs in ChatGPT using connected search/plugins. A key in
    # the GitHub environment must never silently enable the mistaken API route.
    # Explicit injection remains available for isolated legacy/offline tests.
    key = api_key or ""
    handoff_rows = []
    for _, row in out.iterrows():
        fields = [name for name in MISSING_FIELDS if _blank(row.get(name))]
        if _blank(row.get("News Title")):
            fields.insert(0, "News Title")
        if fields:
            handoff_rows.append({"ticker": str(row.get("Ticker", "")),
                                 "company": str(row.get("Company", "")), "missing_fields": fields})
    checkpoint(destination / "chatgpt_missing_fields.json", {
        "target_session": cutoff.astimezone(ZoneInfo("America/New_York")).date().isoformat(),
        "cutoff": cutoff.isoformat(), "rows": handoff_rows,
        "workflow": "ChatGPT reviews web/plugin sources, verifies findings and saves a dated supplement in GitHub",
        "automatic_gpt_api_enabled": False,
    })
    discoverer = discoverer or discover
    verified_path = cache_dir / "verified_news.json"
    try:
        saved_stories = json.loads(verified_path.read_text())
        if not isinstance(saved_stories, list):
            saved_stories = []
    except (OSError, ValueError):
        saved_stories = []
    def reusable(item):
        if not isinstance(item, dict) or not isinstance(item.get("content"), dict):
            return False
        content = item["content"]
        stamp = publication_time(content.get("pubDate"))
        url = content.get("canonicalUrl", {})
        return (isinstance(url, dict) and _allowed_url(url.get("url", ""))
                and item.get("publication_verified") and stamp is not None
                and cutoff - timedelta(days=4) <= stamp <= cutoff)
    saved_stories = [item for item in saved_stories if reusable(item)]
    for index, row in out.iterrows():
        old = [story for story in saved_stories if story.get("ticker") == str(row.get("Ticker", ""))]
        if old:
            fields = merge_verified_news_fields(row.to_dict(), RollingFeedResult(tuple(old), ("Saved independently verified article",), (), "partial", 1), cutoff, GROUPS)
            for column, value in fields.items():
                if column not in out:
                    out[column] = None
                if isinstance(value, str) and out[column].dtype.kind not in {"O", "U", "S"}:
                    out[column] = out[column].astype(object)
                out.at[index, column] = value
    missing = out.get("News Title", pd.Series(index=out.index, dtype=object)).fillna("").astype(str).str.strip().eq("")
    def response_cache(symbol):
        identity = hashlib.sha256((cutoff.isoformat() + str(symbol) + model).encode()).hexdigest()
        return cache_dir / (identity + ".json")
    missing_rows = out.loc[missing].copy()
    missing_rows["_web_already_queried"] = missing_rows["Ticker"].map(lambda value: response_cache(value).exists())
    selected = missing_rows.sort_values("_web_already_queried", kind="stable").head(max_tickers).drop(columns=["_web_already_queried"])

    jobs = [(i, row.to_dict(), False) for i, row in selected.iterrows()]
    # One separate macro query supplies at most two independently verified market headlines.
    if key:
        jobs.append((None, {"Ticker": "MARKET", "Company": "US stock market"}, True))
    # Interactive plugin exports can be verified even when no API key is present.
    for index, row in out.iterrows():
        if any(str(item.get("ticker", "")) == str(row.get("Ticker", "")) for item in manual) and index not in selected.index:
            jobs.append((index, row.to_dict(), False))
    for index, row, market in jobs:
        symbol = str(row.get("Ticker", ""))
        record = {"ticker": symbol, "status": "CHATGPT_HANDOFF_REQUIRED", "verified": 0, "rejections": []}
        articles = [item for item in manual if item.get("ticker") == symbol]
        if key:
            identity = hashlib.sha256((cutoff.isoformat() + symbol + model).encode()).hexdigest()
            cached = cache_dir / (identity + ".json")
            try:
                if cached.exists():
                    found = json.loads(cached.read_text())
                    record["status"] = "REUSED_SAVED_RESPONSE"
                else:
                    fields = [name for name in MISSING_FIELDS if _blank(row.get(name))]
                    query = "US stock market: up to two major market-moving headlines from this session." if market else f"Issuer {row.get('Company')} ({symbol}); missing fields {fields}. Find issuer-specific news and sourced field candidates."
                    report["requests"] += 1
                    found = discoverer(query, cutoff, api_key=key, model=model)
                    checkpoint(cached, found)
                    record["status"] = "SEARCHED"
                    report["web_search_calls"] += found.get("web_search_calls", 0)
                record["usage"] = found.get("usage", {})
                record["field_candidates"] = found.get("field_candidates", [])
                articles.extend(found.get("articles", []))
            except Exception as exc:
                code = getattr(getattr(exc, "response", None), "status_code", None)
                record["status"] = f"OPENAI_ERROR_{code or type(exc).__name__}"
                if code in {400, 401, 402, 403, 404, 422, 429}:
                    key = ""  # Preserve work; do not multiply access/quota failures.
        verified = []
        for item in articles[:3]:
            story, reason = verify_candidate(item, row, cutoff, client, market=market)
            if story:
                verified.append(story)
                if not market:
                    story["ticker"] = symbol
                    story["verified_at_utc"] = datetime.now(timezone.utc).isoformat()
                    saved_stories = [old for old in saved_stories if canonical_url(old["content"]["canonicalUrl"]["url"]) != canonical_url(story["content"]["canonicalUrl"]["url"]) or old.get("ticker") != symbol]
                    saved_stories.append(story)
                    checkpoint(verified_path, saved_stories)
                if market:
                    content = story["content"]
                    report["market_headlines"].append({"title": content["title"], "url": content["canonicalUrl"]["url"], "published_at": content["pubDate"]})
            else:
                record["rejections"].append(reason)
        record["verified"] = len(verified)
        report["verified_articles"] += len(verified)
        if verified and not market:
            observed = RollingFeedResult(tuple(verified), ("Independent web/plugin publisher verification",), (), "partial", 1)
            fields = merge_verified_news_fields(row, observed, cutoff, GROUPS)
            for column, value in fields.items():
                if column not in out:
                    out[column] = None
                if isinstance(value, str) and out[column].dtype.kind not in {"O", "U", "S"}:
                    out[column] = out[column].astype(object)
                out.at[index, column] = value
        report["rows"].append(record)
        report["status"] = "ATTEMPTED" if report["requests"] else "VERIFIED_IMPORT" if manual else "CHATGPT_HANDOFF_REQUIRED"
        checkpoint(destination / "web_supplement_report.json", report)
        if on_checkpoint:
            on_checkpoint(out)
        if progress:
            progress(f"Research extras: {symbol} web/plugin supplement saved; {len(verified)} verified")
    checkpoint(destination / "web_supplement_report.json", report)
    return out, report
