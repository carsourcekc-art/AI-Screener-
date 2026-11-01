"""Free-tier API news intake with durable request accounting and raw receipts."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import math
import os
import re
import time
import hashlib
import json
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from screener.news_history import (history_start, bucket_for_publication,
                                   publication_value, publication_eligible, calendar_age)
from .news_api_budget import NewsApiBudget, retry_after_seconds
from .news_sources import _alias, _public_url, direct_issuer_title, publication_time


# Local ceilings, not a claim about the account's remaining provider quota.
CAPS = {'finnhub': 500, 'alpaca': 180, 'marketaux': 100, 'gnews': 100, 'newsdata': 200,
        'parallel': 500, 'tavily': 100, 'linkup': 200}
MONTHLY = {'parallel': 5000, 'tavily': 1000, 'linkup': 4000}
DAILY = {'marketaux': 100, 'gnews': 100, 'newsdata': 200}
# Persisted minimum start intervals for the high-volume providers. Marketaux
# exposes a 30 requests / 60 seconds limit in current receipts; its 2.1 second
# spacing leaves a small margin. NewsData and GNews use their free-tier limits.
PROVIDER_MIN_INTERVALS = {'alpaca': .35, 'finnhub': 1.25, 'marketaux': 2.1,
                          'gnews': 1.1, 'newsdata': 30.1}
PERSISTED_RATE_PROVIDERS = frozenset(PROVIDER_MIN_INTERVALS)
KEYS = {'alpaca': ('ALPACA_API_KEY',), 'newsdata': ('NEWSDATA_API_KEY', 'newsdataio'),
        'marketaux': ('MARKETAUX_API_TOKEN', 'marketauxcom'),
        'gnews': ('GNEWS_API_KEY', 'gnewsio'), 'parallel': ('PARALLEL_API_KEY',),
        'finnhub': ('FINNHUB_API_KEY','FINNHUB_API','FINNHUB'),
        'tavily': ('TAVILY_API_KEY','TAVILY_API'), 'linkup': ('LINKUP_API_KEY','LINK_UP_API_KEY')}
SECRET_NAMES = tuple(dict.fromkeys(name for names in KEYS.values() for name in names)) + ('ALPACA_SECRET_KEY',)


def _is_generic_instrument_page_title(title):
    """Reject dated search results that are quote/profile pages, not stories."""
    if not isinstance(title, str):
        return False
    value = re.sub(r'\s+', ' ', title).strip().lower()
    # Search APIs can date a company's stock landing page like an article.
    # Issuer matching alone cannot distinguish those pages from reporting.
    patterns = (
        r'\bstock\s+quote\b',
        r'\bshare\s+quote\b',
        r'\bcompany\s+profile\b',
        r'\bstock\s+price\s*,\s*news\s*,\s*earnings\s*(?:&|and)\s*company\s+profile\b',
        r'\b(?:common\s+)?stock\s*\([^)]*\)\s*(?:stock\s+)?quote\b',
    )
    return any(re.search(pattern, value) for pattern in patterns)


def _safe_url(url, secrets=()):
    """Retain article identity parameters; strip tracking and credential-bearing query values."""
    if not isinstance(url, str) or not _public_url(url):
        return ''
    parsed = urlparse(url)
    if parsed.username or parsed.password:
        return ''
    safe_query = []
    credential_names = {'key', 'api_key', 'apikey', 'token', 'access_token', 'auth',
                        'authorization', 'secret', 'client_secret', 'signature', 'sig',
                        'credential', 'x-amz-credential', 'x-amz-security-token'}
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        lower = key.lower()
        if lower.startswith('utm_') or lower in {'fbclid', 'gclid'}:
            continue
        if lower in credential_names or lower.endswith(('_key', '_token', '_secret', '_signature')):
            continue
        if any(secret and secret in value for secret in secrets):
            continue
        safe_query.append((key, value))
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path,
                       '', urlencode(safe_query, doseq=True), ''))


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
        self.report = {'scope': 'API supplied; publisher not checked', 'providers': {},
                       'counts': {'raw_records': 0, 'unique_articles': 0,
                                  'ticker_matches': 0, 'eligible_headline_slots': 0,
                                  'pending_candidates': 0}}
        self.partial = {'items': [], 'api_records': [], 'successes': [], 'failures': [], 'pending': 0}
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

    def _request(self, provider, url, *, params=None, headers=None, body=None, _deferred=False):
        record = self._record(provider)
        if record['requests'] >= self.caps[provider]:
            record['status'] = 'request_budget'
            return None
        if record['status'] in {'provider_stopped', 'quota_budget', 'time_budget'} and not _deferred:
            return None
        self._last_outcome = None
        work = params if params is not None else body if body is not None else {}
        safe_work = {str(k): v for k, v in (work.items() if isinstance(work, dict) else [])
                     if not any(secret in str(k).lower() for secret in ('key', 'token', 'secret', 'auth'))}
        work_hash = hashlib.sha256(json.dumps(safe_work, sort_keys=True, default=str).encode()).hexdigest()[:16]
        scope_id = f"{self.env.get('GITHUB_RUN_ID', 'local')}:{urlparse(url).path}:{work_hash}"
        run_scope_id = str(self.env.get('GITHUB_RUN_ID', 'local'))
        now = self._monotonic()
        interval = (self.newsdata_interval_seconds if provider == 'newsdata'
                    else PROVIDER_MIN_INTERVALS.get(provider, .35))
        wait = max(0, self._last.get(provider, now - interval) + interval - now)
        deadline = self.discovery_deadline if provider not in MONTHLY else getattr(self.client, 'deadline', None)
        if deadline is not None and now + wait + 8 >= deadline:
            record['status'] = 'time_budget'
            return None
        monthly = MONTHLY.get(provider)
        day = DAILY.get(provider)
        allowed = True
        if self.budget:
            try:
                # Share provider cooldown/disabled state across concurrent collectors;
                # retry scope is stable per run and endpoint path, never per secret/query.
                state = self.budget.provider_state(provider, scope_id=scope_id, run_scope_id=run_scope_id)
                if state.get('disabled') or state.get('run_disabled') or (state.get('scope') or {}).get('retry_exhausted'):
                    record['status'] = 'provider_stopped'
                    self._last_outcome = 'terminal'
                    return None
                if state.get('cooldown_active'):
                    if not _deferred:
                        record['status'] = 'provider_stopped'; self._last_outcome = 'rate_limited'
                        return None
                    try:
                        until = datetime.fromisoformat(state.get('cooldown_until', ''))
                        wait = max(0.0, (until - self.budget._now()).total_seconds())
                    except (TypeError, ValueError):
                        record['status'] = 'provider_stopped'; self._last_outcome = 'terminal'
                        return None
                    deadline = self.discovery_deadline or getattr(self.client, 'deadline', None)
                    if wait > 90 or deadline is not None and self._monotonic() + wait + 8 >= deadline:
                        record['status'] = 'time_budget'; self._last_outcome = 'cooldown_pending'
                        return None
                    if wait: self._sleep(wait)
                    state = self.budget.provider_state(provider, scope_id=scope_id, run_scope_id=run_scope_id)
                    if state.get('cooldown_active'):
                        record['status'] = 'provider_stopped'; self._last_outcome = 'cooldown_pending'
                        return None
                if monthly:
                    day = self.budget.allocation(provider, monthly)
                if provider in PERSISTED_RATE_PROVIDERS:
                    wait = max(wait, self.budget.claim_interval(
                        provider, min_interval_seconds=interval))
            except (ValueError, OSError):
                # Fail closed for this API, preserving public feeds/cached news.
                allowed = False
        if wait:
            if deadline is not None and self._monotonic() + wait + 8 >= deadline:
                record['status'] = 'time_budget'
                return None
            self._sleep(wait)
            record['rate_limit_wait_seconds'] += wait
        if deadline is not None and self._monotonic() + 8 >= deadline:
            record['status'] = 'time_budget'
            return None
        # Reserve usage only after pacing and deadline checks, immediately
        # before the HTTP attempt. A skipped request must not burn daily or
        # monthly allowance in the durable ledger.
        if self.budget and allowed:
            try:
                allowed = self.budget.reserve(provider, day_limit=day, month_limit=monthly)
            except (ValueError, OSError):
                allowed = False
        if not allowed:
            record['status'] = 'quota_budget'
            return None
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
                for name in SECRET_NAMES:
                    if self.env.get(name): message = message.replace(str(self.env[name]), '[REDACTED]')
                record['error_message'] = message
            response.raise_for_status()
            payload = response.json()
            if provider == 'finnhub' and isinstance(payload, list):
                payload = {'news': payload}
            if not isinstance(payload, dict) or payload.get('status') == 'error' or payload.get('error') or payload.get('errors'):
                raise ValueError('invalid provider response')
            record['status'] = 'observed_pages_only'
            if self.budget:
                self.budget.record_provider_outcome(provider, 'success', scope_id=scope_id, run_scope_id=run_scope_id)
            return payload
        except Exception as exc:
            # Error strings/URLs can contain credentials. Only safe outcomes are saved.
            record['status'] = 'provider_stopped'
            response = getattr(exc, 'response', None)
            status = getattr(response, 'status_code', None)
            headers = getattr(response, 'headers', {}) or {}
            outcome, cooldown = 'transient', 15
            message = str(getattr(response, 'text', '')).lower()
            daily_quota = any(k in message for k in ('quota', 'daily limit'))
            if daily_quota:
                outcome = 'daily_quota'
                retry = retry_after_seconds(headers, include_rate_reset=False) or 0
                now = datetime.now(timezone.utc)
                daily_window = (now.replace(hour=0, minute=0, second=0, microsecond=0)
                                + timedelta(days=1) - now).total_seconds()
                # A minute reset or short Retry-After must not reopen a daily cap.
                cooldown = max(daily_window, retry)
            elif status == 429:
                outcome = 'rate_limited'
                reset = retry_after_seconds(headers)
                cooldown = 60 if reset is None else reset
            elif status == 401: outcome = 'invalid_key'
            elif status == 403: outcome = 'auth_error'
            elif status == 402: outcome = 'premium_endpoint'
            self._last_outcome = outcome
            if self.budget:
                if outcome == 'transient':
                    try:
                        prior = self.budget.provider_state(provider, scope_id=scope_id, run_scope_id=run_scope_id)
                        failures = int((prior.get('scope') or {}).get('transient_failures', 0)) + 1
                        cooldown = min(30, 5 * (2 ** (failures - 1)))
                    except (ValueError, TypeError, OSError):
                        cooldown = 5
                try:
                    self.budget.record_provider_outcome(provider, outcome, cooldown_seconds=cooldown,
                                                         scope_id=scope_id, run_scope_id=run_scope_id)
                except (ValueError, OSError):
                    pass
            return None

    def _safe_api_record(self, item):
        """Keep useful source fields while excluding credentials and arbitrary payloads."""
        if not isinstance(item, dict):
            raw_value = str(item)[:500]
            for name in SECRET_NAMES:
                secret = str(self.env.get(name) or '')
                if secret: raw_value = raw_value.replace(secret, '[REDACTED]')
            return {'record_type': type(item).__name__, 'raw_value': raw_value}
        fields = ('title', 'headline', 'name', 'url', 'link', 'pubDate', 'created_at',
                  'published_at', 'publishedAt', 'publish_date', 'published_date',
                  'datetime', 'summary', 'description', 'content', 'snippet',
                  'source', 'symbol', 'symbols', 'ticker', 'tickers', 'entities')
        safe = {}
        secrets = [str(self.env.get(name)) for name in SECRET_NAMES
                   if self.env.get(name)]
        for field in fields:
            value = item.get(field)
            if value is not None:
                # Avoid unexpectedly large provider content and nested arbitrary data.
                if isinstance(value, (str, int, float, bool)):
                    safe[field] = str(value)[:12000] if isinstance(value, str) else value
                elif isinstance(value, (list, tuple)):
                    safe[field] = [str(part)[:500] for part in value[:50]]
                elif isinstance(value, dict):
                    safe[field] = {str(k)[:80]: str(v)[:500] for k, v in list(value.items())[:30]
                                   if not any(secret in str(k).lower() for secret in ('key', 'token', 'secret', 'auth'))}
                if field in {'url', 'link'} and isinstance(safe.get(field), str):
                    safe[field] = _safe_url(safe[field], secrets)
        def scrub(value):
            if isinstance(value, str):
                for secret in secrets: value = value.replace(secret, '[REDACTED]')
                return value
            if isinstance(value, list): return [scrub(part) for part in value]
            if isinstance(value, dict): return {key: scrub(part) for key, part in value.items()}
            return value
        return scrub(safe)

    def _items(self, provider, payload, key, request_association=None):
        record = self._record(provider)
        rows = payload.get(key, [])
        if not isinstance(rows, list):
            record['status'] = 'provider_stopped'
            return []
        output = []
        request_association = request_association or []
        run_id = str(self.env.get('GITHUB_RUN_ID', 'local'))
        request_id = f'{run_id}:{provider}:{record["requests"]}:{time.time_ns()}'
        seen_ids = getattr(self, '_seen_api_ids', set())
        self._seen_api_ids = seen_ids
        for item in rows:
            record['raw_records'] += 1
            raw = self._safe_api_record(item)
            title = item.get('title') or item.get('headline') or item.get('name') if isinstance(item, dict) else ''
            if not isinstance(title, str): title = None
            link = item.get('link') or item.get('url') if isinstance(item, dict) else ''
            stamp = ((item.get('pubDate') or item.get('created_at') or item.get('published_at') or item.get('publishedAt') or item.get('publish_date') or item.get('published_date')) if isinstance(item, dict) else None)
            if provider == 'finnhub' and isinstance(item, dict) and isinstance(item.get('datetime'), (int, float)) and item['datetime'] > 0:
                try:
                    stamp = datetime.fromtimestamp(item['datetime'], timezone.utc).isoformat()
                except (OverflowError, OSError, ValueError):
                    stamp = str(item.get('datetime'))
            if provider == 'newsdata' and isinstance(item, dict) and item.get('pubDateTZ') in ('UTC', 'Etc/UTC') and stamp and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(stamp).strip()) and publication_time(stamp) is None:
                stamp = str(stamp) + '+00:00'
            date = publication_value(stamp)
            explicit_symbols = []
            if isinstance(item, dict):
                for field in ('symbols', 'symbol', 'tickers', 'ticker'):
                    value = item.get(field)
                    if isinstance(value, str): explicit_symbols.extend(re.split(r'[,; ]+', value.upper()))
                    elif isinstance(value, (list, tuple)): explicit_symbols.extend(str(v).upper() for v in value)
                entities = item.get('entities')
                if isinstance(entities, list):
                    explicit_symbols.extend(str(e.get('symbol', '')).upper() for e in entities if isinstance(e, dict))
            snippet_parts = [item.get(name) for name in ('summary', 'description', 'snippet', 'content')
                             if isinstance(item, dict) and isinstance(item.get(name), str)]
            evidence_text = ' '.join([title or '', *snippet_parts])
            explicit_matches = [row for row in self.rows if row.get('Ticker', '').upper() in explicit_symbols]
            # Related-ticker tags and query scope are discovery hints only.
            # Require the issuer or an explicit ticker in the headline itself.
            matched = [row for row in self.rows
                       if title and direct_issuer_title(title, row['Ticker'], row['Company'])]
            explicit_matches = [row for row in explicit_matches if row in matched]
            association = [row['Ticker'] for row in matched]
            if not association:
                association_status = 'ambiguous_or_unmatched'
            elif explicit_matches:
                association_status = 'matched_explicit_multiple'
            elif len(association) == 1:
                association_status = 'matched'
            else:
                association_status = 'multiple_matches'
            date_status = 'valid' if date is not None else ('missing' if not stamp else 'malformed')
            try:
                secrets = [str(self.env.get(name)) for name in SECRET_NAMES
                           if self.env.get(name)]
                safe_link = _safe_url(link, secrets)
                public_link = bool(safe_link)
                host = urlparse(safe_link).hostname if public_link else None
            except (TypeError, ValueError):
                public_link, host, safe_link = False, None, ''
            age = calendar_age(stamp, self.cutoff)
            in_window = bool(date is not None and age is not None and age <= 28 and
                             publication_eligible(stamp, self.cutoff))
            seen_key = (safe_link.lower(), re.sub(r'[^a-z0-9]', '', str(title or '').lower()))
            duplicate = seen_key in seen_ids
            if title and safe_link: seen_ids.add(seen_key)
            eligible = bool(title and public_link and in_window and association and
                            (len(association) == 1 or explicit_matches) and
                            host not in ('news.google.com', 'www.bing.com') and
                            not _is_generic_instrument_page_title(title))
            publisher_candidate = bool(provider in MONTHLY and date_status == 'missing'
                and title and public_link and association
                and (len(association) == 1 or explicit_matches)
                and host not in ('news.google.com', 'www.bing.com')
                and not _is_generic_instrument_page_title(title))
            eligibility = 'eligible' if eligible else ('pending' if date_status != 'valid' or not association else 'rejected')
            raw_record = {'provider': provider,
                          'request_id': request_id,
                          'receipt_id': f'{request_id}:{record["raw_records"]}',
                          'request_association': list(request_association), 'received_index': record['raw_records'],
                          'metadata': raw, 'original_date': stamp, 'date_status': date_status,
                          'company_association': association, 'association_status': association_status,
                          'eligibility_status': eligibility, 'duplicate_status': 'duplicate' if duplicate else 'first_observed',
                          'provenance': 'api_supplied_publisher_not_checked'}
            if title and _is_generic_instrument_page_title(title):
                raw_record['rejection_reason'] = 'generic_instrument_or_profile_page_title'
            self.partial['api_records'].append(raw_record)
            self.report['counts']['raw_records'] += 1
            if not isinstance(item, dict):
                continue
            if not eligible:
                # Search APIs can omit original publication time. They can still
                # supply a link for bounded original-publisher verification.
                # Never put an undated snippet directly into a dated news slot.
                if publisher_candidate:
                    output.append({'content': {'title': title,
                        'canonicalUrl': {'url': safe_link}, 'pubDate': None},
                        'discovery_provider': provider, 'symbols': association,
                        'provenance': 'search_candidate_publisher_required',
                        'publication_verified': False})
                    record['publisher_verification_candidates'] = record.get(
                        'publisher_verification_candidates', 0) + 1
                continue
            summary = item.get('summary') or item.get('description') or item.get('snippet') or item.get('content') or ''
            output.append({'content': {'title': title, 'canonicalUrl': {'url': safe_link},
                                       'pubDate': date.isoformat(), 'summary': str(summary)[:12000]},
                           'discovery_provider': provider,
                           'provenance': 'api_supplied_publisher_not_checked',
                           'publication_verified': False, 'symbols': association})
            record['eligible_records'] += 1
            self.report['counts']['ticker_matches'] += 1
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
        deferred_requests = []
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
                        if self._last_outcome in {'transient', 'rate_limited'}:
                            deferred_requests.append({'provider': provider, 'url': url, 'params': dict(params),
                                'headers': dict(headers), 'group': group, 'result_key': result_key,
                                'attempts': 0})
                        output['pending'] += len(groups) - index
                        if record['status'] == 'provider_stopped': output['failures'].append(provider + ' discovery failed')
                        break
                    output['items'].extend(self._items(provider, payload, result_key,
                        group if isinstance(group, list) else [group]))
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
        # Revisit only failed work after all other keyed providers have had a turn.
        # The shared budget applies provider cooldowns and allows two retries per work scope.
        while deferred_requests and any(item['attempts'] < 2 for item in deferred_requests):
            if self.discovery_deadline is not None and self._monotonic() + 8 >= self.discovery_deadline:
                break
            next_round = []
            for task in deferred_requests:
                if task['attempts'] >= 2: continue
                payload = self._request(task['provider'], task['url'], params=task['params'],
                    headers=task['headers'], _deferred=True)
                task['attempts'] += 1
                if payload is not None:
                    output['items'].extend(self._items(task['provider'], payload, task['result_key'], task['group']))
                    output['successes'].append(task['provider'] + ' bounded retry')
                    output['pending'] = max(0, output['pending'] - 1)
                    output['failures'] = [item for item in output['failures']
                                          if item != task['provider'] + ' discovery failed']
                elif self._last_outcome in {'transient', 'rate_limited'} and task['attempts'] < 2:
                    next_round.append(task)
                self._checkpoint(output)
            deferred_requests = next_round
        # Counters distinguish source volume, useful unique stories, company matches,
        # slots with valid date/company data, and every remaining candidate.
        unique = {}
        for item in output['items']:
            content = item.get('content', {})
            url = content.get('canonicalUrl', {}).get('url', '')
            parsed = urlparse(url)
            key = parsed._replace(query='', fragment='').geturl().lower() if url else (
                re.sub(r'[^a-z0-9]', '', str(content.get('title', '')).lower()), content.get('pubDate'))
            unique.setdefault(str(key), item)
        slots = {}
        for item in unique.values():
            content = item.get('content', {})
            bucket = bucket_for_publication(content.get('pubDate'), self.cutoff)
            if not bucket: continue
            for ticker in item.get('symbols', []):
                slots.setdefault((ticker, bucket), set()).add(str(content.get('title', '')).lower())
        saved_slots = sum(min(3, len(titles)) if bucket == 'News Title' else min(1, len(titles))
                          for (_, bucket), titles in slots.items())
        counts = self.report['counts']
        counts['unique_articles'] = len(unique)
        counts['ticker_matches'] = sum(len(item.get('symbols', [])) for item in unique.values())
        counts['eligible_headline_slots'] = saved_slots
        counts['pending_candidates'] = sum(row.get('eligibility_status') != 'eligible'
                                           for row in output['api_records']) + output['pending']
        output['counts'] = dict(counts)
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
                    'include_published_date': True,
                    'include_answer': False, 'include_raw_content': False, 'auto_parameters': False}
        else:
            url = 'https://api.linkup.so/v1/search'
            headers = {'Authorization': 'Bearer ' + key}
            body = {'q': query, 'depth': 'standard', 'outputType': 'searchResults'}
        payload = self._request(provider, url, headers=headers, body=body)
        items = self._items(provider, payload, 'results', [row]) if payload else []
        self.partial['items'].extend(items)
        self.partial['pending'] += 1
        self._checkpoint(self.partial)
        return items
