"""Run with python -m lean_screener.run. No summaries or AI execution."""
import argparse
import csv
import gzip
import hashlib
import json
import os
import re
import sys
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from .fields import (COLUMNS, DATA_FIELDS, META_FIELDS, filter_reasons, group_for,
                     merge_missing, missing, news_columns, number, selected_rows)
from .finviz import (BASE, bucket_news, dilution_page, dilution_values, quote_page,
                     screen_page)
from .sources import (Client, SourceUnavailable, TV_FIELDS, YAHOO_MAP, tradingview, tradingview_universe,
                      yahoo_news, yahoo_quotes)

ROOT = Path(__file__).resolve().parent
UTC = timezone.utc


def iso_now():
    return datetime.now(UTC).isoformat()


def load_cache(path):
    try:
        with gzip.open(path, 'rt', encoding='utf-8') as f:
            cache = json.load(f)
        return cache if cache.get('schema_version') == 1 else {'schema_version': 1, 'tickers': {}}
    except (OSError, ValueError, EOFError):
        return {'schema_version': 1, 'tickers': {}}


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    if path.suffix == '.gz':
        with gzip.open(tmp, 'wt', encoding='utf-8') as f:
            json.dump(data, f, separators=(',', ':'), allow_nan=False)
    else:
        tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')
    tmp.replace(path)


def discover(client, config, limit=0):
    rows, seen, errors = [], set(), []
    expected = None
    start = 1
    while client.remaining() > 1:
        url = BASE + '/screener/stocks?' + urlencode({'v': '152', 'c': config['columns'],
                   'f': config['universe_filters'], 'o': 'ticker', 'r': start})
        try:
            page, total, first, size = screen_page(client.request('FinvizScreen', url))
            if expected is None:
                expected = total
            if first is not None and first != start - 1:
                raise ValueError(f'Pagination mismatch: requested {start}, received {first}')
            fresh = [r for r in page if r.get('Ticker') and r['Ticker'] not in seen]
            if not fresh and len(seen) < (expected or 0):
                raise ValueError('Repeated or empty page before universe completion')
            stamp = iso_now()
            for row in fresh:
                seen.add(row['Ticker'])
                wrapped = {}
                merge_missing(wrapped, row, 'Finviz screener', stamp)
                rows.append(wrapped)
            if limit and len(rows) >= limit:
                return rows[:limit], {'complete': False, 'sample': True, 'reported_total': expected,
                                       'collected': min(limit, len(rows)), 'errors': errors}
            if start - 1 + len(page) >= total:
                break
            start += size
        except (SourceUnavailable, ValueError, KeyError, TypeError) as exc:
            errors.append(str(exc))
            break
    if not limit and (errors or expected is None or len(rows) < expected):
        try:
            backup, backup_total = tradingview_universe(client)
            stamp = iso_now()
            by_ticker = {row['Ticker']: row for row in rows}
            for row in backup:
                current = by_ticker.setdefault(row['Ticker'], {})
                merge_missing(current, row, 'TradingView universe', stamp)
            rows = list(by_ticker.values())
            return rows, {'complete': True, 'sample': False, 'reported_total': backup_total,
                          'collected': len(rows), 'finviz_collected': len(seen),
                          'fallback': 'TradingView universe', 'errors': errors}
        except (SourceUnavailable, ValueError, KeyError, TypeError) as exc:
            errors.append('TradingView universe: ' + str(exc))
    return rows, {'complete': expected is not None and len(rows) >= expected and not errors,
                  'sample': bool(limit), 'reported_total': expected,
                  'collected': len(rows), 'errors': errors}


def fresh_dilution(entry, now, hours):
    try:
        stamp = datetime.fromisoformat(entry['dilution_fetched_at'])
        return 0 <= (now - stamp).total_seconds() < hours * 3600 and isinstance(entry.get('dilution'), dict)
    except (KeyError, TypeError, ValueError):
        return False


