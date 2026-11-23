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


def parse_selection_limit(value):
    """Zero, None and 'all' mean no ticker limit; positive sizes are explicit samples."""
    if value is None or str(value).strip().lower() == 'all':
        return 0
    if isinstance(value, bool):
        raise ValueError('Finviz size must be all or a nonnegative integer')
    result = int(value)
    if result < 0:
        raise ValueError('Finviz size must be all or a nonnegative integer')
    return result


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


def attach_tv(row, raw):
    """Only additional TV fields go into the Finviz selected view."""
    row.update({'TradingView Symbol': raw['_symbol'],
                'TradingView Observed At': raw['_observed_at'], 'TradingView Coverage': 'RETURNED',
                **{'TV.' + f['name']: convert(raw, f) for f in EXTRAS}})


def selected_row(item, observed_at):
    values = finviz_values(item)
    cap = number(values.get('Market Cap'))
    return {**values, 'Finviz Status': 'OK', 'Finviz Observed At': observed_at,
            'Market Cap Group': cap_group(cap * 1e6 if cap is not None else None),
            'Selection Source': 'Finviz server filters', 'TradingView Coverage': 'PENDING',
            'Yahoo Status': 'PENDING', 'Alpaca Status': 'PENDING', 'News Status': 'PENDING'}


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
