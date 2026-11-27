"""Market briefings and numerical context; no AI, general news or paid requests."""
import calendar
import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
from statistics import median
from urllib.parse import quote
from zoneinfo import ZoneInfo

SECTOR_URL = 'https://finviz.com/groups.ashx?g=sector&v=140'
INDUSTRY_URL = 'https://finviz.com/groups.ashx?g=industry&v=140'
HOME_URL = 'https://finviz.com/'
BRIEFINGS = [
    ('Daily', 'Schwab', 'https://www.schwab.com/learn/story/stock-market-update-open'),
    ('Weekly', 'T. Rowe Price', 'https://www.troweprice.com/personal-investing/resources/insights/global-markets-weekly-update.html'),
    ('Monthly', 'J.P. Morgan', 'https://am.jpmorgan.com/gb/en/asset-management/institutional/insights/market-insights/market-updates/monthly-market-review/'),
]
DAILY_BACKUP = 'https://www.briefing.com/stock-market-update/'
ASSETS = [
    ('Market Performance', 'QQQ', 'Nasdaq 100 proxy'),
    ('Market Performance', 'SPY', 'S&P 500 proxy'),
    ('Market Performance', 'IWM', 'Russell 2000 proxy'),
    *[('Major Companies', t, t) for t in ('NVDA', 'MSFT', 'AAPL', 'AMZN', 'GOOGL', 'META', 'TSLA', 'AVGO')],
    ('Risk Conditions', '^VIX', 'Volatility index'),
    ('Risk Conditions', '^TNX', '10 year Treasury yield'),
    ('Risk Conditions', 'DX-Y.NYB', 'US dollar index'),
    ('Risk Conditions', 'CL=F', 'WTI oil futures'),
    ('Risk Conditions', 'GC=F', 'Gold futures'),
]
COLUMNS = ['Category', 'Period', 'Item', 'Value', 'Source', 'URL', 'Observed At', 'Status',
           'Data Date', 'Period Start', 'Period End', 'Unit', 'Rank', 'Sample Size', 'Notes']


def number(value):
    try:
        n = float(str(value).replace(',', '').replace('%', '').replace('−', '-'))
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None


def row(category, period, item, value=None, source='', url='', observed='', status='OK', **extra):
    return dict(zip(COLUMNS[:8], (category, period, item, value, source, url, observed, status)), **extra)


