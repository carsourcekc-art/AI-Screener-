"""Bounded SEC candidates. Does not modify screener values."""
import ast
import datetime as dt
import json
import os
from pathlib import Path
import urllib.request

CUTOFF = dt.date(2026, 9, 30)


def latest_instant(payload, namespace, tag, unit):
    records = payload.get('facts', {}).get(namespace, {}).get(tag, {}).get('units', {}).get(unit, [])
    usable = [r for r in records if r.get('end') and r.get('filed')
              and not r.get('start') and r.get('form') in ('10-Q', '10-K')
              and r['filed'] <= CUTOFF.isoformat() and r['end'] <= CUTOFF.isoformat()]
    return max(usable, key=lambda r: (r['end'], r['filed'])) if usable else None


def quick_ratio(payload):
    tags = ['AssetsCurrent', 'LiabilitiesCurrent', 'InventoryNet']
    facts = [latest_instant(payload, 'us-gaap', tag, 'USD') for tag in tags]
    if not all(facts):
        return {'status': 'MISSING_COMPONENT'}
    if len({(r['end'], r['accn']) for r in facts}) != 1:
        return {'status': 'PERIOD_OR_FILING_MISMATCH'}
    if facts[1]['val'] <= 0:
        return {'status': 'INVALID_DENOMINATOR'}
    return {'status': 'OK', 'value': (facts[0]['val'] - facts[2]['val']) / facts[1]['val'],
            'period_end': facts[0]['end'], 'filed': max(r['filed'] for r in facts),
            'source_url': payload['source_url'], 'components': dict(zip(tags, facts))}


def share_candidate(payload):
    for namespace, tag in [('dei', 'EntityCommonStockSharesOutstanding'), ('us-gaap', 'CommonStockSharesOutstanding')]:
        r = latest_instant(payload, namespace, tag, 'shares')
        if r and r['val'] > 0 and (CUTOFF - dt.date.fromisoformat(r['end'])).days <= 120:
            return {'status': 'CANDIDATE_CLASS_BASIS_UNVERIFIED', 'value': r['val'], 'as_of': r['end'], 'tag': tag}
    return {'status': 'NO_FRESH_POINT_IN_TIME_SHARES'}


def run():
    # Execute only the collector's identity expression, never its full screener.
    source = Path('collectors/smcolab_extended.py').read_text()
    assignment = next(n for n in ast.parse(source).body if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == 'SEC_USER_AGENT' for t in n.targets))
    identity = eval(compile(ast.Expression(assignment.value), '<SEC identity>', 'eval'), {'os': os})
    assert 'michaelmt8665@gmail.com' in identity and 'example.com' not in identity
    samples = json.loads(Path(__file__).with_name('financial_samples.json').read_text())
    report = {'benchmark_date': CUTOFF.isoformat(), 'production_numeric_changes': False, 'results': {}}
    for ticker, payload in samples.items():
        report['results'][ticker] = {'quick_ratio': quick_ratio(payload), 'shares': share_candidate(payload)}
    for ticker, expected in [('WTTR', 1.40), ('CRCT', 1.96)]:
        value = report['results'][ticker]['quick_ratio']['value']
        assert abs(value / expected - 1) <= .05
        report['results'][ticker]['quick_ratio']['benchmark'] = expected
        report['results'][ticker]['quick_ratio']['relative_error_pct'] = 100 * (value / expected - 1)
    assert report['results']['SAIC']['quick_ratio']['status'] == 'PERIOD_OR_FILING_MISMATCH'
    assert report['results']['WTTR']['shares']['status'] == 'NO_FRESH_POINT_IN_TIME_SHARES'
    assert report['results']['CRCT']['shares']['value'] == 209369360
    empty = {'facts': {}}
    assert 'value' not in quick_ratio(empty) and 'value' not in share_candidate(empty)
    future = json.loads(json.dumps(samples['CRCT']))
    for ns in future['facts'].values():
        for tag in ns.values():
            for records in tag['units'].values():
                for r in records:
                    r['filed'] = '2099-01-01'
    assert 'value' not in quick_ratio(future) and 'value' not in share_candidate(future)
    report['saved_data_checks'] = 'PASS'
    out = Path('outputs/sec-financial-check')
    out.mkdir(parents=True, exist_ok=True)
    if os.environ.get('SEC_CONTACT_EMAIL'):
        url = samples['WTTR']['source_url']
        request = urllib.request.Request(url, headers={'User-Agent': identity})
        with urllib.request.urlopen(request, timeout=10) as response:
            live = json.load(response)
            report['live_http_status'] = response.status
        assert int(live['cik']) == int(samples['WTTR']['cik'])
        live['source_url'] = url
        (out / 'WTTR_companyfacts.json').write_text(json.dumps(live))
        report['live_WTTR_quick_ratio'] = quick_ratio(live)
        assert abs(report['live_WTTR_quick_ratio']['value'] / 1.40 - 1) <= .05
        report['live_check'] = 'PASS'
    (out / 'report.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    run()
