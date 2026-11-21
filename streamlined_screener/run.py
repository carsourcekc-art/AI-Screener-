"""Run manually with: python -m streamlined_screener.run --universe-limit 100."""
import argparse
import copy
import json
import os
import signal
import shutil
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import sources
from .http import Client, SourceError, utcnow
from .intraday import calculate
from .model import CONFIG, ROOT, broad_eligible, finviz_values, select, tv_row
from .output import save


def run(out, config, client=None):
    client = client or Client(out, config)
    cutoff = datetime.now(timezone.utc)
    broad, selected, errors = [], [], []
    status = {'schema_version': 2, 'started_at': cutoff.isoformat(), 'status': 'RUNNING',
              'phase': 'STARTING', 'settings': config, 'errors': errors,
              'selection_definition': config['selection_note'],
              'provider_equivalence': 'Not assumed. See field definitions and comparison notes.'}

    def checkpoint(phase):
        status.update(client.report())
        status['collection_errors'] = list(errors)
        status['phase'], status['updated_at'] = phase, utcnow()
        save(out, broad, selected, status)

    def error(source, exc):
        # No response bodies, request headers or credentials in error logs.
        errors.append({'source': source, 'reason': type(exc).__name__ + ': ' + str(exc)[:160]})

    def enrich(row):
        result = {'Ticker': row['Ticker']}
        try:
            chart, observed = sources.yahoo_chart(client, row['Ticker'])
            result.update(calculate(chart, datetime.now(timezone.utc)))
            result['Yahoo Observed At'] = observed
        except Exception as exc:
            if not isinstance(exc, SourceError):
                client.fail('Yahoo', 'Invalid chart response')
            result['Yahoo Status'] = 'SOURCE_UNAVAILABLE'
        if config['news_enabled']:
            try:
                stories, observed = sources.yahoo_news(client, row['Ticker'])
                result.update(sources.news_columns(stories, cutoff))
                result['News Observed At'] = observed
                result['News Status'] = 'OK' if any(k.endswith('Title') for k in result) else 'NO_QUALIFYING_RSS_ITEMS'
            except Exception as exc:
                if not isinstance(exc, SourceError):
                    client.fail('Yahoo', 'Invalid RSS response')
                result['News Status'] = 'SOURCE_UNAVAILABLE'
        else:
            result['News Status'] = 'DISABLED'
        return result

    interrupted = False
    try:
        checkpoint('STARTING')
        for name in ('tradingview_fields.json', 'finviz_fields.json', 'FIELD_NOTES.md'):
            if (ROOT / name).exists():
                shutil.copyfile(ROOT / name, out / name)
        offset, seen, last_page = 0, set(), None
        while offset < config['universe_limit']:
            count = min(config['page_size'], config['universe_limit'] - offset)
            data, observed = sources.tradingview_page(client, config, offset, count)
            status['tradingview_provider_total'] = data['totalCount']
            items = data['data']
            if not items:
                if offset < data['totalCount']:
                    raise SourceError('TradingView pagination ended before reported total')
                break
            signature = tuple(item.get('s') for item in items)
            if signature == last_page:
                raise SourceError('TradingView repeated a page')
            last_page = signature
            for item in items:
                raw = tv_row(item, observed)
                symbol = raw['_symbol']
                if broad_eligible(raw) and symbol and symbol not in seen:
                    seen.add(symbol)
                    broad.append(raw)
            offset += len(items)
            checkpoint('TRADINGVIEW')
            if offset >= data['totalCount']:
                break
        status['universe_capped'] = status.get('tradingview_provider_total', 0) > offset
        status['tradingview_rows_scanned'] = offset
    except (Exception, KeyboardInterrupt) as exc:
        error('TradingView', exc)
        interrupted = isinstance(exc, KeyboardInterrupt)
    try:
        if not interrupted:
            selected = select(broad, config)
            status['selection_shortfall'] = max(0, config['selection_limit'] - len(selected))
            checkpoint('SELECTED')
            for start in range(0, len(selected), config['finviz_page_size']):
                batch = selected[start:start + config['finviz_page_size']]
                try:
                    rows, observed = sources.finviz_page(client, [row['Ticker'] for row in batch], config)
                    by_ticker = {row['Ticker']: row for row in batch}
                    found = set()
                    for item in rows:
                        values = finviz_values(item)
                        ticker = values.pop('Ticker', None)
                        if ticker not in by_ticker:
                            continue
                        by_ticker[ticker].update(values)
                        by_ticker[ticker].update({'Finviz Status': 'OK', 'Finviz Observed At': observed})
                        found.add(ticker)
                    for row in batch:
                        if row['Ticker'] not in found:
                            row.update({'Finviz Status': 'NOT_RETURNED', 'Finviz Observed At': observed})
                except Exception as exc:
                    error('Finviz', exc)
                    for row in batch:
                        row['Finviz Status'] = 'REQUEST_FAILED'
                    for row in selected[start + len(batch):]:
                        row['Finviz Status'] = 'NOT_ATTEMPTED_SOURCE_STOPPED'
                    break
                finally:
                    checkpoint('FINVIZ')
            # Bounded batches keep at most four requests in flight and checkpoint every 20 stocks.
            with ThreadPoolExecutor(max_workers=config['workers']) as pool:
                for start in range(0, len(selected), 20):
                    batch = selected[start:start + 20]
                    for row, result in zip(batch, pool.map(enrich, batch)):
                        row.update(result)
                    checkpoint('YAHOO')
            key, secret = os.getenv('ALPACA_API_KEY'), os.getenv('ALPACA_SECRET_KEY')
            if not key or not secret:
                for row in selected:
                    row['Alpaca Status'] = row['Trades Status'] = 'NO_CREDENTIALS'
            else:
                for start in range(0, len(selected), 100):
                    batch = selected[start:start + 100]
                    try:
                        bars, observed = sources.alpaca_pages(client, [r['Ticker'] for r in batch], key, secret, datetime.now(timezone.utc))
                        for row in batch:
                            day = row.get('Price Session Date')
                            close_at = row.get('Regular Session Close At')
                            # Daily bars may include extended sessions. Do not call today's partial count complete.
                            complete_at = datetime.fromisoformat(day).replace(hour=20, minute=16, tzinfo=ZoneInfo('America/New_York')) if day else None
                            ready = complete_at and datetime.now(timezone.utc) >= complete_at
                            count = sources.trade_count(bars.get(row['Ticker'], []), day) if day and ready else None
                            row.update({'Trades': count, 'Trades Session Date': day if count is not None else None,
                                'Alpaca Observed At': observed,
                                'Alpaca Status': 'OK' if count is not None else 'NO_ALIGNED_COMPLETED_SESSION',
                                'Trades Status': 'OK_SIP_DAILY_COUNT' if count is not None else 'NO_ALIGNED_COMPLETED_SESSION'})
                    except Exception as exc:
                        error('Alpaca', exc)
                        for row in selected[start:]:
                            row['Alpaca Status'] = row['Trades Status'] = 'SOURCE_UNAVAILABLE'
                        break
                    finally:
                        checkpoint('ALPACA')
    except (Exception, KeyboardInterrupt) as exc:
        error('Run', exc)
        interrupted = isinstance(exc, KeyboardInterrupt)
    finally:
        for row in selected:
            for name in ('Finviz Status', 'Yahoo Status', 'Alpaca Status', 'News Status'):
                if row.get(name) == 'PENDING':
                    row[name] = 'NOT_ATTEMPTED_RUN_STOPPED'
        status.update(client.report())
        status['collection_errors'] = errors
        gaps = (bool(errors) or bool(status.get('errors')) or not selected
                or any(row.get('Finviz Status') != 'OK' for row in selected)
                or any(row.get(k) is None for row in selected for k in
                       ('Performance (4 Hours)', 'After-Hours Close', 'After-Hours Change', 'After-Hours Volume', 'Trades')))
        status['status'] = 'FAILED' if not broad else 'PARTIAL' if interrupted or errors or status.get('budget_exhausted') else 'COMPLETE_WITH_GAPS' if gaps else 'COMPLETE'
        status['phase'], status['finished_at'] = 'FINISHED', utcnow()
        # CSV and JSON are saved before attempting the optional Excel export.
        save(out, broad, selected, status)
        try:
            save(out, broad, selected, status, final=True)
        except Exception as exc:
            error('Excel export', exc)
            status['status'] = 'PARTIAL' if broad else 'FAILED'
            status['collection_errors'] = errors
            save(out, broad, selected, status)
    return status


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--universe-limit', type=int, default=100)
    parser.add_argument('--selection-limit', type=int, default=20)
    parser.add_argument('--output', default='streamlined_screener/output')
    args = parser.parse_args()
    if not 1 <= args.universe_limit <= 10000 or not 1 <= args.selection_limit <= 500:
        parser.error('Universe must be 1 to 10000 and selection 1 to 500')
    config = copy.deepcopy(CONFIG)
    config.update({'universe_limit': args.universe_limit, 'selection_limit': args.selection_limit})
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + os.getenv('GITHUB_RUN_ID', 'local') + '_' + uuid.uuid4().hex[:8]
    out = Path(args.output) / run_id
    def stop(signum, frame):
        raise KeyboardInterrupt('Termination requested')
    signal.signal(signal.SIGTERM, stop)
    status = run(out, config)
    print(json.dumps({'output': str(out), 'status': status['status'], 'counts': status['counts']}))
    return 1 if status['status'] in ('FAILED', 'PARTIAL') else 0


if __name__ == '__main__':
    sys.exit(main())
