#!/usr/bin/env python3
"""Bounded real news-stage launch on diagnostic candidates, without prices/picks."""
from datetime import datetime, timezone
import json
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'src'))
import pandas as pd
from collectors.keyless_fields import enrich_keyless_news, checkpoint
from scripts.verify_news_providers import TICKERS

def main():
    fixture = json.loads((ROOT / 'diagnostics/fixtures/keyless_candidates_2026-10-12.json').read_text())
    mapping = {x['Ticker']: x for x in fixture['companies']}
    frame = pd.DataFrame([{'Ticker': t, 'Company': mapping[t]['Company'], 'Current Filter Match': True} for t in TICKERS])
    cutoff = datetime.now(timezone.utc)
    os.environ['SCREENER_KEYED_NEWS'] = '1'
    output = ROOT / 'outputs/news-integration-check'
    result, stage = enrich_keyless_news(frame, cache_dir=output / 'cache', cutoff=cutoff,
        keyword_groups={}, stage_seconds=120, request_limit=80)
    columns = [x for x in ['Ticker', 'News Title', 'News URL', 'News Published At', 'News Source Method', 'News Status', 'News Keyless Status', 'News Keyless Pending'] if x in result]
    records = result[columns].where(result[columns].notna(), None).to_dict('records')
    report = {'scope': 'real integrated news stage on fixed diagnostic membership; no prices, frozen picks or production snapshot', 'cutoff_utc': cutoff.isoformat(), 'stage': stage, 'rows': records}
    checkpoint(output / 'report.json', report)
    print('NEWS_INTEGRATION_REPORT=' + json.dumps(report, separators=(',', ':')), flush=True)
    provider = output / 'cache/keyed_news_discovery_report.json'
    if provider.exists():
        print('INTEGRATED_PROVIDER_REPORT=' + provider.read_text().replace('\n', ''), flush=True)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
