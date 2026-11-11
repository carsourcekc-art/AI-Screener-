"""One bounded Finviz-only quote-page coverage test for 100 saved tickers."""
from __future__ import annotations

import csv
from datetime import datetime, timedelta
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUT = Path('finviz_results')
FIELDS = {
    'After-Hours Volume': ('After Hours Volume', 'After-Hours Volume'),
    'Insider Transactions': ('Insider Trans',),
    'Institutional Transactions': ('Inst Trans',),
    'Institutional Ownership': ('Inst Own',),
    'Trades': ('Trades',),
    'EPS Next Q': ('EPS next Q',),
    'Analyst Recom': ('Recom',),
    'EPS Growth Quarter Over Quarter': ('EPS Q/Q',),
    'Revenue Surprise': ('Revenue Surprise', 'Sales Surprise'),
    'EPS Growth This Year': ('EPS this Y',),
    'EPS Surprise': ('EPS surprise', 'EPS Surprise'),
    'LT Debt/Equity': ('LT Debt/Eq',),
    'Total Debt/Equity': ('Debt/Eq',),
    'Sales Growth Quarter Over Quarter': ('Sales Q/Q',),
    'EV/EBITDA': ('EV/EBITDA',),
    'Current Ratio': ('Current Ratio',),
    'Quick Ratio': ('Quick Ratio',),
    'Gross Margin': ('Gross Margin',),
    'Operating Margin': ('Oper. Margin', 'Operating Margin'),
    'Profit Margin': ('Profit Margin',),
    'Short Ratio': ('Short Ratio',),
    'Insider Ownership': ('Insider Own',),
    'Float %': ('Float %',),
    'Short Float': ('Short Float',),
    'Performance (4 Hours)': ('Perf 4H', 'Perf 4 Hours'),
    '200-Day Simple Moving Average': ('SMA200',),
    '52-Week High': ('52W High',),
    'Performance (Half Year)': ('Perf Half Y',),
    'Performance (YTD)': ('Perf YTD',),
    'Performance (Year)': ('Perf Year',),
}
NEWS_FIELDS = ('News 1w', 'News 2w', 'News 3w', 'News 4w')
MISSING = {'', '-', 'N/A', 'NA', 'NONE'}


class QuoteParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.table = None
        self.depth = 0
        self.cell = None
        self.cells = []
        self.news_rows = []
        self.news_row = None
        self.anchor = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'table':
            if self.table:
                self.depth += 1
            elif 'snapshot-table2' in attrs.get('class', '').split():
                self.table, self.depth = 'snapshot', 1
            elif attrs.get('id') == 'news-table':
                self.table, self.depth = 'news', 1
        if not self.table:
            return
        if self.table == 'news' and tag == 'tr':
            self.news_row = {'cells': [], 'links': []}
        if tag == 'td':
            self.cell = []
        if self.table == 'news' and tag == 'a' and self.news_row is not None:
            self.anchor = {'url': attrs.get('href', ''), 'parts': []}

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
        if self.anchor is not None:
            self.anchor['parts'].append(data)

    def handle_endtag(self, tag):
        if not self.table:
            return
        if tag == 'a' and self.anchor is not None:
            self.anchor['title'] = ' '.join(' '.join(self.anchor.pop('parts')).split())
            if self.news_row is not None:
                self.news_row['links'].append(self.anchor)
            self.anchor = None
        if tag == 'td' and self.cell is not None:
            value = ' '.join(' '.join(self.cell).split())
            if self.table == 'snapshot':
                self.cells.append(value)
            elif self.news_row is not None:
                self.news_row['cells'].append(value)
            self.cell = None
        if tag == 'tr' and self.table == 'news' and self.news_row is not None:
            self.news_rows.append(self.news_row)
            self.news_row = None
        if tag == 'table':
            self.depth -= 1
            if self.depth == 0:
                self.table = None

    def snapshot(self):
        return dict(zip(self.cells[0::2], self.cells[1::2]))


