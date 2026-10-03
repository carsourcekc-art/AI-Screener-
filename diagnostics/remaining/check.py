"""Bounded candidate checks across remaining fields. Never executes a screener."""
import csv
import ast
import datetime as dt
import gzip
import io
import json
import math
import os
from pathlib import Path
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from collectors.sec_fields import extract_share_classes

ROOT = Path(__file__).parent
OUT = Path('outputs/remaining-batch')
OUT.mkdir(parents=True, exist_ok=True)
B = json.loads((ROOT / 'benchmark.json').read_text())
NY = ZoneInfo('America/New_York')
CUTOFF = datetime.fromisoformat(B['cutoff'])
DEADLINE = time.monotonic() + 180
REQUESTS = []
REPORT = {'benchmark_session': B['session'], 'production_changed': False, 'fields': [], 'sections': {}}
IDENTITY = 'AI-Screener/1.0 ' + os.environ['SEC_CONTACT_EMAIL']


def fetch(url, name, headers=None, payload=None, raw=False):
    time.sleep(.2)
    remaining = DEADLINE - time.monotonic()
    if remaining <= 0 or len(REQUESTS) >= 55:
        raise TimeoutError('bounded request budget exhausted')
    req = urllib.request.Request(url, headers={'User-Agent': IDENTITY, 'Accept': 'application/json', **(headers or {})},
                                 data=json.dumps(payload).encode() if payload is not None else None)
    item = {'url': url, 'fetched_at': datetime.now(timezone.utc).isoformat()}
    REQUESTS.append(item)
    try:
        with urllib.request.urlopen(req, timeout=min(6, remaining)) as response:
            body = response.read(10_000_001)
            item['http_status'] = response.status
        if len(body) > 10_000_000:
            raise ValueError('response exceeds bounded size')
        with gzip.open(OUT / (name + '.gz'), 'wb') as handle:
            handle.write(body)
        return body.decode('utf-8-sig') if raw else json.loads(body)
    except Exception as exc:
        item['error'] = type(exc).__name__
        item['http_status'] = getattr(exc, 'code', None)
        raise


def number(x):
    try:
        n = float(str(x).replace('%', '').replace(',', ''))
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def comparison(ticker, field, candidate, variant='', source=''):
    ref = number(B['rows'].get(ticker, {}).get('benchmark', {}).get(field))
    if ref is None and ticker in B['tv_rows'] and field in B['tv_fields']:
        ref = number(B['tv_rows'][ticker][B['tv_fields'].index(field)])
    if field == 'Market Cap' and ref is not None:
        ref *= 1e6
    tolerance = .5 if field in ('Float %', 'Insider Ownership', 'Institutional Ownership', 'EPS Growth Quarter Over Quarter', 'Gross Margin', 'Operating Margin', 'After-Hours Change') else .05 if field == 'Beta' else .15 if field == 'Analyst Recom' else max(.005, abs(ref or 0) * .05)
    r = {'ticker': ticker, 'field': field, 'candidate': candidate, 'benchmark': ref, 'variant': variant,
         'source': source, 'tolerance': tolerance}
    r['status'] = 'MISSING_CANDIDATE' if candidate is None else 'NO_BENCHMARK' if ref is None else 'CLOSE' if abs(candidate - ref) <= tolerance else 'FAIL_COMPARISON'
    if candidate is not None and ref is not None:
        r['difference'] = candidate - ref
    REPORT['fields'].append(r)


def tv():
    columns = ['name', 'is_primary', 'beta_5_year', 'recommendation_mark', 'market_cap_basic', 'total_shares_outstanding', 'float_shares_percent_current']
    tickers = list(B['tv_rows'])
    payload = {'symbols': {'tickers': [f'{ex}:{t}' for t in tickers for ex in ('NASDAQ', 'NYSE', 'AMEX')]},
               'columns': columns, 'range': [0, len(tickers) * 3], 'filter': [{'left': 'is_primary', 'operation': 'equal', 'right': True}]}
    data = fetch('https://scanner.tradingview.com/america/scan', 'tv_candidates',
                 headers={'Content-Type': 'application/json'}, payload=payload)
    records = {}
    for row in data.get('data', []):
        t = row['s'].split(':')[-1]
        records.setdefault(t, []).append(dict(zip(columns, row['d'])))
    selected = {t: rows[0] for t, rows in records.items() if len(rows) == 1}
    for t in tickers:
        values = selected.get(t, {})
        for field, column in [('Beta', 'beta_5_year'), ('Analyst Recom', 'recommendation_mark'), ('Market Cap', 'market_cap_basic'), ('Float %', 'float_shares_percent_current')]:
            comparison(t, field, number(values.get(column)), source='TradingView bulk scanner')
    (OUT / 'tv_selected.json').write_text(json.dumps(selected))
    return {'requested': len(tickers), 'returned': len(selected)}


