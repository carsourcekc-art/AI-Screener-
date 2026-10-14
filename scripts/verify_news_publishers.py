#!/usr/bin/env python3
"""Verify original pages from saved discovery; never edits screener snapshots."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'src'))
from collectors.news_ledger import verify_article, canonical_url
from collectors.news_sources import publication_time
from screener.source_runtime import BoundedHttpClient

def save(data):
    target = ROOT / 'outputs/news-publisher-check/report.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix('.tmp')
    temp.write_text(json.dumps(data, indent=2) + '\n')
    temp.replace(target)

def main():
    discovery = json.loads((ROOT / 'docs/evidence/news_provider_combined_discovery_2026-10-14.json').read_text())
    companies = json.loads((ROOT / 'diagnostics/fixtures/keyless_candidates_2026-10-12.json').read_text())['companies']
    names = {r['Ticker']: r['Company'] for r in companies}
    start = publication_time(discovery['window_start_utc'])
    end = publication_time(discovery['window_end_utc'])
    report = {'scope': 'bounded original-publisher verification of saved discovery sample; no production integration', 'window_start_utc': start.isoformat(), 'window_end_utc': end.isoformat(), 'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'articles': [], 'verified_tickers': [], 'limits': {'requests': 32, 'seconds': 150, 'per_request_seconds': 8}}
    pending = {}
    for provider, result in discovery['providers'].items():
        for row in result['articles']:
            if row['eligible_discovery']:
                key = canonical_url(row['url'])
                item = pending.setdefault(key, {'url': row['url'], 'providers': [], 'tickers': []})
                if provider not in item['providers']:
                    item['providers'].append(provider)
                item['tickers'] = sorted(set(item['tickers'] + row['identity_screened_tickers']))
    # A blocked publisher must not suppress checks at unrelated publishers.
    client = BoundedHttpClient(request_limit=32, deadline_seconds=150, timeout_seconds=8, min_interval_seconds=.2, failure_threshold=3, max_body_bytes=2_000_000)
    # Spread bounded checks across issuers rather than spend the entire budget
    # on repeated stories for the first few companies.
    remaining = list(pending.values())
    selected, represented = [], set()
    while remaining and len(selected) < 16:
        item = max(remaining, key=lambda x: len(set(x['tickers']) - represented))
        selected.append(item)
        represented.update(item['tickers'])
        remaining.remove(item)
    report['unselected_unique_urls'] = len(remaining)
    for item in selected:
        record = item | {'verified': False, 'reason': '', 'stories': []}
        try:
            response = client.get(item['url'], timeout=8, allow_redirects=True, headers={'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/132.0.0.0 Safari/537.36', 'Accept': 'text/html,application/xhtml+xml'})
            record['http'] = response.status_code
            record['server'] = response.headers.get('Server', '')
            record['content_type'] = response.headers.get('Content-Type', '')
            if response.status_code >= 400:
                record['failure_excerpt'] = response.text[:120]
            response.raise_for_status()
            for ticker in item['tickers']:
                story, reason = verify_article(response.content, response.url, ticker, names[ticker])
                if story:
                    stamp = publication_time(story['content']['pubDate'])
                    if start <= stamp <= end:
                        record['stories'].append({'ticker': ticker, 'story': story})
                    else:
                        record['reason'] = 'publisher original date outside frozen pilot window'
                else:
                    record['reason'] = reason
            record['verified'] = bool(record['stories'])
        except Exception as e:
            record['reason'] = type(e).__name__
        report['articles'].append(record)
        report['verified_tickers'] = sorted({s['ticker'] for a in report['articles'] for s in a['stories']})
        report['http'] = client.report()
        save(report)
        print(f'Publisher checks: {len(report["articles"])}/{len(pending)}; {len(report["verified_tickers"])}/30 stocks verified; saved', flush=True)
    report['completed'] = True
    save(report)
    print('PUBLISHER_REPORT=' + json.dumps(report, separators=(',', ':')), flush=True)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
