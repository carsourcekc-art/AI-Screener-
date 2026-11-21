"""Field conversions and selection. Provider definitions are never overwritten."""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / 'config.json').read_text())
FIELDS = json.loads((ROOT / 'tradingview_fields.json').read_text())
FINVIZ = json.loads((ROOT / 'finviz_fields.json').read_text())
BASE = json.loads((ROOT / 'base_columns.json').read_text())
TV_COLUMNS = list(dict.fromkeys(['name', 'description', 'exchange', 'type', 'country'] + [f['field'] for f in FIELDS]))
EXTRAS = [f for f in FIELDS if f['extra']]


def number(value):
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (ValueError, TypeError):
        return None


def convert(raw, spec):
    value = raw.get(spec['field'])
    op = spec['operation']
    if op == 'identity':
        return value
    x = number(value)
    if x is None:
        return None
    if op == 'millions':
        return x / 1e6
    if op == 'thousands':
        return x / 1000
    close = number(raw.get('close'))
    if op == 'distance':
        return (close / x - 1) * 100 if close is not None and x > 0 else None
    if op == 'previous_close':
        return close - x if close is not None else None
    if op == 'analyst_scale':
        return 2 * x - 1 if 1 <= x <= 3 else None
    raise ValueError('Unknown conversion: ' + op)


def cap_group(cap):
    cap = number(cap)
    if cap is None or cap < 0 or cap > 10e9:
        return None
    return 'micro' if cap < 300e6 else 'small' if cap < 2e9 else 'mid'


def tv_row(item, observed_at):
    values = item.get('d')
    if not isinstance(values, list) or len(values) != len(TV_COLUMNS):
        raise ValueError('TradingView row length differs from requested columns')
    raw = dict(zip(TV_COLUMNS, values))
    raw['_symbol'] = item.get('s')
    raw['_observed_at'] = observed_at
    return raw


def broad_eligible(raw):
    return (raw.get('country') == 'United States' and raw.get('exchange') in ('NASDAQ', 'NYSE')
            and raw.get('type') == 'stock' and cap_group(raw.get('market_cap_basic')) is not None)


def selected_eligible(raw, settings):
    s = settings['selection']
    cap, price, avg, fl, rv, week, month = [number(raw.get(k)) for k in
        ('market_cap_basic', 'close', 'average_volume_90d_calc', 'float_shares_outstanding_current',
         'relative_volume_10d_calc', 'Perf.W', 'Perf.1M')]
    if any(x is None for x in (cap, price, avg, fl, rv, week, month)):
        return False
    return (broad_eligible(raw) and s['min_market_cap'] <= cap <= s['max_market_cap']
            and price > s['min_price'] and avg > s['min_average_volume']
            and s['min_float'] <= fl <= s['max_float'] and rv >= s['min_relative_volume']
            and s['min_week_performance_pct'] <= week <= s['max_week_performance_pct']
            and month > s['min_month_performance_pct'])


def select(rows, settings):
    candidates = sorted((r for r in rows if selected_eligible(r, settings)),
                        key=lambda r: (number(r['Perf.W']), str(r['_symbol'])))
    # Deduplicate share tickers before the Finviz batch, keeping source identity.
    seen, result = set(), []
    for raw in candidates:
        ticker = raw['name']
        if ticker in seen:
            continue
        seen.add(ticker)
        result.append({'Ticker': ticker, 'TradingView Symbol': raw['_symbol'],
                       'Market Cap Group': cap_group(raw['market_cap_basic']),
                       'TradingView Observed At': raw['_observed_at'],
                       'Finviz Status': 'PENDING', 'Yahoo Status': 'PENDING',
                       'Alpaca Status': 'PENDING', 'News Status': 'PENDING',
                       **{'TV.' + f['name']: convert(raw, f) for f in EXTRAS}})
        if len(result) >= settings['selection_limit']:
            break
    return result


def finviz_values(item):
    raw = {**item.get('text', {}), **item.get('numbers', {})}
    values = {name: raw[key] for key, name in FINVIZ.items() if raw.get(key) is not None}
    # The JSON uses shares for volume; Finviz CSV exports average volume in thousands.
    if number(values.get('Average Volume')) is not None:
        values['Average Volume'] = float(values['Average Volume']) / 1000
    for key, name in [('newsTitle', 'News Title'), ('newsUrl', 'News URL'), ('newsTime', 'News Time')]:
        values[name] = raw.get(key)
    # Do not collect digest text or replace the agreed five calculated/API fields.
    for name in ('Performance (4 Hours)', 'Trades', 'After-Hours Close', 'After-Hours Change', 'After-Hours Volume'):
        values.pop(name, None)
    return values
