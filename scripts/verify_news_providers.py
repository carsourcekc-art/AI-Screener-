#!/usr/bin/env python3
"""Isolated bounded news discovery. Provider metadata is not publisher verification."""
from __future__ import annotations
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl
from urllib.request import Request, build_opener, HTTPRedirectHandler

TICKERS = 'GRC NGVT JOE VIR STGW UNFI SHOO LYTS SBH INSP SYNA EGBN BATRK ITGR EIG FLGT AMSC CRVL COYA MTN CRNC AMPH HIPO SBC SIBN BFAM DOCS SVC SEZL PCRX'.split()
ALIASES = {'marketaux': ('MARKETAUX_API_TOKEN', 'marketauxcom'), 'newsdata': ('NEWSDATA_API_KEY', 'newsdataio'), 'gnews': ('GNEWS_API_KEY', 'gnewsio')}
ENDPOINTS = {'marketaux': 'https://api.marketaux.com/v1/news/all', 'newsdata': 'https://newsdata.io/api/1/market', 'gnews': 'https://gnews.io/api/v4/search', 'alpaca': 'https://data.alpaca.markets/v1beta1/news'}
MAX_SECONDS = 200
CALL_SECONDS = 8

def utc(value):
    try:
        date = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return date.astimezone(timezone.utc) if date.tzinfo else None
    except (TypeError, ValueError):
        return None

def normalize(value):
    value = re.sub(r'[^a-z0-9]+', ' ', str(value).lower()).strip()
    return re.sub(r'(?:\s+(?:inc|incorporated|incorpor|inco|corp|corporation|corpora|co|company|ltd|limited|holdings))+\s*$', '', value).strip()

def identity(company, title, description):
    name = normalize(company)
    text = ' ' + normalize(str(title) + ' ' + str(description)) + ' '
    return bool(len(name) >= 4 and ' ' + name + ' ' in text)

def redact(value, secrets):
    if isinstance(value, dict):
        return {k: redact(v, secrets) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v, secrets) for v in value]
    if isinstance(value, str):
        for secret in secrets:
            if secret:
                value = value.replace(secret, '[redacted]')
    return value

def public_url(value):
    try:
        p = urlsplit(str(value))
        host = (p.hostname or '').lower()
        if p.scheme not in ('http', 'https') or not host or p.username or p.password:
            return None
        if host in ('news.google.com', 'localhost') or host.endswith('.local'):
            return None
        if any(k.lower() in ('apikey', 'api_key', 'api_token', 'token', 'key') for k, _ in parse_qsl(p.query)):
            return None
        return urlunsplit((p.scheme, p.netloc, p.path, p.query, ''))
    except ValueError:
        return None

def plans(provider, rows, start, end, key):
    groups, group = [], []
    query_limit = 100 if provider == 'newsdata' else 200
    for row in rows:
        proposed = group + [row]
        query = ' OR '.join('"' + normalize(r['Company']) + '"' for r in proposed)
        if group and (len(proposed) > 5 or provider != 'marketaux' and len(query) > query_limit):
            groups.append(group)
            group = []
        group.append(row)
    if group:
        groups.append(group)
    for group in groups:
        symbols = ','.join(r['Ticker'] for r in group)
        if provider == 'marketaux':
            params = dict(api_token=key, symbols=symbols, language='en', filter_entities='true', limit=3, published_after=start.strftime('%Y-%m-%dT%H:%M:%S'), published_before=end.strftime('%Y-%m-%dT%H:%M:%S'))
        elif provider == 'newsdata':
            # Real endpoint rejected the documented symbol parameter (422).
            # Query complete company phrases instead of repeating that request.
            params = dict(apikey=key, q=' OR '.join('"' + normalize(r['Company']) + '"' for r in group), language='en', removeduplicate=1)
        else:
            terms = ['"' + normalize(r['Company']) + '"' for r in group]
            query = ' OR '.join(terms)
            # Preserve whole company terms; no silently truncated query.
            if len(query) > 200:
                raise ValueError('query exceeds provider limit')
            params = dict(apikey=key, q=query, lang='en', max=10, **{'from': start.isoformat(), 'to': end.isoformat()})
        yield group, params

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def worker():
    job = json.load(sys.stdin)
    try:
        request = Request(job['endpoint'] + '?' + urlencode(job['params']), headers=job.get('headers', {}) | {'User-Agent': 'AI-Screener-News-Pilot/1.0'})
        with build_opener(NoRedirect()).open(request, timeout=6) as response:
            raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                result = {'error': 'response_too_large'}
            else:
                result = {'http': response.status, 'payload': json.loads(raw)}
    except HTTPError as e:
        result = {'http': e.code, 'error': 'http_error'}
        try:
            body = json.loads(e.read(16384))
            code = body.get('error', {}).get('code') if isinstance(body.get('error'), dict) else None
            result['error_code'] = code
            # Keep actionable vendor messages, but scrub credentials before
            # they leave the worker. Never include the request URL.
            credentials = [str(v) for k, v in job['params'].items() if k in ('apikey', 'api_token')]
            result['error_details'] = redact(body, credentials + list(job.get('headers', {}).values()))
        except Exception:
            pass
    except Exception as e:
        result = {'error': type(e).__name__}
    print(json.dumps(result))

