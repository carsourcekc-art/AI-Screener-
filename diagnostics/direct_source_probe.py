"""Bounded direct-provider experiment; never imports values into the screener."""
import csv
import hashlib
import json
import math
import os
from datetime import date, datetime, timezone
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

BASELINE = Path('outputs/research/2026-10-27/40642732263/screener.csv')
OUT = Path('outputs/direct-source-probe') / os.environ.get('GITHUB_RUN_ID', 'local')
CUTOFF = date(2026, 10, 27)
SAMPLES = {
    'Trades': ['AMC', 'DOCS', 'SND', 'UGP', 'AWF'],
    'EPS Next Q': ['HSHP', 'SND', 'AWF'],
    'Analyst Recom': ['HSHP', 'SND', 'AWF'],
    'EPS Surprise': ['HSHP', 'PDS', 'AWF'],
    'Revenue Surprise': ['HSHP', 'PDS', 'AWF'],
}


def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = list(csv.DictReader(BASELINE.open(encoding='utf-8-sig', newline='')))
    by_ticker = {r['Ticker']: r for r in baseline}
    for field, tickers in SAMPLES.items():
        for ticker in tickers:
            assert ticker in by_ticker and not by_ticker[ticker].get(field, '').strip(), (field, ticker)
    report = {
        'started_at': datetime.now(timezone.utc).isoformat(),
        'run_id': os.environ.get('GITHUB_RUN_ID', 'local'),
        'baseline': str(BASELINE), 'baseline_sha256': hashlib.sha256(BASELINE.read_bytes()).hexdigest(),
        'source_session': str(CUTOFF), 'sample': SAMPLES, 'requests': [], 'results': [],
        'limits': {'max_requests': 16, 'global_seconds': 150, 'request_timeout_seconds': 8},
        'scope': 'Direct provider return test only. No screener import. Current estimates/ratings are not historical snapshots.',
        'cost': 'Existing credentials only; no purchase, upgrade, GPT or Gemini calls. Remaining provider quotas unknown.',
    }
    deadline = time.monotonic() + 150
    def save():
        report['updated_at'] = datetime.now(timezone.utc).isoformat()
        tmp = OUT / 'report.tmp'
        tmp.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
        tmp.replace(OUT / 'report.json')
    def add(field, ticker, provider, status, **extra):
        report['results'].append(dict(field=field, ticker=ticker, provider=provider, status=status, **extra))
        save()
    def request(provider, endpoint, params, headers=None):
        entry = dict(provider=provider, endpoint=endpoint, requested_at=datetime.now(timezone.utc).isoformat())
        report['requests'].append(entry)
        if len(report['requests']) > 16 or time.monotonic() >= deadline:
            entry['status'] = 'LOCAL_BUDGET'; save(); return None, 'LOCAL_BUDGET'
        req = urllib.request.Request(endpoint + '?' + urllib.parse.urlencode(params),
            headers={'User-Agent': 'AI-Screener-Source-Probe/1.0', 'Accept': 'application/json', **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=min(8, max(.1, deadline-time.monotonic()))) as response:
                entry['http_status'] = response.status
                raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ValueError('response too large')
            data = json.loads(raw)
            if isinstance(data, dict):
                error_keys = [k for k in ('Error Message', 'error', 'Information', 'Note') if data.get(k)]
                if error_keys:
                    # Never persist arbitrary provider bodies which might echo credentials.
                    entry.update(status='PROVIDER_ERROR', error_fields=error_keys)
                    save(); return None, 'PROVIDER_ERROR'
            entry['status'] = 'HTTP_OK'; save(); return data, 'HTTP_OK'
        except urllib.error.HTTPError as exc:
            entry.update(status='HTTP_ERROR', http_status=exc.code)
        except Exception as exc:
            entry.update(status='REQUEST_FAILED', error_type=type(exc).__name__)
        save(); return None, entry['status']

    # Daily consolidated bars already contain eligible trade counts; no tick download is needed.
    ak, secret = os.environ.get('ALPACA_API_KEY', ''), os.environ.get('ALPACA_SECRET_KEY', '')
    data = None; status = 'NO_CONFIGURED_KEY'
    if ak and secret:
        data, status = request('Alpaca', 'https://data.alpaca.markets/v2/stocks/bars',
            {'symbols': ','.join(SAMPLES['Trades']), 'timeframe': '1Day', 'feed': 'sip',
             'start': '2026-10-27T04:00:00Z', 'end': '2026-10-28T03:59:59Z',
             'adjustment': 'raw', 'limit': 1000},
            {'APCA-API-KEY-ID': ak, 'APCA-API-SECRET-KEY': secret})
    for ticker in SAMPLES['Trades']:
        bars = (data or {}).get('bars', {}).get(ticker, [])
        found = []
        for b in bars:
            stamp = datetime.fromisoformat(b['t'].replace('Z', '+00:00'))
            if stamp.astimezone(ZoneInfo('America/New_York')).date() == CUTOFF and number(b.get('n')) is not None:
                found.append({'value': b['n'], 'period': str(CUTOFF), 'feed': 'sip', 'unit': 'eligible_trades',
                              'session': 'Alpaca daily bar; regular/extended-hours benchmark equivalence not certified'})
        add('Trades', ticker, 'Alpaca', 'RETURNED_VALUE' if found else ('NO_VALUE' if data is not None else status), values=found)

    fmp = os.environ.get('FMP_API_KEY', '').strip()
    def fmp_group(field, endpoint, extra, extract):
        stopped = None
        for ticker in SAMPLES[field]:
            if not fmp:
                add(field, ticker, 'FMP', 'NO_CONFIGURED_KEY'); continue
            if stopped:
                add(field, ticker, 'FMP', 'NOT_TESTED_AFTER_SOURCE_ERROR', reason=stopped); continue
            data, state = request('FMP', 'https://financialmodelingprep.com/stable/' + endpoint,
                                  dict(symbol=ticker, apikey=fmp, **extra))
            if data is None:
                add(field, ticker, 'FMP', state); stopped=state; continue
            if not isinstance(data, list):
                add(field, ticker, 'FMP', 'UNEXPECTED_RESPONSE'); stopped='UNEXPECTED_RESPONSE'; continue
            values = extract(data)
            add(field, ticker, 'FMP', 'RETURNED_CANDIDATE' if values else 'NO_VALUE', values=values,
                note='Returned data only; period, rating definition and historical availability require validation before import.')

    fmp_group('EPS Next Q', 'analyst-estimates', {'period': 'quarter', 'limit': 5},
        lambda data: [{'value': r['epsAvg'], 'fiscal_period_end': r.get('date'), 'analysts': r.get('numAnalystsEps')}
                      for r in data if number(r.get('epsAvg')) is not None])
    fmp_group('Analyst Recom', 'grades-consensus', {},
        lambda data: [{k: r.get(k) for k in ('consensus', 'strongBuy', 'buy', 'hold', 'sell', 'strongSell')}
                      for r in data if r.get('consensus') or any(number(r.get(k)) is not None for k in ('strongBuy','buy','hold','sell','strongSell'))])

    # Finnhub is an alternative only if an existing key is configured and FMP returned no ratings.
    finnhub = os.environ.get('FINNHUB_API_KEY', '').strip()
    stopped = None
    for ticker in SAMPLES['Analyst Recom']:
        if any(r['field']=='Analyst Recom' and r['ticker']==ticker and r['status']=='RETURNED_CANDIDATE' for r in report['results']):
            continue
        if not finnhub:
            add('Analyst Recom', ticker, 'Finnhub', 'NO_CONFIGURED_KEY'); continue
        if stopped:
            add('Analyst Recom', ticker, 'Finnhub', 'NOT_TESTED_AFTER_SOURCE_ERROR', reason=stopped); continue
        data, state = request('Finnhub', 'https://finnhub.io/api/v1/stock/recommendation', {'symbol': ticker, 'token': finnhub})
        if data is None:
            add('Analyst Recom', ticker, 'Finnhub', state); stopped=state; continue
        values = [{k:r.get(k) for k in ('period','strongBuy','buy','hold','sell','strongSell')} for r in data[:2]] if isinstance(data,list) else []
        add('Analyst Recom', ticker, 'Finnhub', 'RETURNED_CANDIDATE' if values else 'NO_VALUE', values=values)

    alpha = os.environ.get('ALPHA_VANTAGE', '').strip()
    stopped = None
    for ticker in SAMPLES['EPS Surprise']:
        if not alpha:
            add('EPS Surprise', ticker, 'Alpha Vantage', 'NO_CONFIGURED_KEY'); continue
        if stopped:
            add('EPS Surprise', ticker, 'Alpha Vantage', 'NOT_TESTED_AFTER_SOURCE_ERROR', reason=stopped); continue
        data, state = request('Alpha Vantage', 'https://www.alphavantage.co/query',
                              {'function':'EARNINGS', 'symbol':ticker, 'apikey':alpha})
        if data is None:
            add('EPS Surprise', ticker, 'Alpha Vantage', state); stopped=state; continue
        values=[]
        for r in data.get('quarterlyEarnings', []):
            if r.get('reportedDate', '9999') <= str(CUTOFF) and number(r.get('surprisePercentage')) is not None:
                values.append({k:r.get(k) for k in ('fiscalDateEnding','reportedDate','reportedEPS','estimatedEPS','surprisePercentage')})
        values.sort(key=lambda x:x['reportedDate'], reverse=True)
        add('EPS Surprise', ticker, 'Alpha Vantage', 'RETURNED_CANDIDATE' if values else 'NO_VALUE', values=values[:1])

    def revenue(data):
        found=[]
        for r in data:
            actual, estimate = number(r.get('revenueActual')), number(r.get('revenueEstimated'))
            if str(r.get('date','9999')) <= str(CUTOFF) and actual is not None and estimate not in (None,0):
                found.append({'report_date':r['date'],'actual':actual,'estimate':estimate,
                              'value':100*(actual-estimate)/abs(estimate),'unit':'percentage_points',
                              'last_updated':r.get('lastUpdated'),'consensus_snapshot_timing':'unverified'})
        return sorted(found,key=lambda x:x['report_date'],reverse=True)[:1]
    fmp_group('Revenue Surprise', 'earnings', {'limit':5}, revenue)
    report['ended_at']=datetime.now(timezone.utc).isoformat()
    report['summary']={field:{'sample_tickers':len(tickers),
        'returned_values':sum(any(r['field']==field and r['ticker']==t and r['status'] in ('RETURNED_VALUE','RETURNED_CANDIDATE') for r in report['results']) for t in tickers)}
        for field,tickers in SAMPLES.items()}
    report['actual_requests']=len(report['requests'])
    save()
    print('DIRECT_SOURCE_REPORT=' + json.dumps(report, separators=(',',':')))


if __name__ == '__main__':
    main()