def latest_instant(facts, tags):
    for tag in tags:
        rows = [r for r in facts.get('facts', {}).get('us-gaap', {}).get(tag, {}).get('units', {}).get('USD', [])
                if not r.get('start') and r.get('form') in ('10-Q', '10-K') and r.get('filed', '9999') <= B['session']]
        if rows:
            return max(rows, key=lambda r: (r['end'], r['filed']))
    return None


def fiscal_quarters(facts):
    rows = facts.get('facts', {}).get('us-gaap', {}).get('EarningsPerShareDiluted', {}).get('units', {}).get('USD/shares', [])
    eligible = [r for r in rows if r.get('start') and r.get('form') in ('10-Q', '10-K') and r.get('filed', '9999') <= B['session']
                and 70 <= (datetime.fromisoformat(r['end']) - datetime.fromisoformat(r['start'])).days <= 110]
    by_end = {}
    for row in sorted(eligible, key=lambda r: r['filed']):
        by_end[row['end']] = row
    ordered = sorted(by_end.values(), key=lambda r: r['end'])
    if not ordered:
        return None
    current = ordered[-1]
    target = datetime.fromisoformat(current['end']) - timedelta(days=365)
    prior = [r for r in ordered[:-1] if abs((datetime.fromisoformat(r['end']) - target).days) <= 8]
    if not prior or prior[-1]['val'] == 0:
        return None
    previous = prior[-1]
    return {'value': 100 * (current['val'] - previous['val']) / abs(previous['val']), 'current': current, 'prior': previous}


def form4(xml):
    root = ET.fromstring(xml)
    for node in root.iter():
        node.tag = node.tag.rsplit('}', 1)[-1]
    rows = []
    for node in root.findall('.//nonDerivativeTransaction'):
        rows.append({'code': node.findtext('./transactionCoding/transactionCode'),
                     'date': node.findtext('./transactionDate/value'),
                     'shares': number(node.findtext('./transactionAmounts/transactionShares/value')),
                     'side': node.findtext('./transactionAmounts/transactionAcquiredDisposedCode/value'),
                     'post_shares': number(node.findtext('./postTransactionAmounts/sharesOwnedFollowingTransaction/value')),
                     'direct_indirect': node.findtext('./ownershipNature/directOrIndirectOwnership/value')})
    return {'issuer_ticker': root.findtext('./issuer/issuerTradingSymbol'), 'transactions': rows,
            'owners': [n.findtext('./reportingOwnerId/rptOwnerName') for n in root.findall('./reportingOwner')]}