def call(endpoint, params, headers=None):
    started = time.monotonic()
    try:
        p = subprocess.run([sys.executable, __file__, '--worker'], input=json.dumps({'endpoint': endpoint, 'params': params, 'headers': headers or {}}), capture_output=True, text=True, timeout=CALL_SECONDS)
        result = json.loads(p.stdout) if p.returncode == 0 else {'error': 'worker_failed'}
    except subprocess.TimeoutExpired:
        result = {'error': 'wall_timeout'}
    except (ValueError, OSError):
        result = {'error': 'worker_failed'}
    result['seconds'] = round(time.monotonic() - started, 3)
    return result

def articles(provider, payload):
    name = {'marketaux': 'data', 'newsdata': 'results', 'gnews': 'articles', 'alpaca': 'news'}[provider]
    result = payload.get(name, [])
    return result if isinstance(result, list) else []

def screen(provider, item, rows, start, end):
    if not isinstance(item, dict):
        return None
    title = item.get('title') or item.get('headline') or ''
    description = item.get('description') or item.get('summary') or ''
    date_value = item.get('published_at') or item.get('publishedAt') or item.get('pubDate') or item.get('created_at')
    # NewsData explicitly supplies UTC as pubDateTZ for otherwise naive dates.
    if provider == 'newsdata' and item.get('pubDateTZ') in ('UTC', 'Etc/UTC') and date_value and utc(date_value) is None:
        date_value = str(date_value) + '+00:00'
    date = utc(date_value)
    url = public_url(item.get('url') or item.get('link'))
    tags = item.get('symbols') or item.get('symbol') or []
    if isinstance(tags, str):
        tags = tags.split(',')
    if provider == 'marketaux':
        tags = [x.get('symbol') for x in item.get('entities', []) if isinstance(x, dict)]
    tags = [x for x in tags if isinstance(x, str)] if isinstance(tags, list) else []
    matched = [r['Ticker'] for r in rows if identity(r['Company'], title, description)]
    return {'title': str(title)[:500], 'url': url, 'provider_publication_time': date_value, 'in_window': bool(date and start <= date <= end), 'source_tagged_tickers': sorted(set(tags) & set(TICKERS)), 'identity_screened_tickers': matched, 'eligible_discovery': bool(url and title and date and start <= date <= end and matched), 'publisher_verified': False}

