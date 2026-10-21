"""Bounded vendor discovery; every story still requires publisher verification."""
from datetime import timedelta
from screener.news_history import history_start
import math
import os
import re
import time
from urllib.parse import urlparse

from .news_sources import _alias, _public_url, direct_issuer_title, publication_time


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


def company_query(rows):
    def name(row):
        # Some exchange names end in a truncated legal suffix.
        return re.sub(r'\s+(?:inco|incorpor|corpora)$', '', _alias(row['Company']))
    return ' OR '.join('"' + name(row) + '"' for row in rows)


class KeyedNewsDiscovery:
    def __init__(self, rows, cutoff, client, *, env=None, request_caps=None,
                 progress=None, checkpoint=None, newsdata_interval_seconds=30.1,
                 monotonic=None, sleep=None):
        self.rows, self.cutoff, self.client = rows, cutoff, client
        self.env = os.environ if env is None else env
        self.caps = request_caps or {'newsdata': 20, 'alpaca': 8}
        interval = float(newsdata_interval_seconds)
        if isinstance(newsdata_interval_seconds, bool) or not math.isfinite(interval) or interval < 30.1:
            raise ValueError('NewsData spacing must be at least 30.1 seconds')
        self.newsdata_interval_seconds = interval
        self._monotonic = monotonic or time.monotonic
        self._sleep = sleep or time.sleep
        self._last_newsdata_request_at = None
        self.progress, self.checkpoint = progress, checkpoint
        self.report = {'scope': 'provider discovery only; original publisher verification required', 'providers': {}}

    def load(self):
        output = {'items': [], 'successes': [], 'failures': [], 'pending': 0}
        low = history_start(self.cutoff)
        for provider in ('alpaca', 'newsdata'):
            record = self.report['providers'][provider] = {'status': 'credentials_missing', 'requests': 0, 'raw_records': 0, 'eligible_records': 0, 'http_statuses': [], 'rate_limit_wait_seconds': 0.0}
            if provider == 'newsdata':
                key = self.env.get('NEWSDATA_API_KEY') or self.env.get('newsdataio')
            else:
                key = self.env.get('ALPACA_API_KEY')
            key = str(key or '').strip()
            secret = self.env.get('ALPACA_SECRET_KEY') if provider == 'alpaca' else None
            if not key or provider == 'alpaca' and not secret:
                output['pending'] += 1
                continue
            symbols = [r['Ticker'] for r in self.rows if r.get('Ticker')]
            if provider == 'newsdata':
                jobs = list(company_groups([r for r in self.rows if r.get('Company')]))
            else:
                jobs = [symbols[i:i+50] for i in range(0, len(symbols), 50)]
            for index, group in enumerate(jobs):
                if record['requests'] >= self.caps[provider]:
                    record['status'] = 'request_budget'
                    output['pending'] += len(jobs) - index
                    break
                if provider == 'newsdata':
                    url = 'https://newsdata.io/api/1/market'
                    params = {'apikey': key, 'q': company_query(group), 'language': 'en', 'removeduplicate': 1}
                    if len(params['q']) > 100:
                        output['pending'] += 1
                        output['failures'].append('newsdata company name exceeds query limit')
                        continue
                    headers = {}
                    result_key = 'results'
                else:
                    url = 'https://data.alpaca.markets/v1beta1/news'
                    params = {'symbols': ','.join(group), 'start': low.isoformat(), 'end': self.cutoff.isoformat(), 'limit': 50, 'include_content': 'false'}
                    headers = {'APCA-API-KEY-ID': key, 'APCA-API-SECRET-KEY': secret}
                    result_key = 'news'
                if provider == 'newsdata':
                    now = self._monotonic()
                    wait = 0.0 if self._last_newsdata_request_at is None else max(
                        0.0, self._last_newsdata_request_at + self.newsdata_interval_seconds - now
                    )
                    deadline = getattr(self.client, 'deadline', None)
                    reserve = min(8.0, float(getattr(self.client, 'timeout', 8.0)))
                    if deadline is not None and now + wait + reserve >= deadline:
                        record['status'] = 'time_budget'
                        output['pending'] += len(jobs) - index
                        break
                    if wait:
                        self._sleep(wait)
                        record['rate_limit_wait_seconds'] += wait
                    self._last_newsdata_request_at = self._monotonic()
                record['requests'] += 1
                try:
                    response = self.client.get(url, params=params, headers=headers, timeout=8, allow_redirects=False)
                    record['http_statuses'].append(response.status_code)
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict) or payload.get('status') == 'error':
                        raise ValueError('invalid provider response')
                    items = payload.get(result_key, [])
                    if not isinstance(items, list):
                        raise ValueError('invalid articles list')
                    record['status'] = 'observed_first_pages_only'
                    output['successes'].append(provider + ' bounded discovery')
                    # Even a successful empty first page is not complete news coverage.
                    output['pending'] += 1
                    for item in items:
                        record['raw_records'] += 1
                        if not isinstance(item, dict):
                            continue
                        title = item.get('title') or item.get('headline')
                        link = item.get('link') or item.get('url')
                        stamp = item.get('pubDate') or item.get('created_at')
                        if provider == 'newsdata' and item.get('pubDateTZ') in ('UTC', 'Etc/UTC') and publication_time(stamp) is None and stamp:
                            stamp = str(stamp) + '+00:00'
                        date = publication_time(stamp)
                        if not title or not _public_url(link) or not date or not low <= date <= self.cutoff:
                            continue
                        if urlparse(link).hostname in ('news.google.com', 'www.bing.com'):
                            continue
                        if not any(direct_issuer_title(title, row['Ticker'], row['Company']) for row in self.rows):
                            continue
                        output['items'].append({'content': {'title': title, 'canonicalUrl': {'url': link}, 'pubDate': date.isoformat()}, 'discovery_provider': provider})
                        record['eligible_records'] += 1
                except Exception as exc:
                    # Never record request URLs or exception text containing keys.
                    record['status'] = type(exc).__name__
                    output['failures'].append(provider + ' discovery failed')
                    output['pending'] += len(jobs) - index
                    break
                finally:
                    if self.checkpoint:
                        self.checkpoint(self.report, output)
                    if self.progress:
                        self.progress(f'News: {provider} discovery completed request {record["requests"]}; {record["eligible_records"]} candidate links')
        return output
