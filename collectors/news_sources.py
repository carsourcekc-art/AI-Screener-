"""Bounded, deterministic public news feeds; never call an AI or guess a ticker domain.

Shared feeds are a small observed window, not exhaustive market coverage. Construct
one SharedNewsFeeds per collection stage (all ticker workers share it). Optional
issuer discovery starts from a caller-supplied, verified company/IR website.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
import ipaddress
import re
from threading import Lock
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree

import requests

PUBLIC_FEEDS = (
    ("PRNewswire public RSS", "https://www.prnewswire.com/rss/news-releases-list.rss"),
    ("GlobeNewswire public RSS", "https://www.globenewswire.com/RssFeed/orgclass/1/feedTitle/GlobeNewswire%20-%20News%20Releases"),
)
MAX_FEED_BYTES = 2_000_000
MAX_FEED_ITEMS = 200


@dataclass(frozen=True)
class FeedResult:
    items: tuple[dict, ...] = ()
    successes: tuple[str, ...] = ()
    failures: tuple[str, ...] = ()


def _public_url(value):
    try:
        p = urlparse(str(value or ""))
        if p.scheme not in {"http", "https"} or not p.hostname or p.username or p.password:
            return False
        host = p.hostname.lower()
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")) or "." not in host:
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return True
    except ValueError:
        return False


def _alias(company_name):
    name = str(company_name or "").strip()
    name = re.sub(r"\s*\(the\)\s*$", "", name, flags=re.I)
    name = re.sub(r"^the\s+", "", name, flags=re.I)
    name = re.sub(r",\s*(?:i|in|inc|incorporated|corporation|corp|limited|ltd|plc)\.?\s*$", "", name, flags=re.I)
    name = re.sub(r"\b(?:incorporated|inc|corporation|corp|limited|ltd|plc)\.?\b", "", name, flags=re.I)
    name = re.sub(r",?\s+(?:company|co)\.?\s*$", "", name, flags=re.I)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", name.lower())).strip()


def direct_issuer_title(title, symbol, company_name):
    """Do not trust provider related-ticker tags or naked ticker words."""
    alias = _alias(company_name)
    normalized = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", str(title).lower())).strip()
    # Common single-word names need an explicit ticker, not a keyword hit.
    ambiguous = {"allot", "banner", "connect", "gap", "open", "global", "target",
                 "digital", "united", "capital", "national", "general", "first"}
    name_match = alias not in ambiguous and len(alias) >= 5 and re.search(r"\b" + re.escape(alias) + r"\b", normalized)
    ticker_match = bool(symbol) and re.search(
        r"(?:\(|\b(?:NASDAQ|NYSE|NYSEAMERICAN)\s*:\s*)" + re.escape(str(symbol)) + r"(?:\)|\b)",
        str(title), re.I,
    )
    return bool(name_match or ticker_match)


def publication_time(value):
    """Require an explicit timezone; do not infer dates from URL or machine time."""
    value = str(value or "").strip()
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            result = parsedate_to_datetime(value)
        except (ValueError, TypeError, OverflowError):
            return None
    if result.tzinfo is None or result.utcoffset() is None:
        return None
    return result.astimezone(timezone.utc)


def parse_feed(payload, feed_url):
    """Translate RSS/Atom into Yahoo-compatible records with publisher URLs."""
    if isinstance(payload, str):
        payload = payload.encode()
    if len(payload) > MAX_FEED_BYTES or b"<!DOCTYPE" in payload.upper() or b"<!ENTITY" in payload.upper():
        raise ValueError("Unsafe or oversized feed")
    root = ElementTree.fromstring(payload)
    local = lambda tag: tag.rsplit("}", 1)[-1]
    if local(root.tag) not in {"rss", "feed", "RDF"}:
        raise ValueError("Response is not RSS or Atom")
    entries = [node for node in root.iter() if local(node.tag) in {"item", "entry"}]
    output = []
    for entry in entries[:MAX_FEED_ITEMS]:
        fields = {}
        links = []
        for node in entry:
            tag = local(node.tag)
            text = "".join(node.itertext()).strip()
            fields.setdefault(tag, text)
            if tag == "link" and node.attrib.get("rel", "alternate") == "alternate":
                links.append(node.attrib.get("href") or text)
        title = unescape(fields.get("title", "")).strip()
        url = next((urljoin(feed_url, link) for link in links if _public_url(urljoin(feed_url, link))), "")
        # An Atom updated time can reflect an edit rather than original publication.
        timestamp = publication_time(fields.get("pubDate") or fields.get("published") or fields.get("date"))
        if not title or not url or timestamp is None:
            continue
        # Aggregator redirect URLs do not satisfy publisher provenance.
        host = urlparse(url).hostname.lower()
        if host in {"news.google.com", "www.bing.com", "bing.com"}:
            continue
        output.append({"content": {"title": title, "canonicalUrl": {"url": url}, "pubDate": timestamp.isoformat()}})
    return output


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.feeds = []
        self.investors = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        href = attrs.get("href", "")
        if not href:
            return
        if tag == "link" and "alternate" in attrs.get("rel", "").lower() and attrs.get("type", "").lower() in {"application/rss+xml", "application/atom+xml"}:
            self.feeds.append(href)
        elif tag == "a":
            if re.search(r"(?:rss|atom)(?:[/?._-]|$)", href, re.I):
                self.feeds.append(href)
            if re.search(r"(?:investor|investors|investor-relations|^https?://ir\.)", href, re.I):
                self.investors.append(href)


class SharedNewsFeeds:
    """One bounded load per stage, including failures; issuer budgets are global.

    Two shared requests by default. Optional discovery costs at most four calls
    per issuer (website, IR page, RSS) and at most issuer_request_budget calls for
    the entire stage. Empty URLs consume no requests. No retries are hidden here.
    """
    def __init__(self, *, getter=None, feeds=PUBLIC_FEEDS, timeout=8, issuer_request_budget=0):
        self.getter = getter or requests.get
        self.feeds = tuple(feeds)
        self.timeout = timeout
        self._lock = Lock()
        self._shared = None
        self._issuers = {}
        self._issuer_remaining = max(0, int(issuer_request_budget))

    def _get(self, url):
        if not _public_url(url):
            raise ValueError("Not a public URL")
        response = self.getter(url, timeout=self.timeout, headers={"User-Agent": "AI-Screener public-feed reader/1.0"})
        response.raise_for_status()
        if not _public_url(response.url):
            raise ValueError("Invalid redirected URL")
        payload = response.content
        if len(payload) > MAX_FEED_BYTES:
            raise ValueError("Oversized response")
        return payload, response.url

    def load(self):
        with self._lock:
            if self._shared is not None:
                return self._shared
            items, successes, failures = [], [], []
            for method, url in self.feeds:
                try:
                    payload, actual_url = self._get(url)
                    items.extend(parse_feed(payload, actual_url))
                    successes.append(method)
                except (requests.RequestException, ValueError, ElementTree.ParseError):
                    failures.append(method)
            self._shared = FeedResult(tuple(items), tuple(successes), tuple(failures))
            return self._shared

    def items_for(self, symbol, company_name):
        result = self.load()
        items = tuple(item for item in result.items if direct_issuer_title(item["content"]["title"], symbol, company_name))
        return FeedResult(items, result.successes, result.failures)

    def issuer_items_for(self, symbol, company_name, website_url):
        """Discover feeds from issuer pages, never construct ticker-specific URLs.

        Caller should use only verified issuer/IR websites. The same website is
        fetched once per stage; identity remains mandatory even for issuer feeds.
        Budget exhaustion is not reported as an attempted source failure.
        """
        if not _public_url(website_url):
            return FeedResult()
        with self._lock:
            key = str(website_url)
            if key not in self._issuers:
                self._issuers[key] = self._discover_issuer(key)
            result = self._issuers[key]
        items = tuple(item for item in result.items if direct_issuer_title(item["content"]["title"], symbol, company_name))
        return FeedResult(items, result.successes, result.failures)

    def _discover_issuer(self, website_url):
        method = "Issuer RSS discovery"
        if self._issuer_remaining <= 0:
            return FeedResult()
        pages = [website_url]
        visited = set()
        used = 0
        try:
            while pages and used < 4 and self._issuer_remaining > 0:
                url = pages.pop(0)
                self._issuer_remaining -= 1
                used += 1
                payload, actual_url = self._get(url)
                visited.update((url.rstrip("/"), actual_url.rstrip("/")))
                try:
                    items = parse_feed(payload, actual_url)
                    return FeedResult(tuple(items), (method,))
                except (ValueError, ElementTree.ParseError):
                    pass
                links = _Links()
                links.feed(payload.decode("utf-8", errors="replace"))
                # Prefer the investor site over a corporate blog feed; then RSS.
                host = urlparse(actual_url).hostname.lower()
                is_ir_host = host.split(".", 1)[0] in {"ir", "investor", "investors"}
                investor_links = [urljoin(actual_url, href) for href in links.investors
                                  if _public_url(urljoin(actual_url, href)) and urljoin(actual_url, href).rstrip("/") not in visited]
                investor_links.sort(key=lambda href: urlparse(href).hostname.lower().split(".", 1)[0] not in {"ir", "investor", "investors"})
                candidates = (investor_links[:1] if not is_ir_host else []) or links.feeds[:1]
                # Nasdaq-hosted issuer sites often omit RSS discovery links.
                # This platform endpoint is the same for every verified IR host;
                # it is not a ticker/domain mapping and still must return XML.
                if not candidates and is_ir_host and used < 4:
                    candidates = ["/rss/news-releases.xml"]
                pages = [urljoin(actual_url, href) for href in candidates if _public_url(urljoin(actual_url, href))]
            return FeedResult((), (), (method,))
        except (requests.RequestException, ValueError):
            return FeedResult((), (), (method,))