def save(report, path, secrets):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(redact(report, secrets), indent=2) + '\n')
    temporary.replace(path)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--providers', default='marketaux,newsdata,gnews,alpaca')
    parser.add_argument('--cutoff')
    args = parser.parse_args()
    selected = args.providers.split(',')
    if not selected or any(x not in (*ALIASES, 'alpaca') for x in selected):
        parser.error('unknown provider')
    root = Path(__file__).resolve().parents[1]
    companies = json.loads((root / 'diagnostics/fixtures/keyless_candidates_2026-10-12.json').read_text())['companies']
    lookup = {r['Ticker']: r for r in companies}
    rows = [lookup[t] for t in TICKERS]
    end = utc(args.cutoff) if args.cutoff else datetime.now(timezone.utc)
    if end is None:
        parser.error('cutoff must have an explicit timezone')
    start = end - timedelta(days=4)
    began = time.monotonic()
    output = root / 'outputs/news-provider-pilot/report.json'
    secrets = [os.environ.get(n, '').strip() for names in ALIASES.values() for n in names] + [os.environ.get(n, '').strip() for n in ('ALPACA_API_KEY', 'ALPACA_SECRET_KEY')]
    report = {'scope': 'isolated discovery test; no production snapshot or independently verified publisher coverage', 'window_start_utc': start.isoformat(), 'window_end_utc': end.isoformat(), 'tickers': TICKERS, 'limits': {'per_request_seconds': CALL_SECONDS, 'total_seconds': MAX_SECONDS, 'requests_per_provider': 6, 'alpaca_requests': 1, 'retries': 0}, 'limitations': ['Provider dates and ticker tags are not independent publisher verification.', 'First-page capped retrieval does not prove complete coverage or a checked-zero company.', 'NewsData latest market endpoint may expose less than the full four-day window; free delays may apply.', 'Alpaca result here is a single-page discovery baseline.'], 'providers': {}}
    for provider in selected:
        if provider == 'alpaca':
            key, secret = os.environ.get('ALPACA_API_KEY', '').strip(), os.environ.get('ALPACA_SECRET_KEY', '').strip()
            available = bool(key and secret)
        else:
            key = next((os.environ.get(n, '').strip() for n in ALIASES[provider] if os.environ.get(n, '').strip()), '')
            available = bool(key)
        result = report['providers'][provider] = {'credential_available': available, 'status': 'pending' if available else 'credentials_missing', 'calls': [], 'articles': [], 'covered_tickers': []}
        save(report, output, secrets)
        if not available:
            print(f'{provider}: credentials unavailable; saved checkpoint', flush=True)
            continue
        jobs = [(rows, dict(symbols=','.join(TICKERS), start=start.isoformat(), end=end.isoformat(), limit=50, include_content='false'))] if provider == 'alpaca' else plans(provider, rows, start, end, key)
        for group, params in jobs:
            if len(result['calls']) >= (12 if provider == 'newsdata' else 6):
                result['status'] = 'request_budget'
                break
            if time.monotonic() - began > MAX_SECONDS - CALL_SECONDS:
                result['status'] = 'time_budget'
                break
            headers = {'APCA-API-KEY-ID': key, 'APCA-API-SECRET-KEY': secret} if provider == 'alpaca' else {}
            response = call(ENDPOINTS[provider], params, headers)
            payload = response.pop('payload', {})
            info = response | {'requested_tickers': [r['Ticker'] for r in group], 'returned': len(articles(provider, payload)), 'has_more': bool(payload.get('nextPage') or payload.get('next_page_token') or payload.get('totalArticles', 0) > len(articles(provider, payload)) or payload.get('meta', {}).get('found', 0) > len(articles(provider, payload)))}
            result['calls'].append(info)
            for item in articles(provider, payload):
                screened = screen(provider, item, rows, start, end)
                if screened:
                    result['articles'].append(screened)
            result['status'] = 'http_error' if response.get('http', 200) != 200 else 'request_error' if response.get('error') else 'provider_error' if payload.get('status') == 'error' or payload.get('errors') else 'discovery_completed'
            result['covered_tickers'] = sorted({t for x in result['articles'] if x['eligible_discovery'] for t in x['identity_screened_tickers']})
            result['eligible_unique_urls'] = len({x['url'] for x in result['articles'] if x['eligible_discovery']})
            save(report, output, secrets)
            print(f'{provider}: batch {len(result["calls"])}; HTTP {response.get("http", "none")}; {len(result["covered_tickers"])}/30 identity-screened stocks; checkpoint saved', flush=True)
            if result['status'] != 'discovery_completed':
                break
            time.sleep(0.5)
    report['seconds'] = round(time.monotonic() - began, 3)
    report['combined_covered_tickers'] = sorted({t for p in report['providers'].values() for t in p['covered_tickers']})
    report['completed'] = True
    save(report, output, secrets)
    print('NEWS_PILOT_REPORT=' + json.dumps(redact(report, secrets), separators=(',', ':')), flush=True)
    return 0

if __name__ == '__main__':
    if '--worker' in sys.argv:
        worker()
    else:
        raise SystemExit(main())