def sec():
    mapping = fetch('https://www.sec.gov/files/company_tickers.json', 'sec_tickers')
    ciks = {r['ticker']: int(r['cik_str']) for r in mapping.values()}
    results = {}
    for t in B['sec_symbols']:
        result = {}; results[t] = result
        if t not in ciks:
            result['status'] = 'NO_CIK'; continue
        cik = ciks[t]
        try:
            facts = fetch(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json', 'sec_facts_' + t)
            assert int(facts['cik']) == cik
            eps = fiscal_quarters(facts)
            result['eps_yoy'] = eps
            comparison(t, 'EPS Growth Quarter Over Quarter', eps['value'] if eps else None, source='SEC reported diluted EPS')
            equity = latest_instant(facts, ['StockholdersEquity', 'StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest'])
            debt = latest_instant(facts, ['LongTermDebtNoncurrent', 'LongTermDebtAndFinanceLeaseObligationsNoncurrent'])
            candidate = debt['val'] / equity['val'] if debt and equity and debt['end'] == equity['end'] and debt['accn'] == equity['accn'] and equity['val'] > 0 else None
            comparison(t, 'LT Debt/Equity', candidate, source='SEC period-aligned debt and equity')
            result['debt_components'] = {'debt': debt, 'equity': equity}
            # Reuse the production duration-aligned TTM helper; only USD facts.
            source = Path('collectors/smcolab_extended.py').read_text()
            tree = ast.parse(source)
            names = {'_sec_fact_date', '_sec_period_days', 'sec_ttm_sales'}
            module = ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names], type_ignores=[])
            env = {'_sec_dt': dt}
            exec(compile(module, '<tested TTM helper>', 'exec'), env)
            revenue = env['sec_ttm_sales'](facts, B['session'])
            result['ttm_margins'] = {}
            for field, tag in [('Gross Margin', 'GrossProfit'), ('Operating Margin', 'OperatingIncomeLoss')]:
                metric_tag = facts.get('facts', {}).get('us-gaap', {}).get(tag)
                metric_payload = {'cik': cik, 'facts': {'us-gaap': {'Revenues': metric_tag}}} if metric_tag else {}
                metric = env['sec_ttm_sales'](metric_payload, B['session']) if metric_tag else None
                value = 100 * metric['value'] / revenue['value'] if metric and revenue and metric['end'] == revenue['end'] and revenue['value'] else None
                comparison(t, field, value, source='SEC GAAP TTM ' + tag)
                result['ttm_margins'][field] = {'metric': metric, 'revenue': revenue}
            if t not in ('WTTR', 'CRCT', 'FEIM', 'LTRX'):
                continue
            submissions = fetch(f'https://data.sec.gov/submissions/CIK{cik:010d}.json', 'sec_submissions_' + t)
            recent = submissions['filings']['recent']
            filing_rows = [{k: v[i] for k, v in recent.items() if len(v) > i} for i in range(len(recent['form']))]
            eligible = [r for r in filing_rows if r['filingDate'] <= B['session']]
            periodic = next((r for r in eligible if r['form'] in ('10-Q', '10-K')), None)
            if periodic:
                url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{periodic['accessionNumber'].replace('-', '')}/{periodic['primaryDocument']}"
                html = fetch(url, 'sec_filing_' + t, raw=True)
                result['shares'] = extract_share_classes(html, B['session'])
                result['share_filing'] = periodic
                classes = result['shares']['classes']
                if len(classes) == 1:
                    qty = classes[0]['shares']
                    ref = B['rows'][t]['benchmark']
                    comparison(t, 'Market Cap', qty * number(ref['Price']), source='SEC single-class outstanding shares x benchmark close')
                    comparison(t, 'Float %', number(ref['Shares Float']) * 1e6 / qty * 100, source='validated float / SEC single-class shares')
            insiders = [r for r in eligible if r['form'] == '4' and r['filingDate'] >= (CUTOFF - timedelta(days=180)).date().isoformat()]
            result['form4_available_in_recent_index'] = len(insiders)
            result['insider_window_complete'] = len(insiders) <= 2
            result['form4_samples'] = []
            for row in insiders[:2]:
                url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{row['accessionNumber'].replace('-', '')}/{row['primaryDocument'].split('/')[-1]}"
                parsed = form4(fetch(url, 'form4_' + t + '_' + str(len(result['form4_samples'])), raw=True))
                assert parsed['issuer_ticker'].upper() == t
                result['form4_samples'].append({'filing_date': row['filingDate'], 'url': url, **parsed})
            result['ownership_status'] = 'STRUCTURED_TRANSACTIONS_AVAILABLE_PERCENTAGE_UNVERIFIED'
        except Exception as exc:
            result['error'] = type(exc).__name__
        time.sleep(.2)
    return results


def bars_or_trades(endpoint, params, headers, symbols, cap=4):
    result = {t: [] for t in symbols}
    for page in range(cap):
        data = fetch('https://data.alpaca.markets/v2/stocks/' + endpoint + '?' + urllib.parse.urlencode(params), 'alpaca_' + endpoint + '_' + str(page), headers)
        for t, rows in data.get(endpoint, {}).items():
            if t in result: result[t].extend(rows)
        token = data.get('next_page_token')
        if not token: return result
        params = {**params, 'page_token': token}
    raise ValueError('incomplete pagination; candidates withheld')


