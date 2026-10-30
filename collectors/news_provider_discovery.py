"""Free-tier discovery with durable request accounting; publisher checks are mandatory."""
from datetime import datetime, timezone
from pathlib import Path
import math
import os
import re
import time
from urllib.parse import urlparse

from screener.news_history import history_start, bucket_for_publication
from .news_api_budget import NewsApiBudget
from .news_sources import _alias, _public_url, direct_issuer_title, publication_time


# Local ceilings, not a claim about the account's remaining provider quota.
CAPS = {'finnhub': 500, 'alpaca': 180, 'marketaux': 100, 'gnews': 100, 'newsdata': 200,
        'parallel': 500, 'tavily': 100, 'linkup': 200}
MONTHLY = {'parallel': 5000, 'tavily': 1000, 'linkup': 4000}
DAILY = {'marketaux': 100, 'gnews': 100, 'newsdata': 200}
KEYS = {'alpaca': ('ALPACA_API_KEY',), 'newsdata': ('NEWSDATA_API_KEY', 'newsdataio'),
        'marketaux': ('MARKETAUX_API_TOKEN', 'marketauxcom'),
        'gnews': ('GNEWS_API_KEY', 'gnewsio'), 'parallel': ('PARALLEL_API_KEY',),
        'finnhub': ('FINNHUB_API_KEY','FINNHUB_API','FINNHUB'),
        'tavily': ('TAVILY_API_KEY','TAVILY_API'), 'linkup': ('LINKUP_API_KEY','LINK_UP_API_KEY')}


def company_query(rows):
    def name(row):
        return re.sub(r'\s+(?:inco|incorpor|corpora)$', '', _alias(row['Company']))
    return ' OR '.join('"' + name(row) + '"' for row in rows)


def company_groups(rows, limit=100):
    group = []
    for row in rows:
        proposed = group + [row]
        if group and (len(proposed) > 5 or len(company_query(proposed)) > limit):
            yield group
            group = []
        group.append(row)
    if group:
        yield group


