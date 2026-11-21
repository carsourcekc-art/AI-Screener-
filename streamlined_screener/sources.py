"""Bulk first, no per-ticker Finviz pages and no legacy collector imports."""
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

from .http import SourceError
from .model import TV_COLUMNS, number


def tradingview_page(client, config, offset, count):
    # Broad profile from the user's free Finviz URL, before the stricter selection.
    payload = {'filter': [
        {'left': 'exchange', 'operation': 'in_range', 'right': ['NASDAQ', 'NYSE']},
        {'left': 'type', 'operation': 'equal', 'right': 'stock'},
        {'left': 'country', 'operation': 'equal', 'right': 'United States'},
        {'left': 'market_cap_basic', 'operation': 'in_range', 'right': [0, 10_000_000_000]},
        {'left': 'close', 'operation': 'greater', 'right': 2},
        {'left': 'average_volume_90d_calc', 'operation': 'greater', 'right': 100000},
        {'left': 'Perf.1M', 'operation': 'greater', 'right': 0}],
        'columns': TV_COLUMNS, 'range': [offset, offset + count],
        'sort': {'sortBy': 'name', 'sortOrder': 'asc'}}
    text, observed = client.get('TradingView', 'https://scanner.tradingview.com/america/scan', payload)
    data = json.loads(text)
    if not isinstance(data.get('data'), list) or not isinstance(data.get('totalCount'), int):
        raise SourceError('TradingView response schema changed; raw response saved')
    return data, observed


def finviz_page(client, tickers, config):
    params = {'v': '152', 't': ','.join(tickers), 'c': config['finviz_columns']}
    text, observed = client.get('Finviz', 'https://finviz.com/screener/stocks?' + urllib.parse.urlencode(params))
    for script in re.findall(r'<script\b[^>]*type=[\"\']application/json[\"\'][^>]*>(.*?)</script>', text, re.S | re.I):
        try:
            parsed = json.loads(script)
        except ValueError:
            continue
        if isinstance(parsed, dict) and 'screenerType' in parsed:
            rows = parsed.get('data', {}).get('rows')
            if isinstance(rows, list):
                return rows, observed
    client.fail('Finviz', 'Screener JSON missing or challenge returned', immediate=True)
    raise SourceError('Finviz screener JSON missing; raw page saved; stopped')


def yahoo_chart(client, ticker):
    symbol = urllib.parse.quote(ticker.replace('.', '-'), safe='')
    text, observed = client.get('Yahoo', 'https://query1.finance.yahoo.com/v8/finance/chart/' + symbol +
                                '?range=5d&interval=5m&includePrePost=true&events=div%2Csplits')
    return json.loads(text), observed


def yahoo_news(client, ticker):
    url = 'https://feeds.finance.yahoo.com/rss/2.0/headline?' + urllib.parse.urlencode({'s': ticker, 'region': 'US', 'lang': 'en-US'})
    text, observed = client.get('Yahoo', url)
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


def alpaca_pages(client, tickers, key, secret, cutoff):
    end = min(cutoff, datetime.now(timezone.utc) - timedelta(minutes=16))
    params = {'symbols': ','.join(tickers), 'feed': 'sip', 'timeframe': '1Day',
              'start': (end - timedelta(days=8)).isoformat(), 'end': end.isoformat(),
              'adjustment': 'raw', 'sort': 'asc', 'limit': 10000}
    headers = {'APCA-API-KEY-ID': key, 'APCA-API-SECRET-KEY': secret}
    rows, observed = {}, None
    for _ in range(5):
        text, observed = client.get('Alpaca', 'https://data.alpaca.markets/v2/stocks/bars?' + urllib.parse.urlencode(params), headers=headers)
        data = json.loads(text)
        if not isinstance(data.get('bars'), dict):
            raise SourceError('Alpaca bars schema unavailable')
        for ticker, bars in data['bars'].items():
            rows.setdefault(ticker, []).extend(bars)
        token = data.get('next_page_token')
        if not token:
            return rows, observed
        params['page_token'] = token
    raise SourceError('Alpaca pagination incomplete; raw pages retained')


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