class Page(HTMLParser):
    """Extract visible text, paragraphs, dates and nested HTML tables."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.stack, self.cells = [], [], []
        self.blocks, self.block, self.text, self.meta = [], None, [], {}
        self.hidden = 0
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style', 'nav', 'footer', 'aside', 'form'):
            self.hidden += 1
        if tag == 'meta':
            self.meta[a.get('property', a.get('name', '')).lower()] = a.get('content', '')
        if self.hidden:
            return
        if tag == 'table': self.stack.append([])
        elif tag in ('tr', 'thead') and self.stack:
            if not self.stack[-1]: self.stack[-1].append([])
            elif tag == 'tr': self.stack[-1].append([])
        elif tag in ('td', 'th') and self.stack:
            if not self.stack[-1]: self.stack[-1].append([])
            self.cells.append([])
        if tag in ('h1', 'h2', 'h3', 'p', 'li'):
            if self.block: self.blocks.append(self.block)
            self.block = [tag, []]
    def handle_data(self, data):
        if self.hidden: return
        self.text.append(data)
        if self.cells: self.cells[-1].append(data)
        if self.block: self.block[1].append(data)
    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'nav', 'footer', 'aside', 'form'):
            self.hidden = max(0, self.hidden - 1)
            return
        if self.hidden: return
        if tag in ('td', 'th') and self.cells and self.stack:
            self.stack[-1][-1].append(' '.join(' '.join(self.cells.pop()).split()))
        elif tag == 'table' and self.stack:
            self.tables.append(self.stack.pop())
        if tag in ('h1', 'h2', 'h3', 'p', 'li') and self.block and self.block[0] == tag:
            self.blocks.append(self.block); self.block = None
    def content(self):
        return ' '.join(' '.join(self.text).split())


def group_rows(body, category, url, observed):
    p = Page(); p.feed(body)
    aliases = {'performance (week)': 'perf week', 'performance (month)': 'perf month', 'change': 'change %'}
    result = []
    for table in p.tables:
        headers = None
        for cells in table:
            labels = [aliases.get(s.lower(), s.lower()) for s in cells]
            if all(k in labels for k in ('name', 'perf week', 'perf month', 'change %')):
                headers = {s: i for i, s in enumerate(labels)}; continue
            if not headers or len(cells) <= max(headers.values()): continue
            name = cells[headers['name']]
            for period, key in (('Daily', 'change %'), ('Weekly', 'perf week'), ('Monthly', 'perf month')):
                value = number(cells[headers[key]])
                result.append(row(category, period, name, value, 'Finviz Groups', url, observed,
                    'OK' if value is not None else 'VALUE_UNAVAILABLE', Unit='%', Notes='Finviz defined period; quote delay applies.'))
            for key in ('volume', 'avg volume', 'rel volume'):
                if key in headers:
                    result.append(row(category + ' Activity', 'Snapshot', name + ' ' + key, cells[headers[key]],
                        'Finviz Groups', url, observed, Notes='Provider units retained; relative volume is activity, not fund flows.'))
        if result: break
    if not result: raise ValueError('Performance table not recognized')
    for period in ('Daily', 'Weekly', 'Monthly'):
        ranked = sorted([r for r in result if r['Period'] == period and r['Value'] is not None], key=lambda r: r['Value'], reverse=True)
        for rank, r in enumerate(ranked, 1): r['Rank'] = rank
    return result


def breadth_rows(body, observed):
    p = Page(); p.feed(body); text = p.content()
    n = r'([\d,.]+)'
    result = []
    specs = [
        ('Stocks advancing', r'Advancing\s*' + n + r'%\s*\(' + n + r'\)', '%', 1),
        ('Stocks declining', r'Declining\s*\(' + n + r'\)\s*' + n + '%', '%', 2),
        ('New yearly highs', r'New High\s*' + n + r'%\s*\(' + n + r'\)', 'stocks', 2),
        ('New yearly lows', r'New Low\s*\(' + n + r'\)\s*' + n + '%', 'stocks', 1),
        ('Stocks above 50 day average', r'Above\s*' + n + r'%\s*\(' + n + r'\)\s*SMA50', '%', 1),
        ('Stocks above 200 day average', r'Above\s*' + n + r'%\s*\(' + n + r'\)\s*SMA200', '%', 1),
    ]
    for name, pattern, unit, index in specs:
        m = re.search(pattern, text, re.I)
        result.append(row('Market Participation', 'Snapshot', name, number(m.group(index)) if m else None,
            'Finviz Homepage', HOME_URL, observed, 'OK' if m else 'FORMAT_UNRECOGNIZED', Unit=unit,
            Notes='Finviz market universe; captured snapshot, not historical weekly or monthly breadth.'))
    # Preserve absolute advancer/decliner counts too.
    for name, pattern, index in [('Advancing stock count', specs[0][1], 2), ('Declining stock count', specs[1][1], 1)]:
        m = re.search(pattern, text, re.I)
        result.append(row('Market Participation', 'Snapshot', name, number(m.group(index)) if m else None,
            'Finviz Homepage', HOME_URL, observed, 'OK' if m else 'FORMAT_UNRECOGNIZED', Unit='stocks'))
    return result


def publication_date(body, page, now):
    candidates = [page.meta.get(k, '') for k in ('article:published_time', 'date', 'pubdate', 'datepublished')]
    candidates += re.findall(r'"datePublished"\s*:\s*"([^"]+)"', body)
    text = page.content()
    candidates += re.findall(r'(?:Published(?:\s+as\s+of)?\s*:?\s*)([A-Z][a-z]+\s+\d{1,2},\s+20\d{2})', text)
    candidates += re.findall(r'\b([A-Z][a-z]+\s+\d{1,2},\s+20\d{2})\b', text[:2500])
    candidates += re.findall(r'Published:\s*(\d{2}-\d{2}-20\d{2})', text)
    candidates += re.findall(r'Last Updated:\s*(\d{2}-[A-Za-z]{3}-\d{2})', text)
    for s in candidates:
        try:
            stamp = datetime.fromisoformat(s.replace('Z', '+00:00'))
        except ValueError:
            stamp = None
            for fmt in ('%B %d, %Y', '%b %d, %Y', '%d-%m-%Y', '%d-%b-%y'):
                try: stamp = datetime.strptime(s, fmt); break
                except ValueError: pass
        if stamp:
            day = stamp.date()
            if day <= now.date(): return day.isoformat(), 'DAY'
    # Some weekly publishers give only month and year; never invent a day.
    m = re.search(r'\b(' + '|'.join(calendar.month_name[1:]) + r')\s+(20\d{2})\b', text[:1600])
    if m:
        month = list(calendar.month_name).index(m.group(1))
        return f'{m.group(2)}-{month:02d}', 'MONTH'
    return '', 'UNKNOWN'


def briefing_rows(body, period, publisher, url, observed, now):
    p = Page(); p.feed(body)
    date, precision = publication_date(body, p, now)
    content, active, heading = [], False, 'Overview'
    for tag, parts in p.blocks:
        text = ' '.join(' '.join(parts).split())
        if tag == 'h1': active = True; continue
        if not active: continue
        if re.search(r'^(Important (?:information|disclosures)|About the Author|Disclosures?|Related (?:articles|topics)|Investing involves risk)', text, re.I): break
        if tag in ('h2', 'h3'): heading = text; continue
        if len(text) < 90 or re.search(r'^(Past performance|Source of data|The Market Insights programme|This (?:material|document) is)', text, re.I): continue
        if text not in [t for _, t in content]: content.append((heading, text))
        if sum(len(t) for _, t in content) >= 6000: break
    if not content: raise ValueError('Written market briefing not recognized')
    status = 'DATE_UNKNOWN' if not date else 'DATE_PARTIAL' if precision == 'MONTH' else 'OK'
    if precision == 'DAY':
        age = (now.date() - datetime.fromisoformat(date).date()).days
        if age > {'Daily': 4, 'Weekly': 14, 'Monthly': 70}[period]: status = 'STALE'
    elif precision == 'MONTH':
        age = (now.year - int(date[:4])) * 12 + now.month - int(date[5:])
        if age > (2 if period == 'Monthly' else 0): status = 'STALE'
    return [row('Market Briefing', period, heading, text[:1800], publisher, url, observed, status,
        **{'Data Date': date, 'Notes': "Publisher's reporting period, not a rolling news window. Selected source paragraphs; no AI or inferred sympathy stock picks."})
        for heading, text in content[:8]]


def asset_rows(body, category, symbol, label, url, observed, cutoff):
    data = json.loads(body)
    result = data.get('chart', {}).get('result')
    if not result: raise ValueError('Price history unavailable')
    r = result[0]; q = r.get('indicators', {}).get('quote', [{}])[0]
    stamps, closes, volumes = r.get('timestamp', []), q.get('close', []), q.get('volume', [])
    # Completed daily sessions only. An intraday run uses the previous completed day.
    by_day = {}
    for i, stamp in enumerate(stamps):
        close = number(closes[i]) if i < len(closes) else None
        if close is None or close <= 0: continue
        dt = datetime.fromtimestamp(stamp, timezone.utc)
        if dt > cutoff: continue
        # Futures daily sessions differ from US equities. Conservatively omit
        # the cutoff date's futures bar rather than treating it as complete.
        if '=F' in symbol and dt.date() >= cutoff.date(): continue
        end = dt.astimezone(ZoneInfo('America/New_York')).replace(hour=16, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        meta = r.get('meta', {}).get('currentTradingPeriod', {}).get('regular', {})
        if meta.get('start') and datetime.fromtimestamp(meta['start'], timezone.utc).date() == dt.date():
            end = datetime.fromtimestamp(meta['end'], timezone.utc)
        if end > cutoff: continue
        day = dt.astimezone(ZoneInfo('America/New_York')).date().isoformat()
        by_day[day] = (day, close, number(volumes[i]) if i < len(volumes) else None)
    bars = [by_day[k] for k in sorted(by_day)]
    if not bars: raise ValueError('No completed daily prices before run cutoff')
    day, price, volume = bars[-1]
    status = 'STALE' if (cutoff.date() - datetime.fromisoformat(day).date()).days > 4 else 'OK'
    unit = 'yield %' if symbol == '^TNX' else 'index points' if symbol in ('^VIX', 'DX-Y.NYB') else 'USD'
    rows = [row(category, 'Snapshot', label + ' level', price, 'Yahoo daily history', url, observed, status,
        **{'Data Date': day, 'Unit': unit, 'Notes': symbol + '; completed daily price. Futures use provider continuous contract; rolls can affect returns.' if '=F' in symbol else symbol + '; completed daily price.'})]
    for period, sessions in (('Daily', 1), ('Weekly', 5), ('Monthly', 21)):
        baseline = bars[-sessions-1] if len(bars) > sessions else None
        value = (price / baseline[1] - 1) * 100 if baseline else None
        unit = '%'
        if symbol == '^TNX':
            value = (price - baseline[1]) * 100 if baseline else None; unit = 'basis points'
        rows.append(row(category, period, label + ' change', value, 'Yahoo daily history', url, observed,
            status if baseline else 'INSUFFICIENT_HISTORY', **{'Data Date': day, 'Period Start': baseline[0] if baseline else None,
            'Period End': day, 'Unit': unit, 'Notes': f'{sessions} trading session change; raw closes, excludes dividends.'}))
    if category in ('Major Companies', 'Market Performance'):
        prior = [b[2] for b in bars[-21:-1] if b[2] is not None]
        rel = volume / (sum(prior) / 20) if len(prior) == 20 and sum(prior) > 0 and volume is not None else None
        rows += [row(category, 'Snapshot', label + ' volume', volume, 'Yahoo daily history', url, observed, status, **{'Data Date': day, 'Unit': 'shares'}),
                 row(category, 'Snapshot', label + ' volume versus 20 session average', rel, 'Yahoo daily history', url, observed,
                     status if rel is not None else 'INSUFFICIENT_HISTORY', **{'Data Date': day, 'Unit': 'times', 'Notes': 'Latest completed session volume divided by preceding 20 session average.'})]
    return rows


def small_stock_rows(broad):
    """Descriptive statistics for collected stocks, never claimed as market wide."""
    from .model import cap_group
    output = []
    for group in ('micro', 'small', 'mid'):
        sample = [r for r in broad if cap_group(r.get('market_cap_basic')) == group]
        for period, field in (('Daily', 'change'), ('Weekly', 'Perf.W'), ('Monthly', 'Perf.1M')):
            values = [number(r.get(field)) for r in sample]; values = [v for v in values if v is not None]
            metrics = [('Median return', median(values) if values else None, '%'),
                       ('Stocks rising', 100 * sum(v > 0 for v in values) / len(values) if values else None, '%'),
                       ('Stocks gaining over 5%', sum(v > 5 for v in values) if values else None, 'stocks'),
                       ('Stocks losing over 5%', sum(v < -5 for v in values) if values else None, 'stocks')]
            for name, value, unit in metrics:
                output.append(row('Collected Small Stock Conditions', period, group.title() + ' ' + name, value,
                    'TradingView collected universe', 'https://scanner.tradingview.com/america/scan',
                    max((r.get('_observed_at', '') for r in sample), default=''), 'OK' if values else 'NO_DATA',
                    **{'Sample Size': len(values), 'Unit': unit,
                       'Notes': 'Collected sample only; discovery can be alphabetically capped and membership can change. TradingView period definitions.'}))
    unusual = sorted((r for r in broad if (number(r.get('relative_volume_10d_calc')) or 0) >= 2),
                     key=lambda r: number(r.get('relative_volume_10d_calc')), reverse=True)[:15]
    for rank, stock in enumerate(unusual, 1):
        output.append(row('Collected Unusual Volume', 'Snapshot', stock.get('name', stock.get('_symbol', 'Unknown')),
            number(stock.get('relative_volume_10d_calc')), 'TradingView collected universe',
            'https://scanner.tradingview.com/america/scan', stock.get('_observed_at', ''),
            **{'Unit': 'times', 'Rank': rank, 'Notes': 'TradingView 10 day relative volume; collected sample only. Daily change: ' + str(stock.get('change')) + '%'}))
    return output


def collect(client, cutoff=None):
    now = cutoff or datetime.now(timezone.utc)
    rows, errors = [], []
    deadline = time.monotonic() + 150
    def request(source, url):
        if time.monotonic() >= deadline: raise ValueError('Market report time budget reached')
        return client.get(source, url)
    def failure(category, period, item, publisher, url, exc):
        errors.append({'source': publisher, 'error': str(exc)[:180]})
        rows.append(row(category, period, item, source=publisher, url=url, observed=now.isoformat(), status='SOURCE_UNAVAILABLE', Notes=str(exc)[:180]))
    for category, url in (('Sector Performance', SECTOR_URL), ('Industry Performance', INDUSTRY_URL)):
        try:
            body, observed = request('Finviz', url)
            rows.extend(group_rows(body, category, url, observed))
        except Exception as exc: failure(category, 'Snapshot', 'Performance table', 'Finviz Groups', url, exc)
    try:
        body, observed = request('Finviz', HOME_URL)
        breadth = breadth_rows(body, observed); rows.extend(breadth)
        if any(r['Status'] != 'OK' for r in breadth): errors.append({'source': 'Finviz Homepage', 'error': 'Some breadth fields unavailable'})
    except Exception as exc: failure('Market Participation', 'Snapshot', 'Market breadth', 'Finviz Homepage', HOME_URL, exc)
    for period, publisher, url in BRIEFINGS:
        try:
            body, observed = request(publisher, url)
            items = briefing_rows(body, period, publisher, url, observed, now)
            rows.extend(items)
            if any(r['Status'] != 'OK' for r in items): errors.append({'source': publisher, 'error': 'Briefing date is stale, partial or unavailable'})
            if period != 'Daily' or items[0]['Status'] == 'OK': continue
        except Exception as exc:
            failure('Market Briefing', period, 'Written briefing', publisher, url, exc)
        if period == 'Daily':
            try:
                body, observed = request('Briefing', DAILY_BACKUP)
                items = briefing_rows(body, period, 'Briefing', DAILY_BACKUP, observed, now); rows.extend(items)
                if any(r['Status'] != 'OK' for r in items): errors.append({'source': 'Briefing', 'error': 'Backup date is stale, partial or unavailable'})
            except Exception as exc: failure('Market Briefing', period, 'Backup briefing', 'Briefing', DAILY_BACKUP, exc)
    def asset(spec):
        category, symbol, label = spec
        url = 'https://query1.finance.yahoo.com/v8/finance/chart/' + quote(symbol, safe='') + '?range=6mo&interval=1d&includePrePost=false'
        try:
            body, observed = request('Yahoo', url)
            return asset_rows(body, category, symbol, label, url, observed, now), None
        except Exception as exc:
            return [row(category, 'Snapshot', label, source='Yahoo daily history', url=url, observed=now.isoformat(), status='SOURCE_UNAVAILABLE', Notes=str(exc)[:180])], {'source': symbol, 'error': str(exc)[:180]}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for items, error in pool.map(asset, ASSETS):
            rows.extend(items)
            if error: errors.append(error)
    return rows, errors
