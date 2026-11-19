"""Parse public site pages, including embedded JSON. Never request Elite exports."""
import calendar
import json
import re
from datetime import datetime, timedelta
from urllib.parse import urljoin, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .fields import FINVIZ_FIELDS, missing, number

BASE = 'https://finviz.com'
NY = ZoneInfo('America/New_York')


def screen_page(html):
    soup = BeautifulSoup(html, 'html.parser')
    for script in soup.select('script[type="application/json"]'):
        try:
            value = json.loads(script.string or script.get_text())
        except (ValueError, TypeError):
            continue
        if isinstance(value, dict) and 'data' in value and 'screenerType' in value:
            data = value['data']
            rows = []
            for item in data.get('rows', []):
                raw = {**item.get('text', {}), **item.get('numbers', {})}
                row = {dst: raw[src] for src, dst in FINVIZ_FIELDS.items()
                       if src in raw and not missing(raw[src])}
                if number(row.get('Average Volume')) is not None:
                    row['Average Volume'] /= 1000
                rows.append(row)
            return rows, int(data['totalCount']), int(data.get('firstRow', 0)), int(data.get('pageSize', 20))
    # Legacy HTML layout supported for existing site/fixture variants.
    table = soup.select_one('table.screener_table, table.styled-table-new')
    if table:
        trs = table.find_all('tr')
        headers = [c.get_text(' ', strip=True) for c in trs[0].find_all(['td', 'th'])]
        rows = []
        for tr in trs[1:]:
            cells = tr.find_all('td', recursive=False)
            if len(cells) == len(headers):
                row = dict(zip(headers, [c.get_text(' ', strip=True) for c in cells]))
                if row.get('Ticker'):
                    rows.append(row)
        if rows:
            match = re.search(r'(?:Total:|/\s*)([\d,]+)\s*(?:Total)?', soup.get_text(' ', strip=True))
            if not match:
                raise ValueError('Legacy total count missing; refusing to claim complete universe')
            return rows, int(match[1].replace(',', '')), None, len(rows)
    raise ValueError('No screener rows found; page may be blocked or changed')


QUOTE_LABELS = {
    'Market Cap': 'Market Cap', 'Enterprise Value': 'Enterprise Value', 'Sales': 'Sales',
    'EPS (ttm)': 'EPS (ttm)', 'EPS next Q': 'EPS Next Q', 'EPS this Y': 'EPS Growth This Year',
    'EPS Q/Q': 'EPS Growth Quarter Over Quarter', 'Sales Q/Q': 'Sales Growth Quarter Over Quarter',
    'Shs Float': 'Shares Float', 'Shs Outstand': 'Shares Outstanding',
    'Insider Own': 'Insider Ownership', 'Insider Trans': 'Insider Transactions',
    'Inst Own': 'Institutional Ownership', 'Inst Trans': 'Institutional Transactions',
    'Short Float': 'Short Float', 'Short Ratio': 'Short Ratio', 'Short Interest': 'Short Interest',
    'Quick Ratio': 'Quick Ratio', 'Current Ratio': 'Current Ratio', 'Debt/Eq': 'Total Debt/Equity',
    'LT Debt/Eq': 'LT Debt/Equity', 'Gross Margin': 'Gross Margin', 'Oper. Margin': 'Operating Margin',
    'Profit Margin': 'Profit Margin', 'SMA20': '20-Day Simple Moving Average',
    'SMA50': '50-Day Simple Moving Average', 'SMA200': '200-Day Simple Moving Average',
    'ATR (14)': 'Average True Range', 'RSI (14)': 'Relative Strength Index (14)',
    'Beta': 'Beta', 'Rel Volume': 'Relative Volume', 'Avg Volume': 'Average Volume',
    'Volume': 'Volume', 'Perf Week': 'Performance (Week)', 'Perf Month': 'Performance (Month)',
    'Perf Quarter': 'Performance (Quarter)', 'Perf Half Y': 'Performance (Half Year)',
    'Perf YTD': 'Performance (YTD)', 'Perf Year': 'Performance (Year)',
    'Perf 3Y': 'Performance (3 Years)', 'Perf 5Y': 'Performance (5 Years)',
    'Recom': 'Analyst Recom', 'Prev Close': 'Prev Close', 'Price': 'Price', 'Change %': 'Change',
    'P/E': 'P/E', 'Forward P/E': 'Forward P/E', 'PEG': 'PEG', 'P/S': 'P/S', 'P/B': 'P/B',
    'P/C': 'Price/Cash', 'P/FCF': 'Price/FCF', 'EV/EBITDA': 'EV/EBITDA', 'EV/Sales': 'EV/Sales',
    'ROA': 'Return on Assets', 'ROE': 'Return on Equity', 'ROIC': 'Return on Invested Capital',
    'Cash/sh': 'Cash per Share', 'Target Price': 'Target Price', 'Payout': 'Dividend Payout',
}