def primary_details(client, row, config, cache, now):
    ticker = row['Ticker']
    entry = dict(cache.get(ticker, {}))
    gaps = []
    stories = list(entry.get('news', []))
    if client.remaining() <= config['backup_reserve_seconds']:
        row.update({'_news': stories, '_gaps': ['PRIMARY_DETAIL_BUDGET_EXHAUSTED']})
        return row, entry
    try:
        html = client.request('FinvizQuote', BASE + '/stock?' + urlencode({'t': ticker}))
        stamp = iso_now()
        values, fresh_stories = quote_page(html, now, ticker)
        merge_missing(row, values, 'Finviz quote', stamp)
        stories = fresh_stories + stories
        row['News Status'] = 'FINVIZ_FETCHED'
    except (SourceUnavailable, ValueError, TypeError) as exc:
        gaps.append('Finviz quote: ' + str(exc)[:120])
        row['News Status'] = 'FINVIZ_UNAVAILABLE'
    try:
        if fresh_dilution(entry, now, config['dilution_cache_hours']):
            data, stamp = entry['dilution'], entry['dilution_fetched_at']
            row['Dilution Status'] = 'CACHED_WITH_ORIGINAL_TIME'
        else:
            html = client.request('FinvizDilution', BASE + '/stock?' + urlencode({'t': ticker, 'ty': 'di'}))
            data, stamp = dilution_page(html, ticker), iso_now()
            entry.update(dilution=data, dilution_fetched_at=stamp)
            row['Dilution Status'] = 'FINVIZ_FETCHED'
        merge_missing(row, dilution_values(data), 'Finviz dilution', stamp)
    except (SourceUnavailable, ValueError, KeyError, TypeError) as exc:
        gaps.append('Finviz dilution: ' + str(exc)[:120])
        row['Dilution Status'] = 'UNAVAILABLE'
    row['_news'] = stories
    row['_gaps'] = gaps
    return row, entry


def backup_fields(client, rows, config, manifest):
    # One bulk Yahoo quote request per 100 eligible rows, then TV missing-only.
    yahoo_targets = [r for r in rows if any(missing(r.get(field)) for field, _ in YAHOO_MAP.values())]
    cap = config['yahoo_max_tickers']
    targets = yahoo_targets[:cap]
    manifest['yahoo_tickers_deferred_by_budget'] = max(0, len(yahoo_targets) - cap)
    for start in range(0, len(targets), 100):
        batch = targets[start:start + 100]
        try:
            result = yahoo_quotes(client, [r['Ticker'] for r in batch])
            stamp = iso_now()
            for row in batch:
                merge_missing(row, result.get(row['Ticker'], {}), 'Yahoo quote', stamp)
        except (SourceUnavailable, ValueError, KeyError, TypeError) as exc:
            manifest.setdefault('backup_errors', []).append('Yahoo: ' + str(exc)[:200])
            break
    targets = [r for r in rows if any(missing(r.get(field)) for field, _ in TV_FIELDS.values())]
    for start in range(0, len(targets), 200):
        batch = targets[start:start + 200]
        try:
            result = tradingview(client, batch)
            stamp = iso_now()
            for row in batch:
                merge_missing(row, result.get(row['Ticker'], {}), 'TradingView scanner', stamp)
        except (SourceUnavailable, ValueError, KeyError, TypeError) as exc:
            manifest.setdefault('backup_errors', []).append('TradingView: ' + str(exc)[:200])
            break


def finalize_news(row, config, now):
    stories = row.pop('_news', [])
    buckets = bucket_news(stories, now, config['news_weeks'], config['news_per_week'])
    row.update(buckets)
    row['News Weeks Covered'] = len({c.split()[1] for c in buckets})
    if row['News Status'] == 'FINVIZ_FETCHED':
        row['News Status'] = 'AVAILABLE' if buckets else 'NO_DATED_NEWS_OBSERVED'
    elif buckets:
        row['News Status'] = ('YAHOO_RECOVERY_WITH_FINVIZ_GAP' if row.get('_yahoo_news_fresh')
                              else 'CACHED_NEWS_WITH_FETCH_GAP')
    matches = []
    patterns = {'Shelf': r'\bshelf\b', 'ATM': r'\bat.the.market\b|\bATM\b',
                'Offering': r'\boffering\b|registered direct|private placement',
                'Warrants': r'\bwarrants?\b', 'Shares Issued': r'\bshares issued\b|\bissued .*shares\b'}
    for story in stories:
        if not bucket_news([story], now, config['news_weeks'], 1):
            continue
        tags = [tag for tag, pattern in patterns.items() if re.search(pattern, story.get('title', ''), re.I)]
        if tags:
            matches.append({**story, 'tags': tags})
    # A headline match is not a verified filing or completed issuance.
    row['Offering/Dilution News Flag'] = 'MATCH' if matches else 'NO_MATCH_OBSERVED'
    row['Financing News Matches JSON'] = json.dumps(matches, separators=(',', ':'))
    return stories


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction='ignore')
        writer.writeheader()
        for i, row in enumerate(rows, 1):
            writer.writerow({key: i if key == 'No.' else 'NA' if missing(row.get(key)) else row[key]
                             for key in COLUMNS})
    with path.open('rb') as src, gzip.open(str(path) + '.gz', 'wb') as dst:
        import shutil
        shutil.copyfileobj(src, dst)


