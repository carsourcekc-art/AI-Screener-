"""Bounded HTTP and missing-only Yahoo/TradingView backups."""
import json
import threading
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import requests

from .fields import missing, number


class SourceUnavailable(Exception):
    pass


class Client:
    def __init__(self, config):
        self.config = config
        self.deadline = time.monotonic() + config['max_runtime_seconds']
        self.lock = threading.Lock()
        self.next_request = 0
        self.stats = Counter()
        self.failures = Counter()
        self.blocked = set()
        self.errors = []
        self.local = threading.local()

    def remaining(self):
        return max(0, self.deadline - time.monotonic())

    def request(self, source, url, payload=None):
        host = urlsplit(url).hostname or ''
        if not (host == 'finviz.com' or host.endswith('.yahoo.com') or host == 'scanner.tradingview.com'):
            raise ValueError('Source outside the three-source allowlist')
        with self.lock:
            if source in self.blocked or self.remaining() < 1 or self.stats['requests'] >= self.config['max_requests']:
                raise SourceUnavailable(f'{source}: circuit or run budget exhausted')
            self.stats['requests'] += 1
            self.stats[source + '_requests'] += 1
            slot = max(time.monotonic(), self.next_request)
            self.next_request = slot + self.config['request_spacing_seconds']
        delay = slot - time.monotonic()
        if delay > 0:
            time.sleep(min(delay, self.remaining()))
        if not hasattr(self.local, 'session'):
            self.local.session = requests.Session()
            self.local.session.headers.update({'User-Agent': 'Mozilla/5.0 (compatible; PersonalStockResearch/1.0)',
                                               'Accept': 'text/html,application/json'})
        try:
            timeout = max(.1, min(self.config['request_timeout_seconds'], self.remaining()))
            response = self.local.session.request('POST' if payload is not None else 'GET', url,
                                                  json=payload, timeout=(timeout, timeout))
            response.raise_for_status()
            if any(marker in response.text[:20000].lower() for marker in
                   ('<title>just a moment', '<title>access denied', 'verify you are human')):
                raise SourceUnavailable('Provider returned an access challenge')
            # Redirect destinations must stay within the source allowlist too.
            final_host = urlsplit(response.url).hostname or ''
            if not (final_host == 'finviz.com' or final_host.endswith('.yahoo.com') or final_host == 'scanner.tradingview.com'):
                raise SourceUnavailable('Unexpected redirect host')
            with self.lock:
                self.failures[source] = 0
            return response.text
        except (requests.RequestException, SourceUnavailable) as exc:
            with self.lock:
                self.failures[source] += 1
                self.stats[source + '_errors'] += 1
                if len(self.errors) < 100:
                    self.errors.append({'source': source, 'host': host, 'error': str(exc)[:250]})
                if self.failures[source] >= self.config['source_failure_limit']:
                    self.blocked.add(source)
            raise SourceUnavailable(str(exc)) from exc


# Quote fields use export units, not Yahoo's raw dollars/shares or fractions.
YAHOO_MAP = {
    'marketCap': ('Market Cap', 1e-6), 'regularMarketPrice': ('Price', 1),
    'regularMarketOpen': ('Open', 1), 'regularMarketDayHigh': ('High', 1),
    'regularMarketDayLow': ('Low', 1), 'regularMarketPreviousClose': ('Prev Close', 1),
    'regularMarketVolume': ('Volume', 1), 'regularMarketChangePercent': ('Change', 1),
    'averageDailyVolume3Month': ('Average Volume', 1e-3),
    'postMarketPrice': ('After-Hours Close', 1), 'postMarketChangePercent': ('After-Hours Change', 1),
    'epsTrailingTwelveMonths': ('EPS (ttm)', 1), 'epsForward': ('EPS Next Year Estimate', 1),
    'trailingPE': ('P/E', 1), 'forwardPE': ('Forward P/E', 1),
    'sharesOutstanding': ('Shares Outstanding', 1e-6),
}


def yahoo_quotes(client, tickers):
    from urllib.parse import urlencode
    if not tickers:
        return {}
    raw = client.request('Yahoo', 'https://query1.finance.yahoo.com/v7/finance/quote?' +
                         urlencode({'symbols': ','.join(t.replace('.', '-') for t in tickers)}))
    data = json.loads(raw)
    results = {}
    for item in data.get('quoteResponse', {}).get('result', []):
        ticker = item.get('symbol', '').replace('-', '.')
        values = {}
        for key, (field, scale) in YAHOO_MAP.items():
            value = number(item.get(key))
            if value is not None:
                values[field] = value * scale
        results[ticker] = values
    if not results:
        raise SourceUnavailable('Yahoo returned no quote rows')
    return results


def yahoo_news(client, ticker):
    from urllib.parse import urlencode
    raw = client.request('YahooNews', 'https://finance.yahoo.com/rss/headline?' +
                         urlencode({'s': ticker.replace('.', '-'), 'region': 'US', 'lang': 'en-US'}))
    root = ET.fromstring(raw)
    stories = []
    for item in root.findall('.//item'):
        title, url, date = item.findtext('title'), item.findtext('link'), item.findtext('pubDate')
        try:
            stamp = parsedate_to_datetime(date)
        except (ValueError, TypeError):
            continue
        if title and url and stamp.tzinfo and urlsplit(url).scheme in ('http', 'https'):
            stories.append({'title': title, 'url': url, 'published_at': stamp.isoformat(), 'source': 'Yahoo'})
    return stories


