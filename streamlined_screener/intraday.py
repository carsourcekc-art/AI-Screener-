"""Yahoo calculations use completed five minute bars and actual session bounds."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .model import number

NY = ZoneInfo('America/New_York')


def sessions(meta):
    periods = meta.get('tradingPeriods', {})
    if isinstance(periods, dict):
        periods = periods.get('regular', [])
    result = []
    def visit(value):
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict) and number(value.get('start')) is not None and number(value.get('end')) is not None:
            result.append((int(value['start']), int(value['end'])))
    visit(periods)
    visit((meta.get('currentTradingPeriod') or {}).get('regular'))
    return sorted(set(result))


def calculate(chart, asof):
    values = {'Performance (4 Hours)': None, 'After-Hours Close': None,
              'After-Hours Change': None, 'After-Hours Volume': None,
              'Yahoo Status': 'NO_SESSION_BARS', 'Performance (4 Hours) Status': 'NO_SESSION_BARS',
              'After-Hours Status': 'NO_SESSION_BARS'}
    result = (chart.get('chart', {}).get('result') or [None])[0]
    if not isinstance(result, dict):
        return values
    meta = result.get('meta') or {}
    quotes = (result.get('indicators', {}).get('quote') or [{}])[0]
    bars, volume_bars = [], []
    close_values, volumes = quotes.get('close') or [], quotes.get('volume') or []
    cutoff = asof.timestamp()
    for i, timestamp in enumerate(result.get('timestamp') or []):
        close = number(close_values[i]) if i < len(close_values) else None
        volume = number(volumes[i]) if i < len(volumes) else None
        if number(timestamp) is not None and timestamp + 300 <= cutoff:
            volume_bars.append((int(timestamp), volume))
            if close is not None and close > 0:
                bars.append((int(timestamp), close, volume))
    bars.sort()
    eligible = [(start, end) for start, end in sessions(meta)
                if start <= cutoff and any(start <= b[0] < end for b in bars)]
    if not eligible:
        values['Yahoo Status'] = 'SESSION_METADATA_OR_BARS_UNAVAILABLE'
        return values
    start, end = eligible[-1]
    day = datetime.fromtimestamp(start, NY).date()
    values['Price Session Date'] = day.isoformat()
    values['Regular Session Close At'] = datetime.fromtimestamp(end, timezone.utc).isoformat()
    regular = [b for b in bars if start <= b[0] < end and b[0] + 300 <= end]
    endpoint = regular[-1]
    target = endpoint[0] + 300 - 4 * 3600
    baseline = [b for b in regular if b[0] + 300 <= target]
    values['Performance (4 Hours) Endpoint Timestamp'] = datetime.fromtimestamp(endpoint[0] + 300, timezone.utc).isoformat()
    if baseline and target - (baseline[-1][0] + 300) <= 300:
        base = baseline[-1]
        values['Performance (4 Hours)'] = (endpoint[1] / base[1] - 1) * 100
        values['Performance (4 Hours) Baseline Timestamp'] = datetime.fromtimestamp(base[0] + 300, timezone.utc).isoformat()
        values['Performance (4 Hours) Status'] = 'OK'
    else:
        values['Performance (4 Hours) Status'] = 'FOUR_HOUR_BASELINE_UNAVAILABLE'
    # No preceding session's after-hours data is mixed with a current session.
    ah_end = datetime.combine(day, datetime.min.time(), NY).replace(hour=20).timestamp()
    after = [b for b in bars if end <= b[0] < ah_end and b[0] + 300 <= ah_end]
    values['After-Hours Status'] = 'NO_COMPLETED_AFTER_HOURS_BARS'
    if after:
        values['After-Hours Close'] = after[-1][1]
        values['After-Hours Price At'] = datetime.fromtimestamp(after[-1][0] + 300, timezone.utc).isoformat()
        # Require the actual closing five minute bar, not a stale regular-session quote.
        if endpoint[0] + 300 == end:
            values['After-Hours Change'] = (after[-1][1] / endpoint[1] - 1) * 100
        after_volumes = [v for t, v in volume_bars if end <= t < ah_end and t + 300 <= ah_end]
        measured = [v for v in after_volumes if v is not None and v >= 0]
        if len(measured) == len(after_volumes) and sum(measured) > 0:
            values['After-Hours Volume'] = sum(measured)
        values['After-Hours Status'] = 'OK' if values['After-Hours Volume'] is not None else 'PRICE_ONLY_VOLUME_UNVERIFIED'
        if endpoint[0] + 300 != end:
            values['After-Hours Status'] += ';REGULAR_CLOSE_UNAVAILABLE'
    values['Yahoo Status'] = 'OK' if values['Performance (4 Hours)'] is not None else 'WITH_GAPS'
    values['Yahoo Source'] = 'Yahoo completed five minute bars; session bounds from source metadata'
    return values
