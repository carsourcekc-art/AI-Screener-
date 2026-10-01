"""Bounded read-only source trial. Does not import or modify production collectors."""
import concurrent.futures
import datetime as dt
import json
import math
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

OUT = Path('outputs/public-source-trials')
SYMBOLS = ['NYSE:WTTR', 'NASDAQ:CRCT', 'NASDAQ:LTRX', 'NASDAQ:FEIM', 'NASDAQ:SAIC']
COLUMNS = [
    'name', 'description', 'close', 'time', 'update_mode', 'currency',
    'market_cap_basic', 'shares_outstanding', 'total_shares_outstanding',
    'float_shares_outstanding_current', 'float_shares_percent_current',
    'earnings_per_share_diluted_ttm', 'earnings_per_share_fy',
    'earnings_per_share_diluted_fy', 'earnings_per_share_forecast_next_fy',
    'eps_diluted_growth_percent_fy', 'eps_surprise_percent_fq',
    'revenue_surprise_percent_fq', 'revenue_fq', 'revenue_forecast_fq',
    'earnings_per_share_basic_fq', 'earnings_per_share_forecast_fq',
    'fiscal_period_fy', 'fiscal_period_end_fq', 'fiscal_period_end_fy',
    'earnings_release_trading_date_fq', 'earnings_release_trading_date_fy',
]


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def save(name, value):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def request(url, payload=None, headers=None):
    started = time.monotonic()
    result = {'source_url': url, 'retrieval_started_at': utc()}
    # URLs used here contain no credentials. All authentication uses headers.
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload else None,
                                 headers={'User-Agent': 'AI-Screener-source-trial/1.0',
                                          'Content-Type': 'application/json', **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            result['http_status'] = response.status
            result['data'] = json.loads(response.read(2_000_000))
        result['status'] = 'retrieved'
    except urllib.error.HTTPError as exc:
        result.update(status='http_error', http_status=exc.code)
        # Only the public TradingView query error is needed to remove invalid fields.
        if 'scanner.tradingview.com' in url:
            result['query_error'] = exc.read(2048).decode(errors='replace')
    except Exception as exc:
        result.update(status='request_failed', error_type=type(exc).__name__)
    result.update(retrieved_at=utc(), elapsed_seconds=round(time.monotonic() - started, 3))
    return result


def numeric(value):
    if value is None or value == '':
        return None
    try:
        n = float(str(value).replace('%', '').replace(',', ''))
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def comparison(field, candidate, benchmark, percent=False):
    a, b = numeric(candidate), numeric(benchmark)
    row = {'field': field, 'candidate': a, 'benchmark': b}
    if a is None or b is None:
        return {**row, 'status': 'missing', 'missing': True, 'conflict': False}
    delta = a - b
    row.update(difference=delta, missing=False)
    if percent:
        row['difference_unit'] = 'percentage_points'
        row['conflict'] = abs(delta) > 0.1
    else:
        relative = abs(delta / b) * 100 if b else None
        row.update(relative_difference_percent=relative, difference_unit='millions_of_shares')
        row['conflict'] = relative is None or relative > 1
    row['status'] = 'conflicting' if row['conflict'] else 'close_preliminary'
    row['definition_verified'] = False
    row['production_approved'] = False
    return row


def tradingview(benchmark):
    cols = list(COLUMNS)
    attempts = []
    for _ in range(3):
        res = request('https://scanner.tradingview.com/america/scan',
                      {'symbols': {'tickers': SYMBOLS, 'query': {'types': []}},
                       'columns': cols, 'range': [0, 10], 'options': {'lang': 'en'}},
                      {'Origin': 'https://www.tradingview.com', 'Referer': 'https://www.tradingview.com/'})
        attempts.append(res)
        if res['status'] == 'retrieved':
            break
        error = res.get('query_error', '')
        invalid = next((col for col in cols if f'"{col}"' in error or f'`{col}`' in error), None)
        if res.get('http_status') != 400 or not invalid:
            break
        cols.remove(invalid)
    save('tradingview_raw.json', {'columns': cols, 'attempts': attempts})
    if res['status'] != 'retrieved':
        return {'status': res['status'], 'http_status': res.get('http_status')}
    mapped = {r['s'].split(':')[-1]: dict(zip(cols, r['d'])) for r in res['data'].get('data', [])}
    checks = []
    for ticker, actual in mapped.items():
        base = benchmark['rows'].get(ticker, {})
        for field, column, divisor, percent in [
            ('Shares Float', 'float_shares_outstanding_current', 1e6, False),
            ('Float %', 'float_shares_percent_current', 1, True),
            ('EPS Surprise', 'eps_surprise_percent_fq', 1, True),
            ('Revenue Surprise', 'revenue_surprise_percent_fq', 1, True),
        ]:
            value = numeric(actual.get(column))
            check = comparison(field, value / divisor if value is not None else None, base.get(field), percent)
            check.update(ticker=ticker, source='TradingView scanner', source_field=column,
                         retrieved_at=res['retrieved_at'], benchmark_session=benchmark['benchmark_session'],
                         source_period_end=actual.get('fiscal_period_end_fq') if 'Surprise' in field else None,
                         timing_warning='Current source vs Sep 29 export; benchmark fiscal period is not explicit.')
            checks.append(check)
    save('tradingview_values.json', mapped)
    save('comparison.json', checks)
    return {'status': 'retrieved', 'ticker_count': len(mapped), 'comparison_count': len(checks),
            'close_preliminary': sum(r['status'] == 'close_preliminary' for r in checks),
            'conflicting': sum(r['status'] == 'conflicting' for r in checks),
            'missing': sum(r['status'] == 'missing' for r in checks)}


def authenticated_sources():
    results = {}
    massive = os.getenv('MASSIVE_API_KEY') or os.getenv('POLYGON_API_KEY')
    if massive:
        res = request('https://api.massive.com/stocks/vX/float?ticker=WTTR&limit=5',
                      headers={'Authorization': 'Bearer ' + massive})
        save('massive_raw.json', res)
        results['Massive'] = {k: res.get(k) for k in ('status', 'http_status')}
    else:
        results['Massive'] = {'status': 'not_tested_missing_key', 'required_secret': 'MASSIVE_API_KEY'}
    form4 = os.getenv('FORM4API_API_KEY') or os.getenv('FORM4_API_KEY')
    if form4:
        res = request('https://api.form4api.com/v1/transactions?ticker=WTTR&per_page=5',
                      headers={'X-Api-Key': form4})
        save('form4_raw.json', res)
        results['Form4API'] = {k: res.get(k) for k in ('status', 'http_status')}
    else:
        results['Form4API'] = {'status': 'not_tested_missing_key', 'required_secret': 'FORM4API_API_KEY'}
    identity = os.getenv('EDGAR_IDENTITY', '')
    if '@' not in identity or 'noreply' in identity.lower():
        results['EdgarTools'] = {'status': 'not_tested_missing_contact_identity',
                                 'required_secret': 'EDGAR_IDENTITY', 'needs_api_key': False}
    else:
        # Access check only, bounded by workflow step timeout.
        started = time.monotonic()
        try:
            from edgar import Company, set_identity
            set_identity(identity)
            filings = Company(1693256).get_filings(form='10-Q').latest(1)
            results['EdgarTools'] = {'status': 'filing_access_ok', 'has_filing': filings is not None,
                                    'retrieved_at': utc(), 'elapsed_seconds': round(time.monotonic()-started, 3)}
        except Exception as exc:
            results['EdgarTools'] = {'status': 'access_failed', 'error_type': type(exc).__name__}
    return results


def main():
    benchmark = json.loads(Path(__file__).with_name('benchmark.json').read_text())
    save('benchmark.json', benchmark)
    start = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        tv = pool.submit(tradingview, benchmark)
        others = pool.submit(authenticated_sources)
        report = {'TradingView': tv.result(), **others.result()}
    report.update(retrieved_at=utc(), elapsed_seconds=round(time.monotonic()-start, 3),
                  scope='Five tickers; read-only; no Finviz scraping; production unchanged')
    save('report.json', report)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