# Reused verified scanner column names and recommendation scale from
# collectors/field_enrichment.py at bafe375b. No legacy module is imported.
TV_FIELDS = {
    'close': ('Price', 1), 'open': ('Open', 1), 'high': ('High', 1), 'low': ('Low', 1),
    'volume': ('Volume', 1), 'change': ('Change', 1),
    'market_cap_basic': ('Market Cap', 1e-6),
    'float_shares_outstanding_current': ('Shares Float', 1e-6),
    'total_shares_outstanding_current': ('Shares Outstanding', 1e-6),
    'beta_5_year': ('Beta', 1), 'recommendation_mark': ('Analyst Recom', None),
    'earnings_per_share_forecast_next_fq': ('EPS Next Q', 1),
    'earnings_per_share_diluted_yoy_growth_fq': ('EPS Growth Quarter Over Quarter', 1),
    'eps_surprise_percent_fq': ('EPS Surprise', 1),
    'revenue_surprise_percent_fq': ('Revenue Surprise', 1),
    'gross_margin': ('Gross Margin', 1), 'operating_margin': ('Operating Margin', 1),
    'enterprise_value_ebitda_ttm': ('EV/EBITDA', 1), 'quick_ratio_fq': ('Quick Ratio', 1),
    'long_term_debt_to_equity_fq': ('LT Debt/Equity', 1),
}


def tradingview_universe(client):
    """Discover listed US stocks using the public scanner when Finviz pages stop."""
    columns = ['name', 'exchange', 'country', 'type'] + list(TV_FIELDS)
    rows, seen = [], set()
    start, total = 0, None
    while client.remaining() > 1:
        raw = client.request('TradingViewUniverse', 'https://scanner.tradingview.com/america/scan',
                             {'filter': [
                                 {'left': 'type', 'operation': 'equal', 'right': 'stock'},
                                 {'left': 'exchange', 'operation': 'in_range', 'right': ['NASDAQ', 'NYSE']},
                                 {'left': 'country', 'operation': 'equal', 'right': 'US'}],
                              'columns': columns, 'range': [start, start + 199]})
        data = json.loads(raw)
        count = data.get('totalCount')
        page = data.get('data')
        if not isinstance(count, int) or not isinstance(page, list) or count < 1:
            raise ValueError('TradingView universe response is incomplete')
        if total is None:
            total = count
        elif count != total:
            raise ValueError('TradingView universe changed during pagination')
        if not page and start < total:
            raise ValueError('TradingView universe stopped before completion')
        for item in page:
            symbol = item.get('s', '')
            values = dict(zip(columns, item.get('d', [])))
            if ':' not in symbol:
                continue
            exchange, ticker = symbol.split(':', 1)
            if (exchange not in ('NASDAQ', 'NYSE') or values.get('type') != 'stock'
                    or values.get('country') not in ('US', 'USA', 'United States')
                    or ticker in seen):
                continue
            row = {'Ticker': ticker, 'Exchange': exchange, 'Country': 'USA', 'Security Type': 'Stock'}
            for key, (field, scale) in TV_FIELDS.items():
                value = number(values.get(key))
                if value is not None:
                    row[field] = 2 * value - 1 if scale is None and 1 <= value <= 3 else value * scale if scale else None
            rows.append({k: v for k, v in row.items() if v is not None})
            seen.add(ticker)
        start += len(page)
        if start >= total:
            return rows, total
    raise SourceUnavailable('TradingView universe budget exhausted')


def tradingview(client, rows):
    columns = ['name', 'is_primary'] + list(TV_FIELDS)
    symbols = [f"{('NASDAQ' if r.get('Exchange') in ('NASD', 'NASDAQ', 'NMS', 'NGM', 'NCM') else 'NYSE')}:{r['Ticker']}"
               for r in rows if r.get('Exchange') in ('NASD', 'NASDAQ', 'NMS', 'NGM', 'NCM', 'NYSE', 'NYQ')]
    if not symbols:
        return {}
    raw = client.request('TradingView', 'https://scanner.tradingview.com/america/scan',
                         {'symbols': {'tickers': symbols}, 'columns': columns,
                          'range': [0, len(symbols)],
                          'filter': [{'left': 'is_primary', 'operation': 'equal', 'right': True}]})
    data = json.loads(raw)
    grouped = {}
    for item in data.get('data', []):
        if item.get('s') not in symbols:
            continue
        source = dict(zip(columns, item.get('d', [])))
        if source.get('is_primary') is not True:
            continue
        values = {}
        for key, (field, scale) in TV_FIELDS.items():
            value = number(source.get(key))
            if value is not None:
                if scale is None:
                    if not 1 <= value <= 3:
                        continue
                    values[field] = 2 * value - 1
                else:
                    values[field] = value * scale
        grouped.setdefault(item['s'].split(':', 1)[1], []).append(values)
    return {t: values[0] for t, values in grouped.items() if len(values) == 1}