def export(rows, config, output, manifest):
    chosen = selected_rows(rows, config['selection'], config['selection_limit'])
    chosen_tickers = {r['Ticker'] for r in chosen}
    for row in rows:
        row['Selected'] = row['Ticker'] in chosen_tickers
        row['Filter Exclusions'] = ';'.join(filter_reasons(row, config['selection']))
        row['Field Sources JSON'] = json.dumps(row.get('_sources', {}), separators=(',', ':'))
        row['Missing Fields'] = ';'.join(c for c in DATA_FIELDS if c != 'No.' and missing(row.get(c)))
        row['Optional Gaps'] = ';'.join(row.get('_gaps', []))
        row['Collection Status'] = 'WITH_GAPS' if row['Missing Fields'] or row['Optional Gaps'] else 'POPULATED'
    write_csv(output / 'universe.csv', rows)
    write_csv(output / 'selected_500.csv', chosen)
    counts = {}
    for group in config['market_cap_groups']:
        group_rows = [r for r in rows if r['Market Cap Group'] == group]
        group_selected = selected_rows(group_rows, config['selection'], config['group_selection_limits'][group])
        write_csv(output / f'{group}_universe.csv', group_rows)
        write_csv(output / f'{group}_selected.csv', group_selected)
        counts[group] = {'universe': len(group_rows), 'selected': len(group_selected)}
    coverage = {field: sum(not missing(r.get(field)) for r in rows) for field in DATA_FIELDS if field != 'No.'}
    manifest.update(universe_rows=len(rows), selected_rows=len(chosen), market_cap_groups=counts,
                    news_status_counts=dict(Counter(r.get('News Status', 'NOT_ATTEMPTED') for r in rows)),
                    dilution_status_counts=dict(Counter(r.get('Dilution Status', 'NOT_ATTEMPTED') for r in rows)),
                    field_coverage=coverage, files={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                                   for p in output.glob('*.csv.gz')})
    save_json(output / 'manifest.json', manifest)


