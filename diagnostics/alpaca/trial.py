"""Bounded, read-only Alpaca SIP trial. Does not modify production screeners."""
import csv
import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

SYMBOLS = ('LTRX', 'FEIM', 'SAIC')
NY = ZoneInfo('America/New_York')
ROOT = Path(__file__).resolve().parent


def pct(last, first):
    return (last / first - 1) * 100 if first and last else None


def timestamp(bar):
    return datetime.fromisoformat(bar['t'].replace('Z', '+00:00'))


def window(bars, start, end):
    return sorted((b for b in bars if start <= timestamp(b) < end), key=timestamp)


def validate(bars):
    seen = set()
    for bar in bars:
        t = timestamp(bar)
        if t.tzinfo is None or t in seen:
            raise ValueError('Invalid or repeated bar timestamp')
        seen.add(t)
        for field in ('o', 'h', 'l', 'c', 'v', 'n'):
            value = bar[field]
            if not isinstance(value, (float, int)) or not math.isfinite(value) or value < 0:
                raise ValueError('Invalid bar value')
        if bar['c'] <= 0:
            raise ValueError('Invalid close')


def fetch(params, headers, opener=urlopen):
    """Paginate completely; never treat a truncated response as successful."""
    result = {symbol: [] for symbol in SYMBOLS}
    tokens = set()
    for _ in range(6):
        request = Request('https://data.alpaca.markets/v2/stocks/bars?' + urlencode(params), headers=headers)
        with opener(request, timeout=12) as response:
            payload = json.load(response)
        if not isinstance(payload.get('bars'), dict):
            raise ValueError('Unexpected bars response')
        for symbol, bars in payload['bars'].items():
            if symbol in result:
                result[symbol].extend(bars)
        token = payload.get('next_page_token')
        if not token:
            for bars in result.values():
                validate(bars)
            return result
        if token in tokens:
            raise ValueError('Repeated pagination token')
        tokens.add(token)
        params = dict(params, page_token=token)
    raise ValueError('Pagination limit exceeded')


def main():
    out = Path(os.environ.get('ALPACA_TRIAL_OUTPUT', 'outputs/alpaca-trial'))
    out.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    report = {'retrieved_at': now.isoformat(), 'feed': 'sip', 'session_date': '2026-09-29',
              'secrets_present': {name: bool(os.environ.get(name)) for name in ('ALPACA_API_KEY', 'ALPACA_SECRET_KEY')},
              'production_changed': False,
              'notes': ['Finviz export quote timestamp is unknown; comparisons are diagnostic.',
                        'Minute-bar trade counts count eligible bar trades; Finviz definition is unverified.',
                        'Four-hour window is 12:00-16:00 ET, using the preceding 11:59 minute close.',
                        'Year return uses 252 daily bars, split adjustment; daily session coverage may differ.',
                        'After-hours includes [16:00,20:00) ET; closing-auction allocation may differ.'], 'rows': []}
    try:
        if not all(report['secrets_present'].values()):
            raise ValueError('Missing GitHub repository secret')
        headers = {'APCA-API-KEY-ID': os.environ['ALPACA_API_KEY'],
                   'APCA-API-SECRET-KEY': os.environ['ALPACA_SECRET_KEY'], 'Accept': 'application/json'}
        start = datetime(2026, 9, 29, 9, 30, tzinfo=NY)
        noon = start.replace(hour=12, minute=0)
        close = start.replace(hour=16, minute=0)
        end = start.replace(hour=20, minute=0)
        if end > now - timedelta(minutes=16):
            raise ValueError('Requested SIP end must be at least 16 minutes old')
        common = {'symbols': ','.join(SYMBOLS), 'feed': 'sip', 'sort': 'asc', 'limit': 10000}
        minute = fetch(dict(common, timeframe='1Min', start=start.isoformat(), end=end.isoformat(), adjustment='raw'), headers)
        daily = fetch(dict(common, timeframe='1Day', start='2025-08-01T00:00:00Z', end=end.isoformat(), adjustment='split'), headers)
        (out / 'bars.json').write_text(json.dumps({'minute': minute, 'daily': daily}, indent=2))
        benchmarks = json.loads((ROOT / 'benchmark.json').read_text())
        for symbol in SYMBOLS:
            regular = window(minute[symbol], start, close)
            ah = window(minute[symbol], close, end)
            baseline = window(minute[symbol], noon - timedelta(minutes=1), noon)
            final = window(minute[symbol], close - timedelta(minutes=1), close)
            if not regular or not final:
                raise ValueError('Missing regular-session bars for ' + symbol)
            history = sorted((b for b in daily[symbol] if timestamp(b).astimezone(NY).date() <= start.date()), key=timestamp)
            metrics = {'Price': final[-1]['c'], 'Volume': sum(b['v'] for b in regular),
                       'Trades': sum(b['n'] for b in regular),
                       'Performance (4 Hours)': pct(final[-1]['c'], baseline[-1]['c']) if baseline else None,
                       'Performance (Year)': pct(history[-1]['c'], history[-253]['c']) if len(history) >= 253 and timestamp(history[-1]).astimezone(NY).date() == start.date() else None,
                       'After-Hours Close': ah[-1]['c'] if ah else None,
                       'After-Hours Change': pct(ah[-1]['c'], final[-1]['c']) if ah else None,
                       'After-Hours Volume': sum(b['v'] for b in ah) if ah else None}
            for field, value in metrics.items():
                benchmark = benchmarks[symbol][field]
                diff = value - benchmark if value is not None else None
                report['rows'].append({'ticker': symbol, 'field': field, 'alpaca': value, 'finviz': benchmark,
                                       'difference': diff, 'relative_gap_pct': abs(diff / benchmark) * 100 if diff is not None and benchmark else None,
                                       'status': 'available_unverified_comparability' if value is not None else 'missing',
                                       'source': 'Alpaca historical SIP bars', 'retrieved_at': now.isoformat()})
        report['status'] = 'success'
    except HTTPError as error:
        report.update(status='failed', error='Alpaca HTTP ' + str(error.code))
    except URLError:
        report.update(status='failed', error='Alpaca connection failed')
    except (ValueError, KeyError, TypeError, TimeoutError) as error:
        # Only fixed internal validation messages are emitted, never provider bodies/headers.
        report.update(status='failed', error=str(error) if isinstance(error, ValueError) else 'Invalid response or timeout')
    (out / 'report.json').write_text(json.dumps(report, indent=2))
    if report['rows']:
        with (out / 'comparison.csv').open('w', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=list(report['rows'][0]))
            writer.writeheader()
            writer.writerows(report['rows'])
    lines = ['# Alpaca three-ticker trial', '', 'Status: **' + report['status'] + '**', '']
    lines.extend('- ' + name + ': ' + ('present' if present else 'MISSING') for name, present in report['secrets_present'].items())
    if report.get('error'):
        lines.append('- ' + report['error'])
    lines.extend(['', 'Production screener unchanged. See comparison.csv and report.json for source, timing and comparison limits.'])
    summary = '\n'.join(lines) + '\n'
    (out / 'summary.md').write_text(summary)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as file:
            file.write(summary)
    print(summary)
    return 0 if report['status'] == 'success' else 1


if __name__ == '__main__':
    sys.exit(main())
