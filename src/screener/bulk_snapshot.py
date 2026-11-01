"""Optional bulk discovery using the existing TradingView request transport.

Snapshot quotes cannot replace a dated price history or certify financial facts
as available at an earlier cutoff. Unknown source dates remain unknown.
"""
from __future__ import annotations

from datetime import datetime, timezone
import gzip
import json
import math
import re
from pathlib import Path
from zoneinfo import ZoneInfo


TV_URL = 'https://scanner.tradingview.com/america/scan'
BASIC_COLUMNS = ['description', 'exchange', 'country', 'type', 'close', 'open',
                 'high', 'low', 'volume', 'change', 'market_cap_basic',
                 'average_volume_90d_calc']


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def collect_snapshot(client, columns, *, page_size=500, max_rows=12000):
    """Read one bounded primary US snapshot; any paging drift rejects it all."""
    columns = list(dict.fromkeys(list(columns) + BASIC_COLUMNS))
    rows, seen, total, requests = [], set(), None, 0
    request_start = getattr(client, "request_attempts", 0)
    while total is None or len(rows) < total:
        start = len(rows)
        result = client.request(TV_URL, name='tradingview_universe_' + str(start), payload={
            'columns': columns, 'range': [start, start + page_size],
            'filter': [{'left': 'is_primary', 'operation': 'equal', 'right': True},
                       {'left': 'country', 'operation': 'equal', 'right': 'United States'},
                       {'left': 'type', 'operation': 'equal', 'right': 'stock'}],
            'sort': {'sortBy': 'name', 'sortOrder': 'asc'}})
        requests += 1
        client.snapshot_request_count = getattr(client, "request_attempts", request_start + requests) - request_start
        if result is None:
            raise ValueError('TradingView snapshot request failed; use Yahoo fallback')
        response, meta = result
        count = response.get('totalCount')
        page = response.get('data')
        if type(count) is not int or count <= 0 or count > max_rows:
            raise ValueError('TradingView total missing or outside bounded scope')
        if total is None:
            total = count
        if count != total or not isinstance(page, list) or not page or len(page) > page_size:
            raise ValueError('TradingView snapshot paging incomplete or changed')
        for row in page:
            identity = row.get('s')
            values = row.get('d')
            if (not isinstance(identity, str) or ':' not in identity or identity in seen
                    or not isinstance(values, list) or len(values) != len(columns)):
                raise ValueError('TradingView snapshot identity/schema invalid')
            seen.add(identity)
            rows.append({'s': identity, 'd': values})
        if len(rows) > total:
            raise ValueError('TradingView snapshot exceeds reported total')
    return {'columns': columns, 'rows': rows, 'reported_total': total,
            'requests': client.snapshot_request_count, 'collected_utc': datetime.now(timezone.utc).isoformat(),
            'source': 'TradingView scanner primary US stock snapshot',
            'source_dates': 'Per-row time is quote time only; financial source dates may be unknown'}