def validate_config(config):
    for key, lo, hi in [('news_weeks', 1, 4), ('news_per_week', 1, 2), ('workers', 1, 8),
                        ('selection_limit', 1, 500), ('max_runtime_seconds', 30, 7200),
                        ('max_requests', 1, 20000), ('yahoo_max_tickers', 0, 10000)]:
        value = config.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
            raise ValueError(f'Invalid {key}')
    if config['request_spacing_seconds'] < 0.1 or config['request_timeout_seconds'] > 30:
        raise ValueError('Invalid request budget')
    for name, (low, high) in config['market_cap_groups'].items():
        if not re.fullmatch(r'[a-z_]+', name) or low < 0 or high <= low:
            raise ValueError('Invalid market cap group')
    return config


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default=str(ROOT / 'config.json'))
    parser.add_argument('--sample', type=int, default=0, help='Zero for full universe')
    parser.add_argument('--run-id')
    parser.add_argument('--output-root', default='outputs/lean')
    parser.add_argument('--cache', default='lean_screener/cache/state.json.gz')
    parser.add_argument('--news-weeks', type=int, choices=range(1, 5))
    args = parser.parse_args(argv)
    config = json.loads(Path(args.config).read_text())
    if args.news_weeks:
        config['news_weeks'] = args.news_weeks
    validate_config(config)
    if args.sample < 0:
        parser.error('sample must be nonnegative')
    now = datetime.now(UTC)
    run_id = args.run_id or now.strftime('%Y%m%dT%H%M%SZ') + '_' + uuid.uuid4().hex[:8]
    if not re.fullmatch(r'[A-Za-z0-9_]{1,100}', run_id):
        parser.error('Invalid run ID')
    output = Path(args.output_root) / run_id
    output.mkdir(parents=True, exist_ok=False)
    manifest = {'schema_version': 1, 'run_id': run_id, 'started_at': now.isoformat(),
                'status': 'RUNNING', 'sample_limit': args.sample, 'settings': config,
                'code_sha': os.environ.get('GITHUB_SHA'), 'summaries_enabled': False}
    save_json(output / 'manifest.json', manifest)
    client = Client(config)
    cache_path = Path(args.cache)
    cache = load_cache(cache_path)
    rows, discovery = discover(client, config, args.sample)
    manifest['discovery'] = discovery
    for row in rows:
        row.update({'Snapshot At': now.isoformat(), 'Run ID': run_id,
                    'News Status': 'NOT_ATTEMPTED', 'Dilution Status': 'NOT_ATTEMPTED'})
    # Durable broad checkpoint before optional per-ticker pages or backups.
    save_json(output / 'checkpoint.json.gz', {'rows': rows, 'phase': 'UNIVERSE_COLLECTED'})
    save_json(output / 'manifest.json', manifest)
    checkpoint_rows = {r['Ticker']: json.loads(json.dumps(r)) for r in rows}
    completed = 0
    with ThreadPoolExecutor(max_workers=config['workers']) as pool:
        pending = {pool.submit(primary_details, client, row, config, cache['tickers'], now): row for row in rows}
        for future in as_completed(pending):
            original = pending[future]
            try:
                _, entry = future.result()
                cache['tickers'][original['Ticker']] = entry
            except Exception as exc:
                original.setdefault('_gaps', []).append('DETAIL_WORKER_FAILED:' + type(exc).__name__)
            checkpoint_rows[original['Ticker']] = json.loads(json.dumps(original))
            completed += 1
            if completed % 100 == 0:
                save_json(output / 'checkpoint.json.gz', {'rows': list(checkpoint_rows.values()), 'phase': 'PRIMARY_DETAILS', 'completed': completed})
                save_json(cache_path, cache)
    backup_fields(client, rows, config, manifest)
    yahoo_news_requests = 0
    for row in rows:
        current = bucket_news(row.get('_news', []), now, config['news_weeks'], config['news_per_week'])
        # Only request Yahoo RSS when at least one requested week lacks two stories.
        if len(current) < config['news_weeks'] * config['news_per_week'] * 3 and yahoo_news_requests < config['yahoo_news_max_tickers']:
            try:
                row.setdefault('_news', []).extend(yahoo_news(client, row['Ticker']))
                row['_yahoo_news_fresh'] = True
                yahoo_news_requests += 1
            except Exception as exc:
                # Optional RSS cannot prevent export. Stop retries after a source failure.
                manifest['yahoo_news_error'] = str(exc)[:200]
                yahoo_news_requests = config['yahoo_news_max_tickers']
        stories = finalize_news(row, config, now)
        kept = []
        seen = set()
        for story in stories:
            try:
                stamp = datetime.fromisoformat(story['published_at'])
                if stamp.tzinfo and timedelta(0) <= now - stamp <= timedelta(days=42):
                    key = story['url']
                    if key not in seen:
                        kept.append(story)
                        seen.add(key)
            except (ValueError, TypeError, KeyError):
                continue
        cache['tickers'].setdefault(row['Ticker'], {})['news'] = kept
        row['Market Cap Group'] = group_for(row, config['market_cap_groups'])
    manifest.update(status='SAMPLE_WITH_GAPS' if args.sample else 'COMPLETE_WITH_GAPS' if discovery['complete'] else 'PARTIAL_UNIVERSE',
                    finished_at=iso_now(), requests=dict(client.stats), source_errors=client.errors,
                    blocked_sources=sorted(client.blocked))
    if not rows:
        manifest['status'] = 'FAILED_NO_UNIVERSE'
    export(rows, config, output, manifest)
    save_json(cache_path, cache)
    checkpoint = output / 'checkpoint.json.gz'
    if rows:
        checkpoint.unlink(missing_ok=True)
    print(json.dumps({'run_id': run_id, 'status': manifest['status'], 'universe': len(rows),
                      'selected': manifest['selected_rows'], 'output': str(output)}))
    return 0 if rows and (args.sample or discovery['complete']) else 2


if __name__ == '__main__':
    sys.exit(main())