def get_news(rows, now):
    grouped = {field: [] for field in NEWS_FIELDS}
    raw = []
    prev_date = None
    for row in rows:
        cells, links = row['cells'], row['links']
        if not cells or not links:
            continue
        stamp = cells[0].strip()
        pieces = stamp.split()
        if pieces:
            first = pieces[0]
            try:
                if first.lower() == 'today':
                    prev_date = now.date()
                elif first.lower() == 'yesterday':
                    prev_date = now.date() - timedelta(days=1)
                elif re.fullmatch(r'[A-Za-z]{3}-\d{1,2}-\d{2,4}', first):
                    try:
                        prev_date = datetime.strptime(first, '%b-%d-%y').date()
                    except ValueError:
                        prev_date = datetime.strptime(first, '%b-%d-%Y').date()
            except ValueError:
                prev_date = None
        link = next((x for x in links if x['title'] and x['url'].startswith(('http://', 'https://'))), None)
        if not link:
            continue
        age = (now.date() - prev_date).days if prev_date else None
        record = {'date': prev_date.isoformat() if prev_date else '', 'finviz_time': stamp,
                  'headline': link['title'], 'url': link['url'], 'days_old': age}
        raw.append(record)
        if age is not None and 0 <= age < 28:
            grouped[NEWS_FIELDS[age // 7]].append(record)
    return grouped, raw


def write_csv(path, rows, columns):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def main():
    tickers = ROOT.joinpath('tickers.txt').read_text().splitlines()
    if len(tickers) != 100 or len(set(tickers)) != 100 or any(not re.fullmatch(r'[A-Z0-9][A-Z0-9.-]{0,11}', t) for t in tickers):
        raise ValueError('Ticker list must contain exactly 100 unique valid symbols')
    OUT.mkdir(exist_ok=True)
    now = datetime.now(ZoneInfo('America/New_York'))
    results, details, news_details = [], [], []
    blocked = False
    start = time.monotonic()
    for i, ticker in enumerate(tickers):
        status, mapped, news = 'NOT_ATTEMPTED', {}, {field: [] for field in NEWS_FIELDS}
        found_news_table = False
        if not blocked and time.monotonic() - start < 900:
            if i:
                time.sleep(1)
            url = 'https://finviz.com/quote.ashx?' + urlencode({'t': ticker, 'p': 'd'})
            try:
                request = Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; personal market research)', 'Accept': 'text/html'})
                with urlopen(request, timeout=15) as response:
                    body = response.read(4_000_000).decode('utf-8', errors='replace')
                parser = QuoteParser()
                parser.feed(body)
                mapped = parser.snapshot()
                status = 'OK' if mapped else 'PAGE_NOT_RECOGNIZED'
                found_news_table = 'id="news-table"' in body or "id='news-table'" in body
                news, raw_news = get_news(parser.news_rows, now)
                news_details.extend({'Ticker': ticker, **item} for item in raw_news)
            except HTTPError as exc:
                status = 'HTTP_' + str(exc.code)
                if exc.code in (401, 403, 429):
                    blocked = True
            except (URLError, TimeoutError, OSError) as exc:
                status = 'REQUEST_ERROR_' + type(exc).__name__
            except Exception as exc:
                status = 'PARSE_ERROR_' + type(exc).__name__
        elif blocked:
            status = 'STOPPED_AFTER_BLOCK'
        else:
            status = 'TIME_LIMIT_REACHED'
        result = {'Ticker': ticker, 'Page Status': status, 'Retrieved At': datetime.now(ZoneInfo('America/New_York')).isoformat(timespec='seconds')}
        for field, aliases in FIELDS.items():
            key = next((k for k in aliases if k in mapped), None)
            val = mapped.get(key, '') if key else ''
            has_value = bool(val and val.strip().upper() not in MISSING)
            result[field] = val if has_value else ''
            reason = 'FILLED' if has_value else ('REQUEST_FAILED' if status != 'OK' else ('FINVIZ_BLANK' if key else 'NOT_FOUND_ON_QUOTE_PAGE'))
            details.append({'Ticker': ticker, 'Field': field, 'Status': reason, 'Finviz Label': key or '', 'Value': val, 'Page Status': status})
        for field in NEWS_FIELDS:
            entries = news[field]
            result[field] = json.dumps(entries, ensure_ascii=False) if entries else ''
            reason = 'FILLED' if entries else ('REQUEST_FAILED' if status != 'OK' else ('NO_DATED_HEADLINE_IN_WINDOW' if found_news_table else 'NEWS_TABLE_NOT_FOUND'))
            details.append({'Ticker': ticker, 'Field': field, 'Status': reason, 'Finviz Label': 'news-table', 'Value': result[field], 'Page Status': status})
        results.append(result)
    columns = ['Ticker', 'Page Status', 'Retrieved At', *FIELDS, *NEWS_FIELDS]
    write_csv(OUT / 'finviz_100_tickers.csv', results, columns)
    write_csv(OUT / 'field_details.csv', details, ['Ticker', 'Field', 'Status', 'Finviz Label', 'Value', 'Page Status'])
    write_csv(OUT / 'news_headlines.csv', news_details, ['Ticker', 'date', 'finviz_time', 'headline', 'url', 'days_old'])
    summary = []
    for field in (*FIELDS, *NEWS_FIELDS):
        counts = {}
        for item in details:
            if item['Field'] == field:
                counts[item['Status']] = counts.get(item['Status'], 0) + 1
        summary.append({'Field': field, 'Filled': counts.get('FILLED', 0), 'Finviz Blank': counts.get('FINVIZ_BLANK', 0),
                        'Not Found on Page': counts.get('NOT_FOUND_ON_QUOTE_PAGE', 0),
                        'No Headline in Window': counts.get('NO_DATED_HEADLINE_IN_WINDOW', 0),
                        'News Table Missing': counts.get('NEWS_TABLE_NOT_FOUND', 0), 'Request Failed': counts.get('REQUEST_FAILED', 0)})
    write_csv(OUT / 'field_summary.csv', summary, ['Field', 'Filled', 'Finviz Blank', 'Not Found on Page', 'No Headline in Window', 'News Table Missing', 'Request Failed'])
    (OUT / 'run_info.json').write_text(json.dumps({'requested_tickers': len(tickers), 'pages_ok': sum(r['Page Status'] == 'OK' for r in results),
        'started_at_new_york': now.isoformat(timespec='seconds'), 'source': 'Finviz quote pages only',
        'digest': 'excluded', 'duration_seconds': round(time.monotonic() - start, 1)}, indent=2))
    print('Completed coverage collection. See finviz_results artifacts.')


if __name__ == '__main__':
    main()
