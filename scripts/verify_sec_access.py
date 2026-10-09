"""Three bounded SEC access checks from the actual runner; no screener values.

The fixed issuers are diagnostic examples, never production ticker overrides.
No response bodies, contact addresses, or raw exception messages are emitted.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collectors.insider_access import validate_ownership_xml


PROBES = (
    ('submission_index', 903651,
     'https://data.sec.gov/submissions/CIK0000903651.json'),
    ('submission_index', 1611115,
     'https://data.sec.gov/submissions/CIK0001611115.json'),
    ('ownership_xml', 1611115,
     'https://www.sec.gov/Archives/edgar/data/1611115/000161071726000292/form4.xml'),
)


def probe_sec_access(*, http=requests, monotonic=time.monotonic, budget_seconds=20.):
    deadline = monotonic() + budget_seconds
    identity = os.environ.get('SEC_USER_AGENT', '').strip() or (
        'AI-Screener/1.0 ' + os.environ.get('SEC_CONTACT_EMAIL', 'michaelmt8665@gmail.com').strip())
    rows = []
    for kind, cik, url in PROBES:
        row = {'kind': kind, 'cik': cik, 'url': url}
        started = monotonic()
        remaining = deadline - started
        if remaining <= 0:
            rows.append({**row, 'result': 'budget_exhausted'})
            continue
        try:
            response = http.get(url, headers={'User-Agent': identity,
                                             'Accept-Encoding': 'gzip, deflate'},
                                timeout=min(6., remaining))
            row['http_status'] = response.status_code
            if not response.ok:
                row['result'] = 'http_failed'
            elif kind == 'submission_index':
                payload = response.json()
                recent = payload.get('filings', {}).get('recent', {})
                required = ('form', 'accessionNumber', 'primaryDocument', 'filingDate')
                arrays = [recent.get(key) for key in required]
                valid = (int(payload.get('cik', 0)) == cik
                         and all(isinstance(value, list) for value in arrays)
                         and len({len(value) for value in arrays}) == 1)
                row['result'] = 'verified_index' if valid else 'invalid_index'
            else:
                validate_ownership_xml(response.text, cik)
                row['result'] = 'verified_xml'
        except Exception as exc:
            row['result'] = 'request_or_validation_failed'
            row['error_type'] = type(exc).__name__
        row['elapsed_seconds'] = round(max(0., monotonic() - started), 3)
        rows.append(row)
    return {'schema_version': 1, 'captured_at_utc': datetime.now(timezone.utc).isoformat(),
            'request_limit': len(PROBES), 'budget_seconds': budget_seconds,
            'diagnostic_only': True, 'probes': rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = probe_sec_access()
    text = json.dumps(result, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    print(text, end='')


if __name__ == '__main__':
    main()
