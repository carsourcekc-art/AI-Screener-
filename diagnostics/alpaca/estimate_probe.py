"""Six-request read-only estimates probe; never imports production collectors."""
import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SYMBOLS = ('LTRX', 'FEIM', 'SAIC')
MAX_BYTES = 1_000_000
HEADERS = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json',
           'Origin': 'https://www.nasdaq.com', 'Referer': 'https://www.nasdaq.com/'}


def number(value):
    if isinstance(value, dict):
        value = value.get('raw')
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def date_value(value):
    if isinstance(value, dict):
        value = value.get('raw')
    if isinstance(value, int):
        try:
            return datetime.fromtimestamp(value, timezone.utc).date().isoformat()
        except (ValueError, OverflowError, OSError):
            return None
    if isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return value
    return None


def yahoo_evidence(payload):
    """Keep only expected numeric facts and fiscal labels, not arbitrary bodies."""
    results = payload.get('quoteSummary', {}).get('result') or []
    if not results or not isinstance(results[0], dict):
        return {'trends': [], 'eps_history': [], 'reported_revenue': []}
    data = results[0]
    trends = []
    for item in data.get('earningsTrend', {}).get('trend', []):
        period = item.get('period')
        if period not in ('0q', '+1q', '0y', '+1y', '+5y', '-5y'):
            continue
        trend = {'period': period, 'fiscal_end_date': date_value(item.get('endDate')),
                 'provider_growth': number(item.get('growth'))}
        for name, fields in {'earningsEstimate': ('avg', 'low', 'high', 'yearAgoEps', 'numberOfAnalysts', 'growth'),
                             'revenueEstimate': ('avg', 'low', 'high', 'yearAgoRevenue', 'numberOfAnalysts', 'growth')}.items():
            entry = item.get(name) or {}
            trend[name] = {field: number(entry.get(field)) for field in fields}
        trends.append(trend)
    history = [{'fiscal_end_date': date_value(item.get('quarter')),
                **{field: number(item.get(field)) for field in ('epsActual', 'epsEstimate', 'epsDifference', 'surprisePercent')}}
               for item in data.get('earningsHistory', {}).get('history', [])]
    revenue = [{'fiscal_end_date': date_value(item.get('endDate')),
                'totalRevenue': number(item.get('totalRevenue')), 'basis': 'reported_statement_GAAP_or_IFRS'}
               for item in data.get('incomeStatementHistoryQuarterly', {}).get('incomeStatementHistory', [])]
    return {'trends': trends, 'eps_history': history, 'reported_revenue': revenue}


def yahoo_findings(evidence):
    annual = [item for item in evidence['trends'] if item['period'] in ('0y', '+1y')]
    # A fiscal end-date equality alone doesn't establish GAAP/non-GAAP compatibility.
    candidates = []
    for actual in evidence['reported_revenue']:
        for estimate in evidence['trends']:
            if (actual['fiscal_end_date'] and actual['fiscal_end_date'] == estimate['fiscal_end_date']
                    and estimate['period'] in ('0q', '+1q')):
                candidates.append({'fiscal_end_date': actual['fiscal_end_date'],
                                   'actual_revenue': actual['totalRevenue'],
                                   'consensus_revenue': estimate['revenueEstimate']['avg'],
                                   'status': 'same_date_candidate_basis_and_estimate_vintage_unverified',
                                   'revenue_surprise_pct': None})
    return {'annual_eps_estimates': annual,
            'provider_eps_surprises': evidence['eps_history'],
            'same_period_revenue_candidates': candidates,
            'verified_revenue_surprise_pct': None,
            'note': 'Forecast revenue growth is not revenue surprise. Do not compare reported GAAP revenue with an unknown consensus basis.'}


def nasdaq_evidence(payload):
    data = payload.get('data') or {}
    result = {}
    allowed = ('fiscalEnd', 'consensusEPSForecast', 'highEPSForecast', 'lowEPSForecast',
               'noOfEstimates', 'eps', 'forecast', 'yearAgoEPS', 'yearAgoEps', 'fiscalYear', 'fiscalQuarter')
    for name in ('quarterlyForecast', 'yearlyForecast'):
        table = data.get(name) or {}
        rows = table.get('rows') or [] if isinstance(table, dict) else []
        clean = []
        for row in rows[:12]:
            item = {}
            for field in allowed:
                value = row.get(field)
                if isinstance(value, str) and re.fullmatch(r'[0-9A-Za-z., /%+()$-]{1,40}', value):
                    item[field] = value
                elif number(value) is not None:
                    item[field] = value
            if item:
                clean.append(item)
        result[name] = clean
    return result


