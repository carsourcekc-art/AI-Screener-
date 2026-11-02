"""One bounded broad-news intake per run; no models or per-field research.

General-news endpoints and current public feeds are sampled, never exhaustive.
Source dates and summaries are evidence supplied by the source, not publisher
verification or Gemini digests. The ticker bucket definitions remain separate.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
import re
from urllib.parse import urlparse

from .compact import atomic_json
from .news_history import (NEWS_BUCKETS, NEWS_TIMEZONE, cutoff_datetime,
                           publication_date, publication_eligible, publication_value)

PUBLIC_MARKET_FEEDS = (
    ("CNBC top news RSS", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("Yahoo Finance top stories RSS", "https://finance.yahoo.com/news/rssindex"),
)
MAX_SOURCE_ITEMS = 200
MAX_SAVED_ITEMS = 5000
# Broad feeds can contain lifestyle stories. Select financial or market relevant
# events using the supplied title, without adding an inferred market impact.
MATERIAL_EVENT = re.compile(
    r"\b(market|stocks?|shares?|econom(?:y|ic)|fed|federal reserve|central bank|inflation|"
    r"cpi|pce|payrolls?|employment|jobs|interest|rates?|treasur(?:y|ies)|bonds?|tariffs?|"
    r"trade|sanctions?|war|gdp|recession|oil|gold|dollar|currency|crypto|bitcoin|"
    r"earnings|revenue|profits?|loss(?:es)?|sales|guidance|forecasts?|merger|acquisition|"
    r"buyout|takeover|deal|partnership|orders?|contracts?|product|launch|recall|"
    r"layoffs?|bankrupt(?:cy|cies)|dividends?|buybacks?|financing|funding|ipo|"
    r"lawsuits?|antitrust|regulator|sector|industry|semiconductors?|banks?|banking|"
    r"energy|utilities|healthcare|biotech|retailers?|automakers?|software|housing|"
    r"real estate)\b", re.I)


def _text(value):
    return value.strip() if isinstance(value, str) and value.strip().lower() not in {"nan", "none", "<na>"} else ""


def report_window(period, session, cutoff):
    """Inclusive NY calendar windows: session day, trailing 7 and trailing 28."""
    end = cutoff_datetime(cutoff)
    local_day = end.astimezone(NEWS_TIMEZONE).date()
    if period == "daily":
        start_day = datetime.fromisoformat(str(session)[:10]).date()
        last = datetime.combine(start_day + timedelta(days=1), time.min, NEWS_TIMEZONE)
        end = min(end, last - timedelta(microseconds=1))
    elif period in {"weekly", "monthly"}:
        start_day = local_day - timedelta(days=(6 if period == "weekly" else 27))
    else:
        raise ValueError("unknown market report period")
    return datetime.combine(start_day, time.min, NEWS_TIMEZONE), end


def normalize_story(item, cutoff):
    """Keep original publication precision and require a real public article URL."""
    from collectors.news_provider_discovery import _safe_url, _is_generic_instrument_page_title
    content = item.get("content") or item
    title = _text(content.get("title") or content.get("headline"))
    raw = content.get("pubDate") or content.get("published_at")
    link = content.get("canonicalUrl") or content.get("url") or ""
    url = _safe_url(link.get("url", "") if isinstance(link, dict) else link)
    published = publication_value(raw)
    if not title or len(title.split()) < 3 or not MATERIAL_EVENT.search(title) or not url or not publication_eligible(raw, cutoff):
        return None
    if urlparse(url).hostname in {"news.google.com", "www.bing.com", "bing.com"} or _is_generic_instrument_page_title(title):
        return None
    summary = _text(content.get("summary") or content.get("description"))
    symbols = item.get("symbols", [])
    if isinstance(symbols, str):
        symbols = re.split(r"[,; ]+", symbols)
    return {"title": title, "url": url, "published_at": str(raw),
            "publication_precision": "timestamp" if isinstance(published, datetime) else "date",
            "source": _text(item.get("source") or item.get("discovery_provider")) or "saved source",
            "provenance": _text(item.get("provenance")) or "source_supplied_not_publisher_checked",
            "summary": re.sub(r"<[^>]*>", " ", summary)[:600],
            "symbols": sorted(set(str(value).upper() for value in symbols if _text(value)))[:30],
            "sector": _text(item.get("sector")), "industry": _text(item.get("industry"))}


def window_stories(stories, period, session, cutoff):
    low, high = report_window(period, session, cutoff)
    accepted, seen_urls, seen_titles = [], set(), set()
    for item in stories:
        story = normalize_story(item, cutoff)
        if story is None:
            continue
        published = publication_value(story["published_at"])
        # Publications with date precision are usable only after their full source day ends.
        when = published if isinstance(published, datetime) else datetime.combine(published, time.max, NEWS_TIMEZONE)
        if not low <= when <= high:
            continue
        key = re.sub(r"[^a-z0-9]", "", story["title"].lower())
        if story["url"] in seen_urls or key in seen_titles:
            continue
        seen_urls.add(story["url"]); seen_titles.add(key)
        accepted.append(story)
    def ordering(row):
        value = publication_value(row["published_at"])
        value = value if isinstance(value, datetime) else datetime.combine(value, time.max, NEWS_TIMEZONE)
        return value.astimezone(timezone.utc), row["url"]
    return sorted(accepted, key=ordering, reverse=True)


def saved_ticker_stories(frame):
    slots = [(bucket["title"], bucket["url"], bucket["published"], bucket["summary"], bucket["source"], bucket["provenance"]) for bucket in NEWS_BUCKETS]
    slots += [("News Title" + suffix, "News URL" + suffix, "News Published At" + suffix,
               "News Summary" + suffix, "News Source" + suffix, "News Provenance" + suffix) for suffix in (" 2", " 3")]
    stories = []
    for _, row in frame.iterrows():
        for title, url, stamp, summary, source, provenance in slots:
            if _text(row.get(title)):
                stories.append({"title": row.get(title), "url": row.get(url), "published_at": row.get(stamp),
                                "summary": row.get(summary), "source": row.get(source), "provenance": row.get(provenance),
                                "symbols": [_text(row.get("Ticker") or row.get("Yahoo Ticker"))],
                                "sector": row.get("Sector"), "industry": row.get("Industry")})
    return stories


def _saved_sources(cache_dir, env):
    paths = [Path(cache_dir) / "rolling_news_v1.json", Path(cache_dir) / "market_news_cache.json"]
    if env.get("SCREENER_NEWS_LEDGER_PATH"):
        paths.append(Path(env["SCREENER_NEWS_LEDGER_PATH"]))
    stories, receipts = [], []
    for path in dict.fromkeys(paths):
        try:
            if path.stat().st_size > 20_000_000:
                receipts.append({"file": path.name, "status": "SIZE_LIMIT"}); continue
            payload = json.loads(path.read_text())
            values = payload.get("stories", [])
            values = list(values.values()) if isinstance(values, dict) else values
            stories.extend(values[:MAX_SAVED_ITEMS])
            receipts.append({"file": path.name, "status": "REUSED", "records": min(len(values), MAX_SAVED_ITEMS)})
        except FileNotFoundError:
            continue
        except (ValueError, TypeError, OSError, AttributeError):
            receipts.append({"file": path.name, "status": "UNREADABLE"})
    return stories, receipts


def collect_market_news(frame, *, session, cutoff, destination, cache_dir, client=None, env=None):
    """Reuse saved news and attempt <=1 protected API + <=2 public feed reads.

    Same-run receipts are replayed without new requests. Provider quotas and
    cooldowns are the existing shared persistent ledger, never a fresh test file.
    A protected API failure falls back to public feeds, not another keyed API.
    """
    from .source_runtime import BoundedHttpClient
    from collectors.news_provider_discovery import KeyedNewsDiscovery
    from collectors.news_sources import parse_feed
    cutoff = cutoff_datetime(cutoff)
    env = os.environ if env is None else env
    destination, cache_dir = Path(destination), Path(cache_dir)
    destination.mkdir(parents=True, exist_ok=True)
    receipt_path = destination / "market_news.json"
    try:
        saved = json.loads(receipt_path.read_text())
        if saved.get("session") == str(session) and saved.get("cutoff") == cutoff.isoformat():
            stories = saved_ticker_stories(frame) + saved.get("stories", [])
            retained = window_stories(stories, "monthly", session, cutoff)
            return retained, dict(saved, stories=retained, usable_stories=len(retained), replayed=True)
    except (OSError, ValueError, AttributeError):
        pass
    saved, receipts = _saved_sources(cache_dir, env)
    stories = saved_ticker_stories(frame) + saved
    report = {"session": str(session), "cutoff": cutoff.isoformat(), "status": "PARTIAL",
              "coverage": "Bounded sampled news; current endpoints/feeds do not guarantee full 7 and 28 calendar day history, all sectors, industries or major events.",
              "method": "deterministic source headline/summary selection; no model digest",
              "requests_limit": 3, "max_records_per_source": MAX_SOURCE_ITEMS, "provider_requests": 0, "public_feed_requests": 0,
              "sources": receipts, "collected_utc": datetime.now(timezone.utc).isoformat()}
    http = client or BoundedHttpClient(request_limit=3, deadline_seconds=45,
                                      min_interval_seconds=.5, max_body_bytes=2_000_000)
    discovery = KeyedNewsDiscovery([], cutoff, http, env=env, request_caps={"finnhub": 1},
                  budget_path=env.get("SCREENER_PROVIDER_USAGE_PATH", "state/news_api_usage.json"))
    broad = []
    keyed_enabled = str(env.get("SCREENER_KEYED_NEWS", "1")).strip().lower() not in {"0", "false", "no", "off"}
    if keyed_enabled and discovery._key("finnhub"):
        payload = discovery._request("finnhub", "https://finnhub.io/api/v1/news",
                                     params={"category": "general", "token": discovery._key("finnhub")})
        report["provider_requests"] = discovery._record("finnhub")["requests"]
        report["provider_receipt"] = discovery.report["providers"]
        rows = (payload or {}).get("news", [])
        for row in rows[:MAX_SOURCE_ITEMS] if isinstance(rows, list) else []:
            if not isinstance(row, dict):
                continue
            raw = row.get("datetime")
            try:
                stamp = datetime.fromtimestamp(raw, timezone.utc).isoformat() if isinstance(raw, (int, float)) and raw > 0 else None
            except (ValueError, OverflowError, OSError):
                stamp = None
            broad.append({"title": row.get("headline"), "url": row.get("url"), "published_at": stamp,
                          "summary": row.get("summary"), "source": row.get("source") or "Finnhub general news",
                          "provenance": "api_supplied_publisher_not_checked", "symbols": row.get("related") or []})
    else:
        report["sources"].append({"source": "Finnhub general news", "status": "CREDENTIALS_MISSING" if keyed_enabled else "DISABLED_BY_REQUEST"})
    if not window_stories(broad, "monthly", session, cutoff):
        for name, url in PUBLIC_MARKET_FEEDS:
            try:
                report["public_feed_requests"] += 1
                response = http.get(url, timeout=8, allow_redirects=False)
                response.raise_for_status()
                items = parse_feed(response.content, url)
                broad.extend(dict(item, source=name, provenance="public_feed_supplied_publisher_not_checked") for item in items[:MAX_SOURCE_ITEMS])
                report["sources"].append({"source": name, "url": url, "status": "OBSERVED", "records": len(items)})
            except Exception as exc:
                report["sources"].append({"source": name, "url": url, "status": type(exc).__name__})
    stories = window_stories(stories + broad, "monthly", session, cutoff)
    report["stories"] = stories[:MAX_SAVED_ITEMS]
    report["usable_stories"] = len(report["stories"])
    report["broad_stories"] = len(window_stories(broad, "monthly", session, cutoff))
    if not stories:
        report["status"] = "UNAVAILABLE"
    atomic_json(receipt_path, report)
    cache_dir.mkdir(parents=True, exist_ok=True)
    atomic_json(cache_dir / "market_news_cache.json", {"stories": report["stories"], "cutoff": cutoff.isoformat()})
    return report["stories"], report
