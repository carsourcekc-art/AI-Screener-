"""Manual full collection; smaller sizes require explicit command arguments."""
import argparse
import copy
import json
import os
import shutil
import signal
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import sources
from .http import Client, SourceError, utcnow
from .intraday import calculate, calculate_sip, session_context
from .model import CONFIG, ROOT, attach_tv, broad_eligible, cap_group, parse_selection_limit, selected_row, tv_row
from .output import save
from .diagnostics import completion_status, source_issues
from . import market_report


def finviz_close_session_date(row, context):
    """A quote is a close reference only when observed after that same session."""
    if not context:
        return None
    try:
        observed = datetime.fromisoformat(row['Finviz Observed At'].replace('Z', '+00:00'))
        if observed.tzinfo is None:
            return None
        if observed.astimezone(ZoneInfo('America/New_York')).date().isoformat() == context['day'] and observed.timestamp() >= context['end']:
            return context['day']
    except (KeyError, TypeError, ValueError, AttributeError):
        pass
    return None


def run(out, config, client=None):
    client = client or Client(out, config)
    cutoff = datetime.now(timezone.utc)
    data_cutoff = cutoff - timedelta(minutes=16)
    broad, selected, errors = [], [], []
    status = {'schema_version': 3, 'started_at': cutoff.isoformat(), 'status': 'RUNNING',
              'data_cutoff_at': data_cutoff.isoformat(),
              'phase': 'STARTING', 'settings': config, 'collection_errors': errors,
              'selection_definition': config['selection_note'],
              'validation_warnings': ['SIP trade count and rolling four hour performance are not verified Finviz equivalents.',
                                      'SIP after hours volume is a window sum; close boundary trade treatment needs live validation.']}
    selection_limit = parse_selection_limit(config.get('selection_limit'))
    status['selection_mode'] = 'ALL_FINVIZ_MATCHES' if selection_limit == 0 else 'EXPLICIT_LIMIT'

    def checkpoint(phase):
        status.update(client.report())
        status.update(phase=phase, updated_at=utcnow(), collection_errors=list(errors))
        save(out, broad, selected, status)
        print(f"{status['updated_at']} | {phase.replace('_', ' ').title()} | "
              f"TradingView stocks: {len(broad)} | Finviz stocks: {len(selected)} | "
              f"Source issues: {len(source_issues(status))}", flush=True)

    def error(source, exc):
        errors.append({'source': source, 'reason': type(exc).__name__ + ': ' + str(exc)[:160]})

    interrupted = False
    try:
        checkpoint('STARTING')
        for name in ('tradingview_fields.json', 'finviz_fields.json', 'FIELD_NOTES.md'):
            if (ROOT / name).exists():
                shutil.copyfile(ROOT / name, out / name)
        offset, seen = 0, set()
        try:
            while offset < config['universe_limit']:
                count = min(config['page_size'], config['universe_limit'] - offset)
                data, observed = sources.tradingview_page(client, config, offset, count)
                status['tradingview_provider_total'] = data['totalCount']
                items = data['data']
                if not items:
                    if offset < data['totalCount']:
                        raise SourceError('TradingView pagination ended early')
                    break
                new = 0
                for item in items:
                    raw = tv_row(item, observed)
                    if broad_eligible(raw) and raw['_symbol'] not in seen:
                        seen.add(raw['_symbol']); broad.append(raw); new += 1
                if new == 0:
                    raise SourceError('TradingView page added no eligible unique symbols')
                offset += len(items)
                checkpoint('TRADINGVIEW')
                if offset >= data['totalCount']:
                    break
        except Exception as exc:
            error('TradingView', exc)
        status['universe_capped'] = status.get('tradingview_provider_total', 0) > offset
        status['tradingview_rows_scanned'] = offset

        # Finviz determines both membership and values. No TV performance/RVOL gate.
        offset, selected_tickers = 0, set()
        try:
            while not selection_limit or len(selected) < selection_limit:
                data, observed = sources.finviz_page(client, config, offset)
                status['finviz_provider_total'] = data['totalCount']
                if data.get('firstRow', offset) != offset:
                    raise SourceError('Finviz returned an unexpected page offset')
                items = data['rows']
                if not items:
                    if offset < data['totalCount']:
                        raise SourceError('Finviz pagination ended early')
                    break
                new = 0
                for item in items:
                    row = selected_row(item, observed)
                    ticker = row.get('Ticker')
                    if ticker and ticker not in selected_tickers and (not selection_limit or len(selected) < selection_limit):
                        selected.append(row); selected_tickers.add(ticker); new += 1
                if not new:
                    raise SourceError('Finviz repeated a page or returned no ticker identities')
                offset += len(items)
                checkpoint('FINVIZ')
                if offset >= data['totalCount']:
                    break
        except Exception as exc:
            error('Finviz', exc)
        status['finviz_rows_scanned'] = offset
        status['selection_shortfall'] = max(0, selection_limit - len(selected)) if selection_limit else 0
        status['selection_capped'] = bool(selection_limit and status.get('finviz_provider_total', 0) > len(selected))
        status['finviz_collection_incomplete'] = status.get('finviz_provider_total', 0) > len(selected) and not status['selection_capped']
        status['preferred_finviz_count'] = config.get('preferred_finviz_count', [500, 1000])
        checkpoint('SELECTED')
        try:
            report_rows, report_errors = market_report.collect(client, cutoff=cutoff)
        except Exception as exc:
            report_rows = []
            report_errors = [{'source': 'Market Report', 'error': str(exc)[:180]}]
        status['market_report_rows'] = report_rows
        status['market_report_errors'] = report_errors
        status['market_report_status'] = 'WITH_GAPS' if report_errors else 'OK'
        checkpoint('MARKET_REPORT')

        by_ticker = {r['name']: r for r in broad}
        missing = []
        exchanges = {'NASD': 'NASDAQ', 'NASDAQ': 'NASDAQ', 'NYSE': 'NYSE', 'NYS': 'NYSE', 'AMEX': 'AMEX'}
        for row in selected:
            raw = by_ticker.get(row['Ticker'])
            if raw:
                attach_tv(row, raw)
            else:
                exchange = exchanges.get(str(row.get('Exchange', '')).upper())
                if exchange:
                    missing.append((row, exchange + ':' + row['Ticker']))
                else:
                    row['TradingView Coverage'] = 'EXCHANGE_ID_UNAVAILABLE'
        status['tradingview_selected_missing_initially'] = len(selected) - sum(r.get('TradingView Coverage') == 'RETURNED' for r in selected)
        supplemented = 0
        for start in range(0, len(missing), 100):
            batch = missing[start:start + 100]
            try:
                items, observed = sources.tradingview_symbols(client, [symbol for row, symbol in batch])
                returned = {}
                for item in items:
                    raw = tv_row(item, observed)
                    returned[raw['_symbol']] = raw
                for row, symbol in batch:
                    raw = returned.get(symbol)
                    if raw:
                        attach_tv(row, raw)
                        # Provider geography can disagree. Include Finviz-qualified US names,
                        # retaining TradingView's country rather than inventing agreement.
                        if raw['_symbol'] not in seen and cap_group(raw.get('market_cap_basic')) is not None:
                            raw['_inclusion'] = 'Finviz screened supplement'
                            seen.add(raw['_symbol']); broad.append(raw); supplemented += 1
                    else:
                        row['TradingView Coverage'] = 'NOT_RETURNED'
            except Exception as exc:
                error('TradingView supplement', exc)
                for row, symbol in batch:
                    row['TradingView Coverage'] = 'REQUEST_FAILED'
            checkpoint('TRADINGVIEW_EXTRAS')
        status['tradingview_supplemented_rows'] = supplemented

        key, secret = os.getenv('ALPACA_API_KEY'), os.getenv('ALPACA_SECRET_KEY')
        context = None
        if selected and key and secret:
            try:
                chart, observed = sources.yahoo_chart(client, 'SPY')
                context = session_context(chart, data_cutoff)
                status['session_context'] = context
                status['session_context_observed_at'] = observed
            except Exception as exc:
                error('Session context', exc)
        if context and key and secret:
            session_start = datetime.fromtimestamp(context['start'], timezone.utc)
            session_end = datetime.fromisoformat(context['day']).replace(hour=20, tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
            end = min(data_cutoff, session_end)
            for start in range(0, len(selected), 100):
                batch = selected[start:start + 100]
                try:
                    bars, observed = sources.alpaca_pages(client, [r['Ticker'] for r in batch], key, secret, end,
                                                         timeframe='5Min', start=session_start)
                    for row in batch:
                        values = bars.get(row['Ticker'])
                        if values:
                            row.update(calculate_sip(values, context, end, row.get('Price'),
                                official_close_session_date=finviz_close_session_date(row, context)))
                            row.update({'Alpaca Observed At': observed, 'Alpaca Status': 'SIP_INTRADAY_RETURNED',
                                        'Yahoo Status': 'NOT_NEEDED_SIP_INTRADAY'})
                        else:
                            rejected = {item['ticker'] for item in client.report().get('rejected_symbols', [])}
                            row['Alpaca Status'] = 'REJECTED_SYMBOL' if row['Ticker'] in rejected else 'NO_INTRADAY_BARS'
                except Exception as exc:
                    error('Alpaca intraday', exc)
                    for row in batch:
                        row['Alpaca Status'] = 'SOURCE_UNAVAILABLE'
                    if client.report().get('source_stops', {}).get('Alpaca') or client.report().get('budget_exhausted'):
                        for row in selected[start + len(batch):]:
                            row['Alpaca Status'] = 'NOT_ATTEMPTED_SOURCE_STOPPED'
                        break
                finally:
                    checkpoint('ALPACA_INTRADAY')

        def enrich(row):
            result = {'Ticker': row['Ticker']}
            if row.get('Intraday Source') != 'Alpaca historical SIP five minute bars':
                try:
                    chart, observed = sources.yahoo_chart(client, row['Ticker'])
                    row_context = session_context(chart, cutoff)
                    result.update(calculate(chart, cutoff, row.get('Price'),
                        official_close_session_date=finviz_close_session_date(row, row_context)))
                    result['Yahoo Observed At'] = observed
                except Exception as exc:
                    if not isinstance(exc, SourceError):
                        client.fail('Yahoo', 'Invalid chart response')
                    result['Yahoo Status'] = 'SOURCE_UNAVAILABLE'
            if config['news_enabled']:
                try:
                    stories, observed = sources.yahoo_news(client, row['Ticker'])
                    news = sources.news_columns(stories, cutoff)
                    result.update(news)
                    result.update({'News Observed At': observed, 'News Status': 'OK' if news else 'NO_QUALIFYING_RSS_ITEMS'})
                except Exception as exc:
                    if not isinstance(exc, SourceError):
                        client.fail('Yahoo News', 'Invalid RSS response for ' + row['Ticker'])
                    result['News Status'] = 'SOURCE_UNAVAILABLE'
            else:
                result['News Status'] = 'DISABLED'
            return result

        with ThreadPoolExecutor(max_workers=config['workers']) as pool:
            for start in range(0, len(selected), 20):
                batch = selected[start:start + 20]
                for row, result in zip(batch, pool.map(enrich, batch)):
                    row.update(result)
                checkpoint('YAHOO_NEWS_AND_FALLBACK')

        if not key or not secret:
            for row in selected:
                row['Alpaca Status'] = row['Trades Status'] = 'NO_CREDENTIALS'
        else:
            for start in range(0, len(selected), 100):
                batch = selected[start:start + 100]
                try:
                    bars, observed = sources.alpaca_pages(client, [r['Ticker'] for r in batch], key, secret, data_cutoff)
                    for row in batch:
                        day = row.get('Price Session Date')
                        complete_at = datetime.fromisoformat(day).replace(hour=20, minute=16, tzinfo=ZoneInfo('America/New_York')) if day else None
                        count = sources.trade_count(bars.get(row['Ticker'], []), day) if complete_at and cutoff >= complete_at else None
                        rejected = {item['ticker'] for item in client.report().get('rejected_symbols', [])}
                        row.update({'Trades': count, 'Trades Session Date': day if count is not None else None,
                            'Alpaca Observed At': observed,
                            'Trades Status': 'SIP_DAILY_COUNT_NOT_FINVIZ_VALIDATED' if count is not None else 'REJECTED_SYMBOL' if row['Ticker'] in rejected else 'NO_ALIGNED_COMPLETED_SESSION',
                            'Trades Definition': 'Alpaca SIP daily bar n; provider trade conditions; not a verified Finviz equivalent'})
                        if row.get('Alpaca Status') == 'PENDING':
                            row['Alpaca Status'] = 'DAILY_RETURNED' if count is not None else 'NO_ALIGNED_COMPLETED_SESSION'
                except Exception as exc:
                    error('Alpaca daily', exc)
                    for row in batch:
                        row['Trades Status'] = 'SOURCE_UNAVAILABLE'
                    if client.report().get('source_stops', {}).get('Alpaca') or client.report().get('budget_exhausted'):
                        for row in selected[start + len(batch):]:
                            row['Trades Status'] = 'NOT_ATTEMPTED_SOURCE_STOPPED'
                        break
                finally:
                    checkpoint('ALPACA_TRADES')
    except KeyboardInterrupt as exc:
        interrupted = True
        error('Run', exc)
    except Exception as exc:
        error('Run', exc)
    finally:
        for row in selected:
            for name in ('TradingView Coverage', 'Yahoo Status', 'Alpaca Status', 'News Status'):
                if row.get(name) == 'PENDING':
                    row[name] = 'NOT_ATTEMPTED_RUN_STOPPED'
        status.update(client.report())
        status['collection_errors'] = errors
        # Unvalidated provider equivalence stays explicit even if every cell is populated.
        status['status'] = completion_status(bool(broad or selected), status, interrupted)
        status.update(phase='FINISHED', finished_at=utcnow())
        save(out, broad, selected, status)
        try:
            save(out, broad, selected, status, final=True)
        except Exception as exc:
            error('Excel export', exc)
            status['status'] = 'PARTIAL' if broad or selected else 'FAILED'
            status['collection_errors'] = errors
            save(out, broad, selected, status)
    return status


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--universe-limit', type=int, default=CONFIG['universe_limit'])
    parser.add_argument('--selection-limit', type=parse_selection_limit, default=CONFIG['selection_limit'], help='all or 0 collects every Finviz match; positive sizes only when explicitly requested')
    parser.add_argument('--output', default='streamlined_screener/output')
    parser.add_argument('--finviz-filters', default=None, help='Finviz filter string; omit to use saved settings')
    args = parser.parse_args()
    if not 1 <= args.universe_limit <= 10000:
        parser.error('TradingView universe size must be 1 to 10000')
    args.selection_limit = parse_selection_limit(args.selection_limit)
    config = copy.deepcopy(CONFIG)
    config.update(universe_limit=args.universe_limit, selection_limit=args.selection_limit)
    if args.finviz_filters is not None:
        value = args.finviz_filters.strip()
        if not value or len(value) > 1500 or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.,|-%' for c in value):
            parser.error('Finviz filters must be a valid comma separated filter string')
        config['finviz_filters'] = value
        config['selection_note'] = 'Finviz filters supplied for this run; provider enforcement is not independently verified.'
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