def quote_page(html, now, ticker=None):
    soup = BeautifulSoup(html, 'html.parser')
    if ticker:
        heading = soup.select_one('h1')
        if not heading or heading.get_text(' ', strip=True) != ticker:
            raise ValueError('Quote ticker mismatch')
    values = {}
    for tr in soup.select('.snapshot-table2 tr'):
        cells = tr.find_all('td', recursive=False)
        for i in range(0, len(cells) - 1, 2):
            label, text = [c.get_text(' ', strip=True) for c in cells[i:i + 2]]
            dst = QUOTE_LABELS.get(label)
            val = number(text)
            if dst and val is not None:
                if dst in {'Market Cap', 'Enterprise Value', 'Sales', 'Shares Float',
                           'Shares Outstanding', 'Short Interest'}:
                    val /= 1e6
                elif dst == 'Average Volume':
                    val /= 1000
                values[dst] = val
            if label in ('EPS/Sales Surpr.', 'Volatility', 'EPS past 3/5Y',
                         'Sales past 3/5Y', 'Dividend Gr. 3/5Y'):
                parts = text.split()
                pair = {'EPS/Sales Surpr.': ('EPS Surprise', 'Revenue Surprise'),
                        'Volatility': ('Volatility (Week)', 'Volatility (Month)'),
                        'EPS past 3/5Y': ('EPS Growth Past 3 Years', 'EPS Growth Past 5 Years'),
                        'Sales past 3/5Y': ('Sales Growth Past 3 Years', 'Sales Growth Past 5 Years'),
                        'Dividend Gr. 3/5Y': ('Dividend Growth 3 Years', 'Dividend Growth 5 Years')}[label]
                for key, part in zip(pair, parts):
                    if number(part) is not None:
                        values[key] = number(part)
            if label in ('52W High', '52W Low'):
                percentages = re.findall(r'[-+]?\d+(?:\.\d+)?%', text)
                if percentages:
                    values['52-Week High' if label == '52W High' else '52-Week Low'] = number(percentages[-1])
    stories, previous_date = [], None
    for tr in soup.select('#news-table tr'):
        a = tr.select_one('a.tab-link-news, a[href]')
        td = tr.find('td')
        if not a or not td:
            continue
        stamp = td.get_text(' ', strip=True)
        parts = stamp.split()
        if len(parts) == 2:
            day, clock = parts
            if day == 'Today':
                previous_date = now.astimezone(NY).date()
            else:
                try:
                    previous_date = datetime.strptime(day, '%b-%d-%y').date()
                except ValueError:
                    previous_date = None
        elif len(parts) == 1:
            clock = parts[0]
        else:
            continue
        if previous_date is None:
            continue
        try:
            tm = datetime.strptime(clock, '%I:%M%p').time()
            published = datetime.combine(previous_date, tm, NY)
        except ValueError:
            continue
        url = urljoin(BASE, a.get('href', ''))
        if urlsplit(url).scheme not in ('http', 'https'):
            continue
        title = a.get_text(' ', strip=True)
        if title:
            stories.append({'title': title, 'url': url, 'published_at': published.isoformat(),
                            'source': 'Finviz'})
    if not values:
        raise ValueError('Quote snapshot missing; page may be blocked or changed')
    return values, stories