def market():
    headers = {'APCA-API-KEY-ID': os.environ['ALPACA_API_KEY'], 'APCA-API-SECRET-KEY': os.environ['ALPACA_SECRET_KEY']}
    tickers = B['market_symbols']
    start = datetime.fromisoformat(B['session'] + 'T09:30:00').replace(tzinfo=NY)
    close = start.replace(hour=16, minute=0)
    end = start.replace(hour=20, minute=0)
    common = {'symbols': ','.join(tickers), 'feed': 'sip', 'limit': 10000, 'sort': 'asc', 'start': start.isoformat(), 'end': end.isoformat()}
    minute = bars_or_trades('bars', {**common, 'timeframe': '1Min', 'adjustment': 'raw'}, headers, tickers)
    for t, rows in minute.items():
        regular = [r for r in rows if start <= datetime.fromisoformat(r['t'].replace('Z', '+00:00')) < close]
        after = [r for r in rows if close <= datetime.fromisoformat(r['t'].replace('Z', '+00:00')) < end]
        comparison(t, 'Trades', sum(r['n'] for r in regular) if regular else None, 'minute_regular_count', 'Alpaca SIP')
        comparison(t, 'After-Hours Volume', sum(r['v'] for r in after) if after else 0, 'include_16_00_minute', 'Alpaca SIP')
        comparison(t, 'After-Hours Volume', sum(r['v'] for r in after if datetime.fromisoformat(r['t'].replace('Z', '+00:00')) > close), 'exclude_16_00_minute', 'Alpaca SIP')
    selected = ['LTRX', 'FEIM', 'CRCT']
    trades = bars_or_trades('trades', {**common, 'symbols': ','.join(selected), 'end': close.isoformat()}, headers, selected, cap=5)
    groups = {}
    for t, rows in trades.items():
        regular = [r for r in rows if start <= datetime.fromisoformat(r['t'].replace('Z', '+00:00')) < close]
        nonodd = [r for r in regular if 'I' not in r.get('c', [])]
        price = [r for r in nonodd if not set(r.get('c', [])) & {'M', '9', 'B', 'C', 'G', 'H', 'N', 'R', 'T', 'U', 'V', 'W', 'Z', '4', '7'}]
        for variant, values in [('raw_all', regular), ('exclude_odd_lots', nonodd), ('price_eligible_candidate', price)]:
            comparison(t, 'Trades', len(values), variant, 'Alpaca full SIP executions')
        groups[t] = {'all': len(regular), 'odd_lots': len(regular) - len(nonodd)}
    return {'minute_symbols': len(minute), 'trade_conditions': groups}


def news():
    headers = {'APCA-API-KEY-ID': os.environ['ALPACA_API_KEY'], 'APCA-API-SECRET-KEY': os.environ['ALPACA_SECRET_KEY']}
    tickers = list(B['tv_rows'])[:20]
    params = {'symbols': ','.join(tickers), 'start': (CUTOFF - timedelta(days=4)).isoformat(), 'end': CUTOFF.isoformat(), 'limit': 50, 'sort': 'desc', 'include_content': 'false'}
    articles = []
    complete = False
    for page in range(3):
        data = fetch('https://data.alpaca.markets/v1beta1/news?' + urllib.parse.urlencode(params), 'alpaca_news_' + str(page), headers)
        articles.extend(data.get('news', []))
        token = data.get('next_page_token')
        if not token: complete = True; break
        params['page_token'] = token
    selected = {}
    for t in tickers:
        usable = []
        for a in articles:
            url = a.get('url', '')
            created = datetime.fromisoformat(a['created_at'].replace('Z', '+00:00'))
            updated = datetime.fromisoformat(a.get('updated_at', a['created_at']).replace('Z', '+00:00'))
            if t not in a.get('symbols', []) or created < CUTOFF - timedelta(days=4) or created > CUTOFF or updated > CUTOFF:
                continue
            if not url.startswith('https://') or '/quote/' in url: continue
            usable.append({k: a.get(k) for k in ('id', 'headline', 'summary', 'url', 'created_at', 'updated_at', 'symbols', 'source')})
        selected[t] = usable
    (OUT / 'news_selected.json').write_text(json.dumps(selected, indent=2))
    return {'requested': len(tickers), 'with_article_links': sum(bool(x) for x in selected.values()), 'pagination_complete': complete, 'articles': selected}