class KeyedNewsDiscovery:
    def __init__(self, rows, cutoff, client, *, env=None, request_caps=None,
                 progress=None, checkpoint=None, newsdata_interval_seconds=30.1,
                 monotonic=None, sleep=None, budget_path=None):
        self.rows, self.cutoff, self.client = rows, cutoff, client
        self.env = os.environ if env is None else env
        self.caps = dict(CAPS, **(request_caps or {}))
        for name in self.caps:
            override = self.env.get('SCREENER_' + name.upper() + '_NEWS_CAP')
            if override is not None: self.caps[name] = max(0, int(override))
        interval = float(newsdata_interval_seconds)
        if isinstance(newsdata_interval_seconds, bool) or not math.isfinite(interval) or interval < 30.1:
            raise ValueError('NewsData spacing must be at least 30.1 seconds')
        self.newsdata_interval_seconds = interval
        self._monotonic = monotonic or time.monotonic
        self._sleep = sleep or time.sleep
        self._last = {}
        self.progress, self.checkpoint = progress, checkpoint
        # Tests without a durable path can inject their own environment/client.
        self.budget = NewsApiBudget(budget_path) if budget_path is not None else None
        self.report = {'scope': 'discovery only; publisher verification required', 'providers': {}}
        self.partial = {'items': [], 'successes': [], 'failures': [], 'pending': 0}
        self.low = history_start(cutoff)
        self.discovery_deadline = None
        if getattr(client, 'deadline', None) is not None:
            now = self._monotonic()
            self.discovery_deadline = now + max(0, client.deadline - now) * .45

    def _record(self, provider):
        return self.report['providers'].setdefault(provider, {
            'status': 'credentials_missing', 'requests': 0, 'raw_records': 0,
            'eligible_records': 0, 'http_statuses': [], 'rate_limit_wait_seconds': 0.0})

    def _key(self, provider):
        return next((str(self.env.get(k) or '').strip() for k in KEYS[provider]
                     if str(self.env.get(k) or '').strip()), '')

    def _request(self, provider, url, *, params=None, headers=None, body=None):
        record = self._record(provider)
        if record['requests'] >= self.caps[provider]:
            record['status'] = 'request_budget'
            return None
        if record['status'] in {'provider_stopped', 'quota_budget', 'time_budget'}:
            return None
        now = self._monotonic()
        interval = self.newsdata_interval_seconds if provider == 'newsdata' else (1.15 if provider == 'finnhub' else 1.05 if provider in DAILY else .35)
        wait = max(0, self._last.get(provider, now - interval) + interval - now)
        deadline = self.discovery_deadline if provider not in MONTHLY else getattr(self.client, 'deadline', None)
        if deadline is not None and now + wait + 8 >= deadline:
            record['status'] = 'time_budget'
            return None
        if self.budget:
            try:
                monthly = MONTHLY.get(provider)
                day = DAILY.get(provider)
                if monthly:
                    day = self.budget.allocation(provider, monthly)
                allowed = self.budget.reserve(provider, day_limit=day, month_limit=monthly)
            except (ValueError, OSError):
                # Fail closed for this API, preserving public feeds/cached news.
                allowed = False
            if not allowed:
                record['status'] = 'quota_budget'
                return None
        if wait:
            self._sleep(wait)
            record['rate_limit_wait_seconds'] += wait
        self._last[provider] = self._monotonic()
        record['requests'] += 1
        try:
            if body is None:
                response = self.client.get(url, params=params, headers=headers or {}, timeout=8, allow_redirects=False)
            else:
                response = self.client.post(url, json=body, headers=headers or {}, timeout=8, allow_redirects=False)
            record['http_statuses'].append(response.status_code)
            record['quota_headers'] = {k:v for k,v in response.headers.items() if any(x in k.lower() for x in ('ratelimit','rate-limit','retry-after'))} if hasattr(response, 'headers') else {}
            if response.status_code >= 400:
                message = str(getattr(response, 'text', ''))[:1000]
                for names in KEYS.values():
                    for name in names:
                        if self.env.get(name): message = message.replace(self.env[name], '[REDACTED]')
                record['error_message'] = message
            response.raise_for_status()
            payload = response.json()
            if provider == 'finnhub' and isinstance(payload, list):
                payload = {'news': payload}
            if not isinstance(payload, dict) or payload.get('status') == 'error' or payload.get('error') or payload.get('errors'):
                raise ValueError('invalid provider response')
            record['status'] = 'observed_pages_only'
            return payload
        except Exception:
            # Error strings/URLs can contain credentials. Only safe outcomes are saved.
            record['status'] = 'provider_stopped'
            return None

    def _items(self, provider, payload, key):
        record = self._record(provider)
        rows = payload.get(key, [])
        if not isinstance(rows, list):
            record['status'] = 'provider_stopped'
            return []
        output = []
        for item in rows:
            record['raw_records'] += 1
            if not isinstance(item, dict):
                continue
            title = item.get('title') or item.get('headline') or item.get('name')
            link = item.get('link') or item.get('url')
            stamp = item.get('pubDate') or item.get('created_at') or item.get('published_at') or item.get('publishedAt') or item.get('publish_date') or item.get('published_date') or (datetime.fromtimestamp(item['datetime'], timezone.utc).isoformat() if provider == 'finnhub' and isinstance(item.get('datetime'), (int,float)) and item['datetime'] > 0 else None)
            if provider == 'newsdata' and item.get('pubDateTZ') in ('UTC', 'Etc/UTC') and stamp and publication_time(stamp) is None:
                stamp = str(stamp) + '+00:00'
            date = publication_time(stamp)
            try:
                public_link = isinstance(link, str) and _public_url(link)
                host = urlparse(link).hostname if public_link else None
            except (TypeError, ValueError):
                continue
            if not title or not public_link or (date and not self.low <= date <= self.cutoff):
                continue
            if host in ('news.google.com', 'www.bing.com'):
                continue
            if not any(direct_issuer_title(title, r['Ticker'], r['Company']) for r in self.rows):
                continue
            # Missing search-result dates are allowed as candidates only: original
            # article metadata must establish the date before any CSV field is filled.
            output.append({'content': {'title': title, 'canonicalUrl': {'url': link},
                                       'pubDate': date.isoformat() if date else None},
                           'discovery_provider': provider})
            record['eligible_records'] += 1
        return output

    def _checkpoint(self, output):
        if self.checkpoint:
            self.checkpoint(self.report, output)
        if self.progress:
            # Machine-only heartbeat; no model invocation or user notification.
            count = sum(r['requests'] for r in self.report['providers'].values())
            self.progress(f'News: discovery checkpoint; {count} API requests; {len(output["items"])} candidate links')

    def load(self):
        output = self.partial
        symbols = [r['Ticker'] for r in self.rows if r.get('Ticker')]
        for provider in ('alpaca', 'finnhub', 'marketaux', 'gnews', 'newsdata'):
            record = self._record(provider)
            key = self._key(provider)
            secret = self.env.get('ALPACA_SECRET_KEY')
            if not key or (provider == 'alpaca' and not secret):
                output['pending'] += 1
                continue
            needed = []
            for row in self.rows:
                covered = {bucket_for_publication((item.get('content') or {}).get('pubDate'), self.cutoff) for item in output['items']
                           if direct_issuer_title((item.get('content') or {}).get('title'), row['Ticker'], row['Company'])}
                if ('News Title' not in covered if provider == 'newsdata' else len(covered - {None}) < 4): needed.append(row)
            symbols = [r['Ticker'] for r in needed]
            if not symbols:
                record['status'] = 'no_remaining_news_gaps'
                continue
            groups = ([symbols[i:i+50] for i in range(0, len(symbols), 50)] if provider == 'alpaca'
                      else [symbols[i:i+5] for i in range(0, len(symbols), 5)] if provider == 'marketaux'
                      else [[r] for r in needed] if provider in ('gnews','finnhub')
                      else list(company_groups([r for r in needed if r.get('Company')])))
            for index, group in enumerate(groups):
                page = None
                while True:
                    headers = {}
                    if provider == 'alpaca':
                        url, result_key = 'https://data.alpaca.markets/v1beta1/news', 'news'
                        params = {'symbols': ','.join(group), 'start': self.low.isoformat(), 'end': self.cutoff.isoformat(), 'limit': 50, 'include_content': 'false'}
                        if page: params['page_token'] = page
                        headers = {'APCA-API-KEY-ID': key, 'APCA-API-SECRET-KEY': secret}
                    elif provider == 'finnhub':
                        url, result_key = 'https://finnhub.io/api/v1/company-news', 'news'
                        headers = {'X-Finnhub-Token': key}
                        params = {'symbol': group[0]['Ticker'], 'from': self.low.date().isoformat(), 'to': self.cutoff.date().isoformat()}
                    elif provider == 'marketaux':
                        url, result_key = 'https://api.marketaux.com/v1/news/all', 'data'
                        params = {'api_token': key, 'symbols': ','.join(group), 'language': 'en', 'limit': 3,
                                  'published_after': self.low.strftime('%Y-%m-%dT%H:%M:%S'), 'published_before': self.cutoff.strftime('%Y-%m-%dT%H:%M:%S'), 'page': page or 1}
                    elif provider == 'gnews':
                        url, result_key = 'https://gnews.io/api/v4/search', 'articles'
                        params = {'apikey': key, 'q': company_query(group), 'lang': 'en', 'max': 10,
                                  'from': self.low.isoformat(), 'to': self.cutoff.isoformat(), 'sortby': 'publishedAt'}
                    else:
                        url, result_key = 'https://newsdata.io/api/1/market', 'results'
                        params = {'apikey': key, 'q': company_query(group), 'language': 'en', 'removeduplicate': 1}
                        if len(params['q']) > 100:
                            output['pending'] += 1
                            break
                        if page: params['page'] = page
                    payload = self._request(provider, url, params=params, headers=headers)
                    if payload is None:
                        output['pending'] += len(groups) - index
                        if record['status'] == 'provider_stopped': output['failures'].append(provider + ' discovery failed')
                        break
                    output['items'].extend(self._items(provider, payload, result_key))
                    output['successes'].append(provider + ' bounded discovery')
                    output['pending'] += 1  # Observed pages never prove exhaustive coverage.
                    self._checkpoint(output)
                    # Fair first pass across all symbols before paging prevents one
                    # active issuer consuming a whole day's credits. Alpaca batch
                    # pages are cheap and cover 50 companies together.
                    next_page = payload.get('next_page_token') if provider == 'alpaca' else None
                    if not next_page or next_page == page:
                        break
                    page = next_page
                if record['status'] in {'provider_stopped', 'quota_budget', 'time_budget', 'request_budget'}:
                    break
            self._checkpoint(output)
        return output

    def search(self, provider, row):
        """One company query across the whole window, only when buckets are missing."""
        key = self._key(provider)
        if not key:
            self._record(provider)
            return []
        query = f'"{row["Company"]}" {row["Ticker"]} company news {self.low.date()} to {self.cutoff.date()}'
        if provider == 'parallel':
            url = 'https://api.parallel.ai/v1/search'
            headers = {'x-api-key': key}
            body = {'objective': query,
                    'search_queries': [f'{row["Company"]} company news'],
                    'mode': 'fast', 'max_chars_total': 3000}
        elif provider == 'tavily':
            url = 'https://api.tavily.com/search'
            headers = {'Authorization': 'Bearer ' + key}
            body = {'query': query, 'search_depth': 'basic', 'topic': 'news', 'max_results': 10,
                    'start_date': self.low.date().isoformat(), 'end_date': self.cutoff.date().isoformat(),
                    'include_answer': False, 'include_raw_content': False, 'auto_parameters': False}
        else:
            url = 'https://api.linkup.so/v1/search'
            headers = {'Authorization': 'Bearer ' + key}
            body = {'q': query, 'depth': 'standard', 'outputType': 'searchResults'}
        payload = self._request(provider, url, headers=headers, body=body)
        items = self._items(provider, payload, 'results') if payload else []
        self.partial['items'].extend(items)
        self.partial['pending'] += 1
        self._checkpoint(self.partial)
        return items

