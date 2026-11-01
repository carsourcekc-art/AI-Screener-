"""Bounded rolling public news: issuer pages + wires, original dates, durable ledger.

A checked feed is only an observed window, never proof of exhaustive news coverage.
No summarizer, scraping browser, ticker-to-domain guess, or Google decoder is used.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import tempfile
from threading import RLock
import time
from urllib.parse import urljoin, urlparse, urlunparse
from xml.etree import ElementTree

import requests

from screener.news_history import calendar_age, history_start, publication_date, publication_value

from .news_sources import (FeedResult, PUBLIC_FEEDS, MAX_FEED_BYTES, _public_url,
                           direct_issuer_title, parse_feed, publication_time)


def canonical_url(url):
    """Conservative dedup: drop fragments and common campaign parameters only."""
    from urllib.parse import parse_qsl, urlencode
    p = urlparse(str(url))
    query = urlencode([(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                       if not k.lower().startswith('utm_') and k.lower() not in {'fbclid', 'gclid'}])
    return urlunparse((p.scheme.lower(), p.netloc.lower(), p.path.rstrip('/') or '/', '', query, ''))


def _text(value):
    return re.sub(r'\s+', ' ', unescape(str(value or ''))).strip()


def _same_title(a, b):
    norm = lambda value: re.sub(r'[^a-z0-9]', '', _text(value).lower())
    aa, bb = norm(a), norm(b)
    return bool(aa and bb and (aa == bb or (len(aa) >= 25 and bb.startswith(aa))))


def _merge_api_receipts(*collections):
    """Union cache and durable receipts, keeping duplicate records from one response."""
    output, seen = [], set()
    for collection in collections:
        for row in collection if isinstance(collection, list) else ():
            identity = row.get('receipt_id') if isinstance(row, dict) else None
            identity = str(identity) if identity else json.dumps(row, sort_keys=True, ensure_ascii=False)
            if identity not in seen:
                output.append(row); seen.add(identity)
    return output


class ArticleHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}; self.canonical = ''; self.jsonld = []
        self.title = ''; self.h1 = ''; self.links = []
        self._script = None; self._script_text = []
        self._in_title = False; self._in_h1 = False; self._anchor = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'meta':
            key = attrs.get('property') or attrs.get('name') or attrs.get('itemprop')
            if key:
                self.meta.setdefault(key.lower(), attrs.get('content', ''))
        elif tag == 'link' and 'canonical' in attrs.get('rel', '').lower():
            self.canonical = attrs.get('href', '')
        elif tag == 'script' and attrs.get('type', '').lower() == 'application/ld+json':
            self._script = True; self._script_text = []
        elif tag == 'title': self._in_title = True
        elif tag == 'h1': self._in_h1 = True
        elif tag == 'a': self._anchor = [attrs.get('href', ''), '']
        elif tag == 'link' and 'alternate' in attrs.get('rel', '').lower() and attrs.get('type', '') in {'application/rss+xml', 'application/atom+xml'}:
            self.links.append((attrs.get('href', ''), 'RSS feed'))

    def handle_data(self, data):
        if self._script: self._script_text.append(data)
        if self._in_title: self.title += data
        if self._in_h1: self.h1 += data
        if self._anchor is not None: self._anchor[1] += data

    def handle_endtag(self, tag):
        if tag == 'script' and self._script:
            try: self.jsonld.append(json.loads(''.join(self._script_text)))
            except (ValueError, TypeError): pass
            self._script = None
        elif tag == 'title': self._in_title = False
        elif tag == 'h1': self._in_h1 = False
        elif tag == 'a' and self._anchor is not None:
            self.links.append(tuple(self._anchor)); self._anchor = None


def _article_nodes(value):
    if isinstance(value, list):
        for child in value: yield from _article_nodes(child)
    elif isinstance(value, dict):
        types = value.get('@type', [])
        if isinstance(types, str): types = [types]
        if any(str(kind).lower() in {'article', 'newsarticle', 'reportagenewsarticle', 'blogposting', 'pressrelease'} for kind in types):
            yield value
        # Inspect graph containers only; a related-story date is not page metadata.
        if '@graph' in value: yield from _article_nodes(value['@graph'])


def verify_article(payload, actual_url, symbol, company_name, *, issuer_host=None):
    """Return a story only with a page-bound original publication timestamp."""
    page = ArticleHTML(); page.feed(payload.decode('utf-8', errors='replace'))
    page_url = canonical_url(actual_url)
    declared = canonical_url(urljoin(actual_url, page.canonical)) if page.canonical else page_url
    if declared != page_url:
        return None, 'canonical identity mismatch'
    title = _text(page.h1 or page.meta.get('og:title') or page.title)
    issuer_match = issuer_host and urlparse(actual_url).hostname == issuer_host
    if not title or not (issuer_match or direct_issuer_title(title, symbol, company_name)):
        return None, 'company identity not verified'
    nodes = [node for blob in page.jsonld for node in _article_nodes(blob)]
    times = []
    for node in nodes:
        urls = [node.get('url'), node.get('@id'), node.get('mainEntityOfPage')]
        candidates = []
        for value in urls:
            if isinstance(value, dict): value = value.get('@id') or value.get('url')
            if isinstance(value, str) and value:
                # Some publishers emit their own host/path without a scheme.
                # Treat only this exact fetched host as absolute, not arbitrary
                # relative strings or related-story domains.
                actual = urlparse(actual_url)
                if value.startswith(actual.netloc + '/'):
                    value = actual.scheme + '://' + value
                candidates.append(canonical_url(urljoin(actual_url, value)))
        heading = node.get('headline') or node.get('name')
        if candidates:
            identity = page_url in candidates and (not heading or _same_title(title, heading))
        else:
            identity = len(nodes) == 1 and bool(heading) and _same_title(title, heading)
        stamp = publication_value(node.get('datePublished')) if identity else None
        if stamp: times.append(stamp)
    # Original dates in page metadata are allowed only when the page identity above
    # is verified. dateModified, updated, copyright/year and relative dates are not.
    meta_date = publication_value(page.meta.get('article:published_time') or page.meta.get('datepublished'))
    if meta_date: times.append(meta_date)
    if not times: return None, 'original publication time unavailable'
    if len(set(times)) != 1: return None, 'conflicting original publication times'
    return {'content': {'title': title, 'canonicalUrl': {'url': page_url},
                        'pubDate': times[0].isoformat()},
            'publication_verified': True,
            'publication_precision': 'timestamp' if isinstance(times[0], datetime) else 'date'}, ''


@dataclass(frozen=True)
class RollingFeedResult(FeedResult):
    status: str = 'not_checked'
    pending: int = 0
    checked_at: str = ''
    coverage_scope: str = 'observed_sources_only'


class _Stopped(RuntimeError): pass


class RollingNewsSources:
    """A stage-shared bounded getter, durable observed stories, and issuer registry.

    ``getter`` must impose a hard wall-clock timeout (the production runner injects
    its bounded client). Local requests timeouts alone are not a hard stage wall.
    Global and per-issuer limits produce explicit partial/not_checked results.
    Cached stories never skip fresh source checks. Returned stories cover observed
    New York calendar ages0–28 in one scan. Files are atomic and writer-locked.
    """
    def __init__(self, *, cache_dir, cutoff, getter=None, request_budget=250,
                 deadline=180, timeout=8, feeds=PUBLIC_FEEDS, issuer_request_limit=10,
                 discovery=None):
        if isinstance(cutoff, str): cutoff = publication_time(cutoff)
        if not isinstance(cutoff, datetime) or cutoff.tzinfo is None:
            raise ValueError('cutoff must be timezone aware')
        self.cutoff = cutoff.astimezone(timezone.utc)
        self.start = history_start(self.cutoff).astimezone(timezone.utc)
        self.getter = getter or requests.get; self.timeout = timeout
        self.feeds = tuple(feeds); self.remaining = max(0, int(request_budget))
        self.discovery = discovery
        self.deadline = time.monotonic() + max(0, float(deadline))
        self.issuer_request_limit = max(1, int(issuer_request_limit))
        self.path = Path(cache_dir) / 'rolling_news_v1.json'
        durable = os.environ.get('SCREENER_NEWS_LEDGER_PATH')
        self.durable_path = Path(durable) if durable else None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock(); self._loaded = False; self._shared = []
        self._shared_successes = []; self._shared_failures = []; self._shared_pending = 0
        self._results = {}; self._verified = {}
        self.state = self._read()

    def _read(self):
        seed = {'version': 2, 'stories': {}, 'endpoints': {}, 'observed': {}, 'api_records': []}
        if self.durable_path and self.durable_path != self.path and self.durable_path.exists():
            try:
                durable = json.loads(self.durable_path.read_text())
                if durable.get('version') in (1, 2):
                    for key in ('stories', 'endpoints', 'observed'):
                        if isinstance(durable.get(key), dict): seed[key].update(durable[key])
                    if isinstance(durable.get('api_records'), list):
                        seed['api_records'] = _merge_api_receipts(seed['api_records'], durable['api_records'])
            except (OSError, ValueError, AttributeError):
                pass
        try:
            data = json.loads(self.path.read_text())
            if data.get('version') in (1, 2) and isinstance(data.get('stories'), dict):
                data.setdefault('endpoints', {}); data.setdefault('observed', {})
                for key in ('stories', 'endpoints', 'observed'):
                    seed[key].update(data[key])
                if isinstance(data.get('api_records'), list):
                    seed['api_records'] = _merge_api_receipts(seed['api_records'], data['api_records'])
                seed['version'] = 2
                return seed
        except (OSError, ValueError, AttributeError): pass
        return seed

    def _save(self):
        # Cross-process merge avoids losing a parallel stage's newly verified work.
        import fcntl
        with open(str(self.path) + '.lock', 'a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            previous = self._read()
            for key in ('stories', 'endpoints', 'observed'):
                previous[key].update(self.state[key])
            # Raw API receipts are append-only across rolling-cache windows; malformed,
            # undated and unmatched records remain available for audit/reprocessing.
            previous['api_records'] = _merge_api_receipts(previous.get('api_records', []),
                                                          self.state.get('api_records', []))
            previous['version'] = 2
            self.state = previous
            # Retain35 calendar days (28day output plus a catchup margin).
            oldest = self.cutoff.astimezone(history_start(self.cutoff).tzinfo).date() - timedelta(days=35)
            self.state['stories'] = {key: row for key, row in self.state['stories'].items()
                if (publication_date(row.get('content', {}).get('pubDate')) or datetime.min.date()) >= oldest}
            self.state['observed'] = {key: row for key, row in self.state['observed'].items()
                if (publication_date(row.get('content', {}).get('pubDate')) or datetime.min.date()) >= oldest}
            fd, temp = tempfile.mkstemp(dir=self.path.parent, prefix='.news-', suffix='.json')
            try:
                with os.fdopen(fd, 'w') as file:
                    json.dump(self.state, file, ensure_ascii=False, sort_keys=True); file.flush(); os.fsync(file.fileno())
                os.replace(temp, self.path)
                if self.durable_path and self.durable_path != self.path:
                    self.durable_path.parent.mkdir(parents=True, exist_ok=True)
                    durable_fd, durable_temp = tempfile.mkstemp(dir=self.durable_path.parent, prefix='.news-')
                    try:
                        with os.fdopen(durable_fd, 'w') as stream:
                            json.dump(self.state, stream, ensure_ascii=False, sort_keys=True)
                            stream.flush(); os.fsync(stream.fileno())
                        os.replace(durable_temp, self.durable_path)
                    finally:
                        if os.path.exists(durable_temp): os.unlink(durable_temp)
            finally:
                if os.path.exists(temp): os.unlink(temp)
            fcntl.flock(lock, fcntl.LOCK_UN)

    def _get(self, url):
        if self.remaining <= 0 or time.monotonic() >= self.deadline:
            raise _Stopped('stage request budget or deadline reached')
        if not _public_url(url): raise ValueError('Not a public URL')
        self.remaining -= 1
        timeout = min(self.timeout, max(.1, self.deadline - time.monotonic()))
        response = self.getter(url, timeout=timeout, headers={'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/132.0.0.0 Safari/537.36', 'Accept': 'text/html,application/xhtml+xml'})
        response.raise_for_status()
        if not _public_url(response.url): raise ValueError('Invalid redirected URL')
        if len(response.content) > MAX_FEED_BYTES: raise ValueError('Oversized response')
        return response.content, response.url

    def _load_shared(self):
        if self._loaded: return
        self._loaded = True
        # Use broad keyless feeds before spending a provider's limited credits.
        for index, (name, url) in enumerate(self.feeds):
            try:
                payload, actual = self._get(url)
                entries = parse_feed(payload, actual)
                self._shared_successes.append(name)
                for row in entries:
                    self.state['observed'][canonical_url(row['content']['canonicalUrl']['url'])] = row
                self._save()
            except _Stopped:
                self._shared_pending += len(self.feeds) - index; break
            except (requests.RequestException, ValueError, ElementTree.ParseError):
                self._shared_failures.append(name)
        if self.discovery is not None:
            discovered = self.discovery()
            self._shared_successes.extend(discovered.get('successes', []))
            self._shared_failures.extend(discovered.get('failures', []))
            self._shared_pending += discovered.get('pending', 0)
            self.state['api_records'] = _merge_api_receipts(self.state.get('api_records', []),
                                                            discovered.get('api_records', []))
            for row in discovered.get('items', []):
                link = row.get('content', {}).get('canonicalUrl', {}).get('url')
                if _public_url(link):
                    self.state['observed'][canonical_url(link)] = row
            self._save()
        self._shared = list(self.state['observed'].values())

    def _issuer_candidates(self, website, limit):
        """Return observed links and refreshed endpoints, with explicit omissions."""
        pages = list(dict.fromkeys(self.state['endpoints'].get(website, []) + [website]))
        candidates = []; endpoints = []; failures = []; successes = []; visited = set(); used = 0
        while pages and used < limit:
            url = pages.pop(0)
            if canonical_url(url) in visited: continue
            visited.add(canonical_url(url)); used += 1
            try:
                payload, actual = self._get(url)
                try:
                    entries = parse_feed(payload, actual)
                    candidates.extend((row['content']['canonicalUrl']['url'], None) for row in entries)
                    endpoints.append(actual); successes.append('Issuer feed'); continue
                except (ValueError, ElementTree.ParseError): pass
                page = ArticleHTML(); page.feed(payload.decode('utf-8', errors='replace'))
                successes.append('Issuer page'); endpoints.append(actual)
                for href, title in page.links:
                    link = urljoin(actual, href)
                    if not _public_url(link) or canonical_url(link) in visited: continue
                    # Only follow explicit issuer/IR links, never invented domains.
                    host = urlparse(link).hostname or ''
                    label = (href + ' ' + title).lower()
                    if re.search(r'press-releases?/(?:detail|news-details|\d)|news-releases?/[^/?#]+|news-details/|/release/|/releases/[^/?#]+', href, re.I):
                        candidates.append((link, host if host == urlparse(actual).hostname else None))
                    elif re.search(r'\brss\b|\batom\b|investor|press releases|news releases|newsroom|press-room|/news/?$', label):
                        pages.append(link)
                # Candidate links may be a generic /news/title rather than IR-specific.
                for href, title in page.links:
                    link = urljoin(actual, href)
                    if _public_url(link) and urlparse(link).hostname == urlparse(actual).hostname and re.search(r'/(?:news|press-releases|press-release)/[^/?#]+', href, re.I):
                        if len(_text(title)) >= 15: candidates.append((link, urlparse(actual).hostname))
                if len(candidates) >= 20: break
            except _Stopped:
                pages.insert(0, url); break
            except (requests.RequestException, ValueError): failures.append('Issuer page/feed')
        self.state['endpoints'][website] = list(dict.fromkeys(endpoints))[:8]
        self._save()
        unique = list(dict.fromkeys(candidates))
        return unique, successes, failures, len(pages)

    def add_candidates(self, items, symbol, company_name, *, api_records=None):
        """Add search candidates without treating snippets/dates as verification."""
        with self._lock:
            known = {row['content']['canonicalUrl']['url'] for row in self._shared}
            for row in items:
                url = row.get('content', {}).get('canonicalUrl', {}).get('url')
                if _public_url(url):
                    # items_for builds final API stories from observed, not _shared.
                    # Keep the accepted fallback in both views and the rolling cache.
                    saved = self.state['observed'].get(canonical_url(url))
                    if (saved and saved.get('provenance') == 'api_supplied_publisher_not_checked'
                            and row.get('provenance') == 'search_candidate_publisher_required'):
                        continue  # An undated repeat must not erase dated API evidence.
                    self.state['observed'][canonical_url(url)] = row
                    if url not in known:
                        self._shared.insert(0, row)
                        known.add(url)
                    provider = row.get('discovery_provider')
                    if provider:
                        self._shared_successes.append(str(provider) + ' bounded search')
            self.state['api_records'] = _merge_api_receipts(
                self.state.get('api_records', []), api_records)
            self._save()
            for key in list(self._results):
                if key[:2] == (str(symbol), str(company_name)):
                    del self._results[key]

    def items_for(self, symbol, company_name, website_url=''):
        key = (str(symbol), str(company_name), str(website_url))
        with self._lock:
            if key in self._results: return self._results[key]
            self._load_shared()
            successes = list(self._shared_successes); failures = list(self._shared_failures)
            pending = self._shared_pending
            stage_stopped = self.remaining <= 0 or time.monotonic() >= self.deadline
            candidates = [(row['content']['canonicalUrl']['url'], None) for row in self._shared
                if (direct_issuer_title(row['content']['title'], symbol, company_name) or
                    (row.get('provenance') == 'api_supplied_publisher_not_checked' and
                     str(symbol) in row.get('symbols', [])))]
            if _public_url(website_url):
                rows, ok, bad, missing = self._issuer_candidates(str(website_url), min(4, self.issuer_request_limit))
                candidates.extend(rows); successes.extend(ok); failures.extend(bad); pending += missing
            elif website_url: failures.append('Invalid issuer website')
            candidates = list(dict.fromkeys(candidates))
            checked = 0
            for index, (url, issuer_host) in enumerate(candidates):
                candidate_row = next((row for row in self._shared
                    if row.get('content', {}).get('canonicalUrl', {}).get('url') == url), None)
                if candidate_row and candidate_row.get('provenance') == 'api_supplied_publisher_not_checked':
                    # Provider supplied date/title/source association is accepted as-is.
                    # Publisher page retrieval would falsely relabel API evidence.
                    continue
                if checked >= self.issuer_request_limit:
                    pending += len(candidates) - index; break
                doc_key = canonical_url(url)
                cached = self.state['stories'].get(doc_key)
                if cached and cached.get('publication_verified'):
                    # A cached article can be reused, while source discovery still runs.
                    continue
                checked += 1
                try:
                    verification_key = (doc_key, str(symbol), str(company_name), issuer_host)
                    if verification_key in self._verified: story, reason = self._verified[verification_key]
                    else:
                        payload, actual = self._get(url)
                        story, reason = verify_article(payload, actual, symbol, company_name, issuer_host=issuer_host)
                        self._verified[verification_key] = (story, reason)
                    if story:
                        age = calendar_age(story['content']['pubDate'], self.cutoff)
                        if age is None: failures.append('Future article excluded'); continue
                        if age > 28: continue
                        story['first_observed'] = datetime.now(timezone.utc).isoformat()
                        # This is current-run enrichment. A later first_observed cannot
                        # be silently inserted into an earlier frozen snapshot.
                        story['symbols'] = [str(symbol)]; story['source_scope'] = 'observed public sources'
                        self.state['stories'][canonical_url(story['content']['canonicalUrl']['url'])] = story
                        successes.append('Verified original article'); self._save()
                    else: failures.append('Article verification: ' + reason)
                except _Stopped:
                    pending += len(candidates) - index; break
                except (requests.RequestException, ValueError): failures.append('Article retrieval')
            if stage_stopped and pending == 0:
                pending = 1  # No complete no-news claim for a skipped issuer.
            stories = []
            for row in self.state['stories'].values():
                age = calendar_age(row.get('content', {}).get('pubDate'), self.cutoff)
                if age is not None and age <= 28 and row.get('publication_verified') and (
                    str(symbol) in row.get('symbols', []) or direct_issuer_title(row['content']['title'], symbol, company_name)):
                    stories.append(row)
            for row in self.state['observed'].values():
                if row.get('provenance') == 'api_supplied_publisher_not_checked':
                    content = row.get('content', {})
                    age = calendar_age(content.get('pubDate'), self.cutoff)
                    associated = str(symbol) in row.get('symbols', [])
                    title_match = direct_issuer_title(content.get('title'), symbol, company_name)
                    if age is not None and age <= 28 and (associated or title_match):
                        stories.append(row)
            stories.sort(key=lambda row: (row['content']['pubDate'], row['content']['canonicalUrl']['url']), reverse=True)
            status = 'partial' if pending or (failures and successes) else ('error' if failures else ('checked' if successes else 'not_checked'))
            if status == 'checked' and not stories: status = 'no_match'
            result = RollingFeedResult(tuple(stories), tuple(dict.fromkeys(successes)),
                tuple(dict.fromkeys(failures)), status, pending, datetime.now(timezone.utc).isoformat())
            self._results[key] = result
            return result