def discovery_record(snapshot, profile, session):
    """Map only compatible basic facts into the existing discovery contract."""
    quotes, excluded = [], {}
    columns = snapshot['columns']
    for item in snapshot['rows']:
        values = dict(zip(columns, item['d']))
        exchange, ticker = item['s'].split(':', 1)
        reason = None
        if (not re.fullmatch(r'[A-Z][A-Z0-9.]{0,14}', ticker)
                or exchange not in profile['exchanges'] or values.get('exchange') != exchange
                or values.get('is_primary') is not True or values.get('name') != ticker):
            reason = 'identity_or_exchange'
        elif str(values.get('country', '')).lower() not in {'us', 'usa', 'united states'}:
            reason = 'issuer_country_unknown_or_outside_scope'
        elif values.get('currency') != 'USD' or values.get('type') != 'stock':
            reason = 'currency_or_security_type'
        price, cap, average = (_number(values.get(key)) for key in
                               ('close', 'market_cap_basic', 'average_volume_90d_calc'))
        if reason is None and (price is None or price <= 0 or cap is None or cap <= 0
                               or average is None or average < 0):
            reason = 'basic_value_missing_or_invalid'
        for key, value, lower, inclusive in (
            ('min_price', price, True, False), ('min_market_cap', cap, True, True),
            ('max_market_cap', cap, False, True),
            ('min_average_volume', average, True, False)):
            threshold = profile.get(key)
            if reason is None and threshold is not None:
                passes = value is not None and ((value >= threshold if inclusive else value > threshold)
                                                if lower else value <= threshold)
                if not passes:
                    reason = key
        if reason:
            excluded[reason] = excluded.get(reason, 0) + 1
            continue
        stamp = _number(values.get('time'))
        try:
            quote_day = datetime.fromtimestamp(stamp, timezone.utc).astimezone(ZoneInfo('America/New_York')).date().isoformat()
        except (TypeError, ValueError, OverflowError, OSError):
            raise ValueError('TradingView quote time missing or invalid; use Yahoo fallback') from None
        if quote_day != session:
            raise ValueError('TradingView quote session differs from requested session; use Yahoo fallback')
        quote = {'symbol': ticker.replace('.', '-'), 'exchange': exchange,
                 'longName': values.get('description') or ticker, 'country': 'USA',
                 'marketCap': cap, 'averageDailyVolume3Month': average,
                 'regularMarketPrice': price, 'regularMarketTime': values.get('time'),
                 'regularMarketVolume': _number(values.get('volume')),
                 'regularMarketOpen': _number(values.get('open')),
                 'regularMarketDayHigh': _number(values.get('high')),
                 'regularMarketDayLow': _number(values.get('low')),
                 'regularMarketChangePercent': _number(values.get('change'))}
        quotes.append(quote)
    if not quotes or len({q['symbol'] for q in quotes}) != len(quotes):
        raise ValueError('TradingView selected snapshot empty or symbol ambiguous')
    return {'status': 'COMPLETE', 'session': session,
            'collected_utc': snapshot['collected_utc'], 'source': snapshot['source'],
            'reported_total': len(quotes), 'unique_quote_count': len(quotes),
            'initial_reported_total': len(quotes), 'one_row_drift': False,
            'duplicates_skipped': 0, 'quotes': quotes,
            'request_report': {'provider': 'TradingView', 'requests': snapshot['requests']},
            'snapshot_rows_before_numeric_filters': snapshot['reported_total'],
            'snapshot_exclusions': excluded,
            'completeness': 'PROVIDER_SNAPSHOT_COMPLETE_REFERENCE_RECALL_UNPROVED',
            'limits': 'Current quote snapshot only; no history or historical financial certification. Country/exchange/price/cap/volume filters exclude rows.'}


def save_snapshot(path, snapshot):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    with gzip.open(temporary, 'wt', encoding='utf-8') as handle:
        json.dump(snapshot, handle, allow_nan=False)
    temporary.replace(path)


def shared_data_contract(settings):
    """Describe future views without activating a new selection strategy."""
    return {'schema_version': 1, 'collection_scope': settings['profiles']['archive'],
            'discovery_filters': settings['profiles']['current'],
            'profiles': {'short_hold': {'enabled': True, 'filters': settings['profiles']['current'],
                                       'output': 'screener.csv',
                                       'selection': 'Existing selection unchanged; capped research runs use the saved stable sample'},
                         'long_hold': {'enabled': False, 'filters': None, 'output': None}},
            'files': {'basic_all.csv': 'Discovery-filtered basic facts only',
                      'extended.csv': 'Selected detailed rows with source metadata',
                      'tradingview_snapshot.json.gz': 'Optional broad raw provider snapshot before numeric filters'},
            'stage_status': {'basic_all.csv': 'BASIC_QUOTE_ONLY', 'extended.csv': 'PER_ROW_STATUS_REQUIRED'},
            'retention': 'Proposal only: deduplicate shared news by evidence identity, compress immutable raw receipts, choose retention before expansion. No deletion or storage change enabled.'}
