"""Compare four candidate fields on 60 tickers; never write production files."""
import collections
import json
from pathlib import Path
import time
import probe

probe.OUT = Path('outputs/public-source-trials-60')
FIELDS = ['Shares Float', 'EPS Growth This Year', 'EPS Surprise', 'Revenue Surprise']


def growth(actual, forecast):
    a, f = probe.numeric(actual), probe.numeric(forecast)
    if a is None or f is None or a == 0:
        return None
    return 100 * (f - a) / abs(a)


def check(ticker, field, candidate, reference, fetched_at):
    a, b = probe.numeric(candidate), probe.numeric(reference)
    result = {'ticker': ticker, 'field': field, 'candidate': a, 'benchmark': b,
              'source': 'TradingView scanner', 'retrieved_at': fetched_at,
              'benchmark_session': '2026-09-29', 'production_approved': False,
              'definition_verified': False, 'source_missing': a is None,
              'benchmark_missing': b is None}
    if a is None or b is None:
        result['status'] = ('both_missing' if a is None and b is None else
                            'source_missing' if a is None else 'benchmark_missing')
        result['conflict'] = False
        return result
    delta = a - b
    relative = abs(delta / b) * 100 if b else None
    result.update(difference=delta, relative_difference_percent=relative,
                  difference_unit='millions_of_shares' if field == 'Shares Float' else 'percentage_points',
                  exact_at_displayed_precision=round(a, 2) == round(b, 2))
    # Thresholds fixed before live retrieval; identical to first five-ticker trial.
    close = (abs(delta) <= 0.005 or (relative is not None and relative <= 1)) if field == 'Shares Float' else abs(delta) <= 0.1
    result['status'] = ('exact_rounded' if result['exact_at_displayed_precision'] else
                        'close' if close else 'conflicting')
    result['conflict'] = not close
    return result


def main():
    started = time.monotonic()
    benchmark = json.loads(Path(__file__).with_name('benchmark60.json').read_text())
    tickers = list(benchmark['rows'])
    assert len(tickers) == 60 and len(set(tickers)) == 60
    probe.save('benchmark60.json', benchmark)
    symbols = [f'{exchange}:{ticker}' for ticker in tickers for exchange in ('NASDAQ', 'NYSE', 'AMEX')]
    cols = list(probe.COLUMNS) + ['exchange', 'is_primary']
    payload = {'symbols': {'tickers': symbols, 'query': {'types': []}},
               'columns': cols, 'range': [0, len(symbols)], 'options': {'lang': 'en'},
               'filter': [{'left': 'is_primary', 'operation': 'equal', 'right': True}]}
    res = probe.request('https://scanner.tradingview.com/america/scan', payload,
                        {'Origin': 'https://www.tradingview.com', 'Referer': 'https://www.tradingview.com/'})
    probe.save('tradingview_raw.json', {'columns': cols, 'payload': payload, 'response': res})
    if res['status'] != 'retrieved':
        probe.save('report.json', {'status': 'source_request_failed', 'http_status': res.get('http_status'),
                                  'error_type': res.get('error_type'), 'query_error': res.get('query_error')})
        raise SystemExit('Source request failed; see saved evidence')
    grouped = collections.defaultdict(list)
    for record in res['data'].get('data', []):
        ticker = record['s'].split(':', 1)[1]
        if ticker in benchmark['rows']:
            grouped[ticker].append({'source_symbol': record['s'], **dict(zip(cols, record['d']))})
    mapped = {t: records[0] for t, records in grouped.items() if len(records) == 1}
    duplicates = [t for t, records in grouped.items() if len(records) > 1]
    checks = []
    for ticker in tickers:
        actual = mapped.get(ticker, {})
        base = benchmark['rows'][ticker]
        shares = probe.numeric(actual.get('float_shares_outstanding_current'))
        candidates = {'Shares Float': shares / 1e6 if shares is not None else None,
                      'EPS Growth This Year': growth(actual.get('earnings_per_share_fy'), actual.get('earnings_per_share_forecast_next_fy')),
                      'EPS Surprise': actual.get('eps_surprise_percent_fq'),
                      'Revenue Surprise': actual.get('revenue_surprise_percent_fq')}
        columns = {'Shares Float': 'float_shares_outstanding_current',
                   'EPS Growth This Year': ['earnings_per_share_fy', 'earnings_per_share_forecast_next_fy'],
                   'EPS Surprise': 'eps_surprise_percent_fq', 'Revenue Surprise': 'revenue_surprise_percent_fq'}
        for field in FIELDS:
            row = check(ticker, field, candidates[field], base[field], res['retrieved_at'])
            row.update(source_field=columns[field], source_symbol=actual.get('source_symbol'),
                       currency=actual.get('currency'), fiscal_period_fy=actual.get('fiscal_period_fy'),
                       fiscal_period_end_fq=actual.get('fiscal_period_end_fq'),
                       fiscal_period_end_fy=actual.get('fiscal_period_end_fy'),
                       earnings_release_trading_date_fq=actual.get('earnings_release_trading_date_fq'),
                       benchmark_earnings_date=base['Earnings Date'],
                       source_actual_annual_eps=actual.get('earnings_per_share_fy') if field == 'EPS Growth This Year' else None,
                       source_forecast_annual_eps=actual.get('earnings_per_share_forecast_next_fy') if field == 'EPS Growth This Year' else None)
            checks.append(row)
    probe.save('tradingview_values.json', mapped)
    probe.save('comparison.json', checks)
    summary = {}
    for field in FIELDS:
        rows = [r for r in checks if r['field'] == field]
        comparable = [r for r in rows if 'difference' in r]
        summary[field] = {'requested': len(rows), 'source_available': sum(not r['source_missing'] for r in rows),
                          'benchmark_available': sum(not r['benchmark_missing'] for r in rows),
                          'comparable': len(comparable), 'status_counts': dict(collections.Counter(r['status'] for r in rows)),
                          'max_absolute_difference': max((abs(r['difference']) for r in comparable), default=None)}
    report = {'status': 'completed', 'requested_tickers': 60, 'returned_unique_tickers': len(mapped),
              'missing_tickers': [t for t in tickers if t not in mapped], 'ambiguous_tickers': duplicates,
              'comparison_count': len(checks), 'field_summary': summary,
              'retrieved_at': res['retrieved_at'], 'source_elapsed_seconds': res['elapsed_seconds'],
              'elapsed_seconds': round(time.monotonic() - started, 3),
              'scope': '60-ticker diagnostic; production unchanged; benchmark-only Finviz export',
              'timing_warning': 'Current source vs Sep 29 export; changes since benchmark may affect comparison.',
              'fixed_tolerances': {'Shares Float': 'Within 1% or displayed rounding', 'percentage_fields': 'Within 0.1 percentage points'}}
    probe.save('report.json', report)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