def fmp_evidence(payload):
    if not isinstance(payload, list):
        return {'records': []}
    records = []
    for item in payload[:8]:
        if not isinstance(item, dict):
            continue
        record = {field: number(item.get(field)) for field in ('epsActual', 'epsEstimated', 'revenueActual', 'revenueEstimated')}
        record['provider_record_date'] = date_value(item.get('date'))
        record['fiscal_period_end'] = None
        record['status'] = 'paired_provider_record_fiscal_period_and_basis_unverified'
        record['verified_revenue_surprise_pct'] = None
        records.append(record)
    return {'records': records}


def fetch_json(url, opener):
    # URLs and exception/provider text are never persisted or printed: FMP key is in query.
    try:
        with opener(Request(url, headers=HEADERS), timeout=8) as response:
            raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                return None, {'status': 'response_too_large'}
            payload = json.loads(raw)
            return payload, {'status': 'http_success', 'http_status': getattr(response, 'status', 200)}
    except HTTPError as error:
        return None, {'status': 'http_error', 'http_status': error.code}
    except (URLError, TimeoutError, OSError):
        return None, {'status': 'network_error_or_timeout'}
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None, {'status': 'invalid_json'}


def run_probe(out_dir, opener=urlopen):
    """Return report dict, save estimate_report.json and estimate_evidence.json.

    Three fixed symbols, six requests maximum, eight-second socket timeouts;
    no retries/pagination/production imports. Evidence is a safe field whitelist.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fmp_key = os.environ.get('FMP_API_KEY')
    report = {'retrieved_at': datetime.now(timezone.utc).isoformat(), 'production_changed': False,
              'request_limit': 6, 'requests_made': 0, 'fmp_key_present': bool(fmp_key), 'rows': [],
              'notes': ['Current forecast observation, not historical September 29 evidence.',
                        'Fiscal-year estimates are labeled separately from quarterly estimates.',
                        'No calculated revenue surprise without verified fiscal period, basis and consensus vintage.']}
    evidence = []
    for symbol in SYMBOLS:
        query = urlencode({'modules': 'earningsTrend,earningsHistory,incomeStatementHistoryQuarterly'})
        payload, status = fetch_json('https://query1.finance.yahoo.com/v10/finance/quoteSummary/' + symbol + '?' + query, opener)
        report['requests_made'] += 1
        safe = None
        if payload is not None:
            try:
                safe = yahoo_evidence(payload)
            except (TypeError, AttributeError, KeyError, ValueError):
                status['status'] = 'unexpected_schema'
        found = yahoo_findings(safe) if safe is not None else {}
        report['rows'].append({'ticker': symbol, 'source': 'Yahoo quoteSummary', **status, **found,
                               'data_available': bool(safe and any(safe.values()))})
        evidence.append({'ticker': symbol, 'source': 'Yahoo quoteSummary', **status, 'safe_raw_fields': safe})
        if fmp_key:
            url = 'https://financialmodelingprep.com/stable/earnings?' + urlencode({'symbol': symbol, 'apikey': fmp_key, 'limit': 8})
            provider, parser = 'FMP stable earnings', fmp_evidence
        else:
            url = 'https://api.nasdaq.com/api/analyst/' + symbol + '/earnings-forecast'
            provider, parser = 'Nasdaq earnings forecast', nasdaq_evidence
        payload, status = fetch_json(url, opener)
        report['requests_made'] += 1
        safe = None
        if payload is not None:
            try:
                safe = parser(payload)
            except (TypeError, AttributeError, KeyError, ValueError):
                status['status'] = 'unexpected_schema'
        report['rows'].append({'ticker': symbol, 'source': provider, **status,
                               'data_available': bool(safe and any(safe.values())),
                               'findings': safe,
                               'verified_revenue_surprise_pct': None})
        evidence.append({'ticker': symbol, 'source': provider, **status, 'safe_raw_fields': safe})
    report['status'] = 'completed_with_data' if any(row['data_available'] for row in report['rows']) else 'completed_no_usable_data'
    (out / 'estimate_evidence.json').write_text(json.dumps(evidence, indent=2, allow_nan=False))
    (out / 'estimate_report.json').write_text(json.dumps(report, indent=2, allow_nan=False))
    return report


if __name__ == '__main__':
    result = run_probe(os.environ.get('ALPACA_TRIAL_OUTPUT', 'outputs/alpaca-trial'))
    print(json.dumps({'status': result['status'], 'requests_made': result['requests_made']}))