def bucket_news(stories, now, weeks=4, per_week=2):
    selected, seen_urls, seen_titles = {}, set(), set()
    parsed = []
    for story in stories:
        try:
            stamp = datetime.fromisoformat(story['published_at'].replace('Z', '+00:00'))
            if stamp.tzinfo is None:
                continue
        except (ValueError, KeyError, TypeError):
            continue
        if stamp > now:
            continue
        age = (now.astimezone(NY).date() - stamp.astimezone(NY).date()).days
        # Preserve legacy 0..7, 8..14, 15..21, 22..28 calendar-day buckets.
        week = max(1, (age + 6) // 7)
        if 0 <= age <= 28 and week <= weeks:
            parsed.append((stamp, week, story))
    for _, week, story in sorted(parsed, key=lambda x: x[0], reverse=True):
        title_key = re.sub(r'\W+', '', story['title']).lower()
        u = urlsplit(story['url'])
        url_key = urlunsplit((u.scheme, u.netloc, u.path, '', ''))
        if title_key in seen_titles or url_key in seen_urls:
            continue
        bucket = selected.setdefault(week, [])
        if len(bucket) < per_week:
            bucket.append(story)
            seen_titles.add(title_key)
            seen_urls.add(url_key)
    return {f'News {w}w {i} {part}': story[key]
            for w, stories in selected.items() for i, story in enumerate(stories, 1)
            for part, key in [('Title', 'title'), ('URL', 'url'), ('Published At', 'published_at')]}


def dilution_page(html, ticker):
    soup = BeautifulSoup(html, 'html.parser')
    script = soup.select_one('script#route-init-data')
    if not script:
        raise ValueError('Structured dilution data unavailable')
    data = json.loads(script.string or script.get_text())
    if data.get('ticker') != ticker or not isinstance(data.get('company'), dict):
        raise ValueError('Dilution ticker/schema mismatch')
    return data


def dilution_values(data):
    company, cards = data.get('company', {}), data.get('cards', {})
    cash, badges = company.get('cash') or {}, data.get('badges') or {}
    overall = badges.get('overall') or {}
    result = {'Dilution Risk': overall.get('label'), 'Dilution Risk Score': overall.get('score'),
              'Dilution Data As Of': data.get('as_of'), 'Dilution Generated At': data.get('generated_at'),
              'Dilution Source URL': f"{BASE}/stock?t={data['ticker']}&ty=di",
              'Baby Shelf Restricted': company.get('is_baby_shelf_restricted'),
              'Reported Cash': cash.get('latest_reported_cash_usd'),
              'Cash Period End': cash.get('latest_period_end'),
              'Estimated Current Cash': cash.get('current_cash_est_usd'),
              'Cash Runway Months': cash.get('months_of_cash'),
              'Quarterly Operating Cash Flow': cash.get('op_cf_quarterly_usd'),
              'Capital Raised Since Cash Report': cash.get('capital_raised_since_usd')}
    for kind, prefix in [('shelf', 'Shelf'), ('atm', 'ATM'), ('equity_line', 'Equity Line'),
                         ('warrant', 'Warrant'), ('convertible', 'Convertible'), ('s1_offering', 'Offering')]:
        if kind not in cards:
            continue
        items = cards[kind]
        if not isinstance(items, list):
            continue
        result[prefix + ' Count'] = len(items)
        statuses = sorted({str(c.get(kind + '_status')) for c in items if c.get(kind + '_status')})
        if statuses:
            result[prefix + ' Status'] = '; '.join(statuses)
        dates = [c['last_update_date'] for c in items if c.get('last_update_date')]
        if dates:
            result[prefix + ' Latest Update'] = max(dates)
        for source_key, field in {'shelf': [('effect_date', 'Shelf Effective Date'),
                                           ('expiration_date', 'Shelf Expiration Date')],
                                  's1_offering': [('filing_date', 'Offering Filing Date')]}.get(kind, []):
            dates = [c[source_key] for c in items if c.get(source_key)]
            if dates:
                result[field] = max(dates)
        sums = {'shelf': [('total_shelf_capacity', 'Shelf Capacity'),
                          ('current_raisable_amount', 'Shelf Raisable Amount')],
                'atm': [('remaining_capacity', 'ATM Remaining Capacity'), ('sales_total_usd', 'ATM Sales Total')],
                'equity_line': [('remaining_capacity', 'Equity Line Remaining Capacity')],
                'warrant': [('remaining_outstanding', 'Warrants Outstanding')],
                's1_offering': [('final_deal_size', 'Offering Final Deal Size'),
                                ('final_shares_offered', 'Offering Shares Offered')]}.get(kind, [])
        for src, dst in sums:
            vals = [number(c.get(src)) for c in items]
            if items and all(v is not None for v in vals):
                result[dst] = sum(vals)
    # Preserve source cards, dates and filing links, without requesting SEC.
    result['Financing Events JSON'] = json.dumps(cards, separators=(',', ':'))
    history = company.get('os_chart') or company.get('share_history') or company.get('shares_history') or {}
    result['Share History JSON'] = json.dumps(history, separators=(',', ':'))
    # Do not mix quarterly share bases or infer issuance from offered shares.
    result['Share History Basis'] = 'SOURCE_HISTORY_ONLY; PERIOD_CHANGES_UNAVAILABLE'
    # Compare complete quarter dates on the same published source basis. Do
    # not use an undated latest count or future quarter as a historical anchor.
    try:
        asof = datetime.fromisoformat(data['as_of']).date()
        bars = [b for b in history.get('bars', []) if b.get('quarter_end') and
                datetime.fromisoformat(b['quarter_end']).date() <= asof and
                b.get('source_date') and datetime.fromisoformat(b['source_date']).date() <= asof and
                number(b.get('shares')) is not None and not b.get('carried')]
        bars.sort(key=lambda b: b['quarter_end'])
        if bars:
            last = bars[-1]
            last_day = datetime.fromisoformat(last['quarter_end']).date()
            for months in (3, 6, 12):
                total_months = last_day.year * 12 + last_day.month - 1 - months
                year, month = divmod(total_months, 12)
                month += 1
                target = last_day.replace(year=year, month=month,
                                          day=min(last_day.day, calendar.monthrange(year, month)[1]))
                previous = [b for b in bars if abs((datetime.fromisoformat(b['quarter_end']).date() - target).days) <= 3
                            and bool(b.get('split_adjusted')) == bool(last.get('split_adjusted'))]
                if len(previous) == 1 and number(previous[0]['shares']) > 0:
                    result[f'Shares Outstanding Change {months} Months'] = 100 * (last['shares'] / previous[0]['shares'] - 1)
                    result['Share History Basis'] = ('SOURCE_QUARTERLY_SHARE_COUNT; SPLITS_MAY_AFFECT_UNADJUSTED_CHANGES; '
                                                     'PERIOD_END=' + last['quarter_end'])
    except (ValueError, TypeError, KeyError):
        pass
    return result