def finra_history():
    page = fetch('https://www.finra.org/finra-data/browse-catalog/equity-short-interest/files', 'finra_links', raw=True)
    stamps = sorted(set(re.findall(r'https://cdn\.finra\.org/equity/otcmarket/biweekly/shrt(\d{8})\.csv', page)))
    eligible = [s for s in stamps if datetime.strptime(s, '%Y%m%d').date() <= CUTOFF.date()]
    current = max(eligible)
    current_dt = datetime.strptime(current, '%Y%m%d')
    prior_month = (current_dt.replace(day=1) - timedelta(days=1)).strftime('%Y%m')
    prior = min([s for s in stamps if s.startswith(prior_month)], key=lambda s: abs(datetime.strptime(s, '%Y%m%d').day - current_dt.day))
    sets = []
    for stamp in (current, prior):
        raw = fetch(f'https://cdn.finra.org/equity/otcmarket/biweekly/shrt{stamp}.csv', 'finra_' + stamp, raw=True)
        dialect = csv.Sniffer().sniff(raw[:4000], delimiters=',|\t')
        sets.append({r['symbolCode']: r for r in csv.DictReader(io.StringIO(raw), dialect=dialect) if r.get('symbolCode')})
    rows = {}
    for t in B['tv_rows']:
        a = number(sets[0].get(t, {}).get('currentShortPositionQuantity'))
        b = number(sets[1].get(t, {}).get('currentShortPositionQuantity'))
        if a is not None and b is not None and b > 0:
            rows[t] = {'current': a, 'previous_month': b, 'change_pct': 100 * (a / b - 1)}
    (OUT / 'finra_month_rows.json').write_text(json.dumps(rows))
    return {'current_settlement': current, 'previous_month_settlement': prior, 'comparable_tickers': len(rows), 'definition': 'closest settlement day in preceding calendar month; not previous report cycle'}


def institutional_source():
    cik = 1037389
    submission = fetch(f'https://data.sec.gov/submissions/CIK{cik:010d}.json', 'institution_manager')
    assert 'RENAISSANCE' in submission['name'].upper()
    recent = submission['filings']['recent']
    indices = [i for i, form in enumerate(recent['form']) if form == '13F-HR' and recent['filingDate'][i] <= B['session']][:2]
    results = []
    for i in indices:
        accession = recent['accessionNumber'][i].replace('-', '')
        base = f'https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/'
        listing = fetch(base + 'index.json', 'institution_index_' + str(i))
        tables = [x['name'] for x in listing['directory']['item'] if x['name'].endswith('.xml') and x['name'] != recent['primaryDocument'][i].split('/')[-1]]
        for filename in tables[:2]:
            xml = fetch(base + filename, 'institution_table_' + str(i), raw=True)
            root = ET.fromstring(xml)
            for node in root.iter(): node.tag = node.tag.rsplit('}', 1)[-1]
            rows = []
            for node in root.findall('.//infoTable'):
                name = node.findtext('./nameOfIssuer', '')
                if any(token in name.upper() for token in ('CRICUT', 'SELECT WATER', 'LANTRONIX', 'FREQUENCY ELECTRONICS')):
                    rows.append({'issuer': name, 'class': node.findtext('./titleOfClass'), 'cusip': node.findtext('./cusip'),
                                 'shares': number(node.findtext('./shrsOrPrnAmt/sshPrnamt')), 'unit': node.findtext('./shrsOrPrnAmt/sshPrnamtType'),
                                 'put_call': node.findtext('./putCall'), 'discretion': node.findtext('./investmentDiscretion')})
            if root.tag == 'informationTable' or root.findall('.//infoTable'):
                results.append({'filed': recent['filingDate'][i], 'source_url': base + filename, 'matched_holdings': rows})
                break
    return {'manager': submission['name'], 'quarters': results, 'ownership_status': 'ONE_MANAGER_ONLY_NO_TOTAL_OWNERSHIP_OR_TRANSACTION_PERCENTAGE'}


started = time.monotonic()
for section, function in [('tradingview', tv), ('alpaca', market), ('news', news), ('finra_history', finra_history), ('sec', sec), ('institutional_source', institutional_source)]:
    try:
        REPORT['sections'][section] = {'status': 'TESTED', 'result': function()}
    except Exception as exc:
        REPORT['sections'][section] = {'status': 'FAILED_OR_BLOCKED', 'error': type(exc).__name__, 'http_status': getattr(exc, 'code', None)}
REPORT['requests'] = REQUESTS
REPORT['elapsed_seconds'] = round(time.monotonic() - started, 2)
summary = {}
for row in REPORT['fields']:
    key = row['field'] + (' / ' + row['variant'] if row['variant'] else '')
    bucket = summary.setdefault(key, {})
    bucket[row['status']] = bucket.get(row['status'], 0) + 1
REPORT['summary'] = summary
(OUT / 'report.json').write_text(json.dumps(REPORT, indent=2))
print(json.dumps({'summary': summary, 'sections': {k: {x: v.get(x) for x in ('status', 'error', 'http_status')} for k, v in REPORT['sections'].items()}, 'elapsed_seconds': REPORT['elapsed_seconds']}))
