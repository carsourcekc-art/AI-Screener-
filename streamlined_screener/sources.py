"""Bulk first, no per-ticker Finviz pages and no legacy collector imports."""
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

from .http import SourceError, utcnow
from .model import TV_COLUMNS, number


def tradingview_page(client, config, offset, count):
    # Broad discovery never applies performance or volume filters from another provider.
    payload = {'filter': [
        {'left': 'exchange', 'operation': 'in_range', 'right': ['NASDAQ', 'NYSE']},
        {'left': 'type', 'operation': 'equal', 'right': 'stock'},
        {'left': 'country', 'operation': 'equal', 'right': 'United States'},
        {'left': 'market_cap_basic', 'operation': 'in_range', 'right': [0, 10_000_000_000]}],
        'columns': TV_COLUMNS, 'range': [offset, offset + count],
        'sort': {'sortBy': 'name', 'sortOrder': 'asc'}}
    text, observed = client.get('TradingView', 'https://scanner.tradingview.com/america/scan', payload)
    data = json.loads(text)
    if not isinstance(data.get('data'), list) or not isinstance(data.get('totalCount'), int):
        raise SourceError('TradingView response schema changed; raw response saved')
    return data, observed


def tradingview_symbols(client, symbols):
    text, observed = client.get('TradingView', 'https://scanner.tradingview.com/america/scan',
        {'symbols': {'tickers': symbols}, 'columns': TV_COLUMNS, 'range': [0, len(symbols)]})
    data = json.loads(text)
    if not isinstance(data.get('data'), list):
        raise SourceError('TradingView symbol response schema changed')
    return data['data'], observed


def finviz_page(client, config, offset=0):
    params = {'v': '152', 'f': config['finviz_filters'], 'ft': '3',
              'o': 'perf1w', 'r': str(offset + 1), 'c': config['finviz_columns']}
    text, observed = client.get('Finviz', 'https://finviz.com/screener/stocks?' + urllib.parse.urlencode(params))
    for script in re.findall(r'<script\b[^>]*type=[\"\']application/json[\"\'][^>]*>(.*?)</script>', text, re.S | re.I):
        try:
            parsed = json.loads(script)
        except ValueError:
            continue
        if isinstance(parsed, dict) and 'screenerType' in parsed:
            data = parsed.get('data', {})
            if isinstance(data.get('rows'), list) and isinstance(data.get('totalCount'), int):
                return data, observed
    client.fail('Finviz', 'Screener JSON missing or challenge returned', immediate=True)
    raise SourceError('Finviz screener JSON missing; raw page saved; stopped')


def yahoo_chart(client, ticker):
    symbol = urllib.parse.quote(ticker.replace('.', '-'), safe='')
    text, observed = client.get('Yahoo', 'https://query1.finance.yahoo.com/v8/finance/chart/' + symbol +
                                '?range=5d&interval=5m&includePrePost=true&events=div%2Csplits')
    return json.loads(text), observed


def yahoo_news(client, ticker):
    url = 'https://feeds.finance.yahoo.com/rss/2.0/headline?' + urllib.parse.urlencode({'s': ticker, 'region': 'US', 'lang': 'en-US'})
    text, observed = client.get('Yahoo News', url)
    root = ET.fromstring(text)
    if root.tag != 'rss' or root.find('channel') is None:
        raise SourceError('Yahoo RSS schema unavailable')
    stories = []
    for item in root.findall('./channel/item'):
        title, url, pub = item.findtext('title'), item.findtext('link'), item.findtext('pubDate')
        try:
            stamp = parsedate_to_datetime(pub)
            if stamp.tzinfo is None:
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        if title and url and url.startswith(('https://', 'http://')):
            stories.append({'title': title, 'url': url, 'published_at': stamp.astimezone(timezone.utc).isoformat()})
    return stories, observed


def news_columns(stories, cutoff):
    result, seen, buckets = {}, set(), {i: [] for i in range(1, 5)}
    for story in sorted(stories, key=lambda s: s['published_at'], reverse=True):
        try:
            stamp = datetime.fromisoformat(story['published_at'])
            age = (cutoff - stamp).total_seconds() / 86400
        except (ValueError, TypeError):
            continue
        if age < 0 or age > 28 or story['url'] in seen:
            continue
        seen.add(story['url'])
        week = 1 if age <= 7 else 2 if age <= 14 else 3 if age <= 21 else 4
        if len(buckets[week]) < 2:
            buckets[week].append(story)
    for week, items in buckets.items():
        for i, story in enumerate(items, 1):
            prefix = f'News Week {week} Item {i} '
            result.update({prefix + 'Title': story['title'], prefix + 'URL': story['url'], prefix + 'Date': story['published_at']})
    return result


def alpaca_symbol(ticker):
    # Finviz uses HEI-A; Alpaca requires HEI.A. Do not guess other suffix types.
    return re.sub(r'^([A-Z0-9]+)-([A-Z])$', r'\1.\2', ticker.strip().upper())


def alpaca_pages(client, tickers, key, secret, cutoff, timeframe='1Day', start=None):
    end = min(cutoff, datetime.now(timezone.utc) - timedelta(minutes=16))
    aliases = {}
    for ticker in tickers:
        aliases.setdefault(alpaca_symbol(ticker), []).append(ticker)
    pending = list(aliases)
    params = {'feed': 'sip', 'timeframe': timeframe,
              'start': (start or end - timedelta(days=8)).isoformat(), 'end': end.isoformat(),
              'adjustment': 'raw', 'sort': 'asc', 'limit': 10000}
    headers = {'APCA-API-KEY-ID': key, 'APCA-API-SECRET-KEY': secret}
    rows, observed = {}, None
    tokens, pages = set(), 0
    while pending:
        params['symbols'] = ','.join(pending)
        try:
            text, observed = client.get('Alpaca', 'https://data.alpaca.markets/v2/stocks/bars?' + urllib.parse.urlencode(params), headers=headers)
        except SourceError as exc:
            match = re.search(r'invalid\s+symbol\s*:\s*[\"\']?([A-Z0-9./_-]+)', exc.provider_message or '', re.I)
            bad = match.group(1).upper() if match and exc.status_code == 400 else None
            if bad not in pending:
                raise
            for ticker in aliases[bad]:
                client.record_rejected(ticker, bad, exc.provider_message)
            pending.remove(bad)
            # Restart pagination on the reduced batch, without double counting any saved rows.
            rows, tokens, pages = {}, set(), 0
            params.pop('page_token', None)
            continue
        pages += 1
        data = json.loads(text)
        if not isinstance(data.get('bars'), dict):
            raise SourceError('Alpaca bars schema unavailable')
        for symbol, bars in data['bars'].items():
            for ticker in aliases.get(symbol, []):
                rows.setdefault(ticker, []).extend(bars)
        token = data.get('next_page_token')
        if not token:
            return rows, observed
        if token in tokens:
            raise SourceError('Alpaca repeated page token; raw pages retained')
        tokens.add(token)
        params['page_token'] = token
        if pages >= 10:
            raise SourceError('Alpaca pagination incomplete; raw pages retained')
    return {}, observed or utcnow()


def trade_count(bars, target_day):
    matches = []
    for bar in bars:
        try:
            # Daily SIP timestamps represent the New York session's date.
            day = datetime.fromisoformat(bar['t'].replace('Z', '+00:00')).astimezone(ZoneInfo('America/New_York')).date().isoformat()
        except (ValueError, KeyError, TypeError):
            continue
        n = number(bar.get('n'))
        if day == target_day and n is not None and n >= 0:
            matches.append((bar['t'], int(n)))
    return sorted(matches)[-1][1] if matches else None
