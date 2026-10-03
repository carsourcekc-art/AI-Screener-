"""20 bounded SEC requests; benchmark candidates, never run the screener."""
import json
import os
from pathlib import Path
import sys
import time
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from collectors.sec_fields import sec_quick_ratio

out = Path('outputs/sec-broad-check')
out.mkdir(parents=True, exist_ok=True)
sample = json.loads(Path(__file__).with_name('broad_sample.json').read_text())
deadline = time.monotonic() + 75
report = {'benchmark_date': '2026-09-30', 'sample_size': len(sample), 'results': []}
for row in sample:
    ticker = row['ticker']
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{row['cik']:010d}.json"
    result = {**row, 'source_url': url, 'fetched_at_utc': datetime.now(timezone.utc).isoformat()}
    try:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('budget exhausted')
        req = urllib.request.Request(url, headers={'User-Agent': 'AI-Screener/1.0 ' + os.environ['SEC_CONTACT_EMAIL']})
        with urllib.request.urlopen(req, timeout=min(5, remaining)) as response:
            payload = json.load(response)
            result['http_status'] = response.status
        assert int(payload['cik']) == row['cik']
        (out / (ticker + '_companyfacts.json')).write_text(json.dumps(payload))
        candidate = sec_quick_ratio(payload, report['benchmark_date'])
        result['candidate'] = candidate
        if candidate.get('value') is not None:
            benchmark = row['finviz_quick_ratio']
            result['relative_error_pct'] = 100 * (candidate['value'] / benchmark - 1) if benchmark else None
            result['close'] = abs(candidate['value'] - benchmark) <= max(.005, abs(benchmark) * .05)
            result['previous_close'] = abs(row['github_quick_ratio'] - benchmark) <= max(.005, abs(benchmark) * .05)
    except Exception as exc:
        result['status'] = type(exc).__name__
        result['error'] = str(exc)[:150]
    report['results'].append(result)
    time.sleep(.2)

usable = [r for r in report['results'] if 'close' in r]
report['comparable'] = len(usable)
report['candidate_close'] = sum(r['close'] for r in usable)
report['previous_close_on_same_sample'] = sum(r['previous_close'] for r in usable)
report['missing_or_rejected'] = len(sample) - len(usable)
report['elapsed_seconds'] = round(75 - (deadline - time.monotonic()), 2)
(out / 'report.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
assert report['comparable'] > 0, 'No usable SEC candidates'
