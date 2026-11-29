"""Yahoo calculations use completed five minute bars and actual session bounds."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .model import number

NY = ZoneInfo('America/New_York')
_UNSPECIFIED_CLOSE_DATE = object()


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


def session_context(chart, asof):
    result = (chart.get('chart', {}).get('result') or [None])[0]
    if not isinstance(result, dict):
        return None
    timestamps = result.get('timestamp') or []
    candidates = [(start, end) for start, end in sessions(result.get('meta') or {})
                  if start <= asof.timestamp() and any(start <= t < end and t <= asof.timestamp() for t in timestamps)]
    if not candidates:
        return None
    start, end = candidates[-1]
    return {'start': start, 'end': end, 'day': datetime.fromtimestamp(start, NY).date().isoformat()}


def close_reference(official_close, supplied_day, session_day, regular, end, cutoff):
    """Only a verified session reference or exact final bar can anchor a percent.

    Legacy callers omitting the new date argument continue to assert their own
    reference. Collection explicitly passes a verified date or None.
    """
    price = number(official_close)
    if cutoff >= end and price is not None and price > 0:
        if supplied_day == session_day:
            return price, 'FINVIZ_SAME_SESSION_QUOTE_AFTER_CLOSE'
        if supplied_day is _UNSPECIFIED_CLOSE_DATE:
            return price, 'CALLER_SUPPLIED_CLOSE_SESSION_UNVERIFIED'
    if cutoff >= end and regular and regular[-1][0] + 300 == end:
        return regular[-1][1], 'LAST_COMPLETED_REGULAR_FIVE_MINUTE_BAR'
    return None, 'REGULAR_CLOSE_UNAVAILABLE'


def calculate(chart, asof, official_close=None, *, official_close_session_date=_UNSPECIFIED_CLOSE_DATE):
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
        # Irregular terminal quote updates are not five minute candles.
        if number(timestamp) is not None and timestamp % 300 == 0 and timestamp + 300 <= cutoff:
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
    if not regular:
        values['Yahoo Status'] = values['Performance (4 Hours) Status'] = 'NO_COMPLETED_REGULAR_BARS'
        values['After-Hours Status'] = 'REGULAR_SESSION_BARS_UNAVAILABLE'
        return values
    endpoint = regular[-1]
    regular_close, reference_source = close_reference(official_close, official_close_session_date,
                                                     day.isoformat(), regular, end, cutoff)
    # Yahoo's regular quote is used only when its own timestamp names this session.
    if reference_source in ('LAST_COMPLETED_REGULAR_FIVE_MINUTE_BAR', 'REGULAR_CLOSE_UNAVAILABLE'):
        market_time = number(meta.get('regularMarketTime'))
        market_price = number(meta.get('regularMarketPrice'))
        if cutoff >= end and market_time is not None and datetime.fromtimestamp(market_time, NY).date() == day and market_price is not None and market_price > 0:
            regular_close, reference_source = market_price, 'YAHOO_REGULAR_QUOTE_SAME_SESSION'
    values['Regular Session Close Source'] = reference_source
    values['Regular Session Close Reference'] = regular_close
    target = endpoint[0] + 300 - 4 * 3600
    baseline = [b for b in regular if b[0] + 300 <= target]
    values['Performance (4 Hours) Endpoint Timestamp'] = datetime.fromtimestamp(endpoint[0] + 300, timezone.utc).isoformat()
    if baseline and target - (baseline[-1][0] + 300) <= 300:
        base = baseline[-1]
        endpoint_price = regular_close if endpoint[0] + 300 == end and regular_close is not None else endpoint[1]
        values['Performance (4 Hours)'] = (endpoint_price / base[1] - 1) * 100
        values['Performance (4 Hours) Baseline Timestamp'] = datetime.fromtimestamp(base[0] + 300, timezone.utc).isoformat()
        values['Performance (4 Hours) Status'] = 'ROLLING_SESSION_4H_NOT_FINVIZ_VALIDATED'
    else:
        values['Performance (4 Hours) Status'] = ('SESSION_SHORTER_THAN_FOUR_HOURS'
            if end - start < 4 * 3600 and cutoff >= end else 'FOUR_HOUR_BASELINE_UNAVAILABLE')
    # No preceding session's after-hours data is mixed with a current session.
    ah_end = datetime.combine(day, datetime.min.time(), NY).replace(hour=20).timestamp()
    # The saved Yahoo 16:00 entries mix closing values and volume. Do not trust them.
    after = [b for b in bars if end < b[0] < ah_end and b[0] + 300 <= ah_end and b[2] is not None and b[2] > 0]
    values['After-Hours Status'] = 'NO_COMPLETED_AFTER_HOURS_BARS'
    if after:
        values['After-Hours Close'] = after[-1][1]
        values['After-Hours Price At'] = datetime.fromtimestamp(after[-1][0] + 300, timezone.utc).isoformat()
        # Require the actual closing five minute bar, not a stale regular-session quote.
        if regular_close is not None and regular_close > 0:
            values['After-Hours Change'] = (after[-1][1] / regular_close - 1) * 100
        values['After-Hours Status'] = 'YAHOO_PRICE_ONLY_VOLUME_UNVERIFIED'
        if regular_close is None:
            values['After-Hours Status'] += ';REGULAR_CLOSE_UNAVAILABLE'
    values['Yahoo Status'] = 'OK' if values['Performance (4 Hours)'] is not None else 'WITH_GAPS'
    values['Yahoo Source'] = 'Yahoo completed five minute bars; session bounds from source metadata'
    values['Intraday Source'] = 'Yahoo fallback; incomplete extended coverage'
    values['After-Hours Volume Status'] = 'YAHOO_VOLUME_UNVERIFIED'
    return values


def calculate_sip(bars, context, asof, official_close=None, *, official_close_session_date=_UNSPECIFIED_CLOSE_DATE):
    """Provider-defined five minute windows; Finviz equivalence is not assumed."""
    start, end = context['start'], context['end']
    day = datetime.fromisoformat(context['day']).date()
    cutoff = asof.timestamp()
    clean = {}
    for bar in bars:
        try:
            stamp = int(datetime.fromisoformat(bar['t'].replace('Z', '+00:00')).timestamp())
        except (KeyError, TypeError, ValueError):
            continue
        close, volume = number(bar.get('c')), number(bar.get('v'))
        if stamp % 300 == 0 and stamp + 300 <= cutoff and close is not None and close > 0:
            clean[stamp] = (stamp, close, volume)
    ordered = sorted(clean.values())
    values = {'Price Session Date': day.isoformat(), 'Regular Session Close At': datetime.fromtimestamp(end, timezone.utc).isoformat(),
              'Intraday Source': 'Alpaca historical SIP five minute bars', 'Intraday Cutoff At': asof.isoformat(),
              'Performance (4 Hours)': None, 'After-Hours Close': None, 'After-Hours Change': None, 'After-Hours Volume': None,
              'Performance (4 Hours) Status': 'FOUR_HOUR_BASELINE_UNAVAILABLE',
              'After-Hours Status': 'NO_COMPLETED_EXTENDED_BARS',
              'After-Hours Volume Status': 'NO_COMPLETED_EXTENDED_BARS'}
    regular = [b for b in ordered if start <= b[0] and b[0] + 300 <= end]
    official, reference_source = close_reference(official_close, official_close_session_date,
                                                day.isoformat(), regular, end, cutoff)
    values['Regular Session Close Source'] = reference_source
    values['Regular Session Close Reference'] = official
    if end - start < 4 * 3600 and cutoff >= end:
        values['Performance (4 Hours) Status'] = 'SESSION_SHORTER_THAN_FOUR_HOURS'
    if regular:
        endpoint = regular[-1]
        target = endpoint[0] + 300 - 4 * 3600
        baseline = [b for b in regular if b[0] + 300 <= target]
        values['Performance (4 Hours) Endpoint Timestamp'] = datetime.fromtimestamp(endpoint[0] + 300, timezone.utc).isoformat()
        if baseline and target - baseline[-1][0] - 300 <= 300:
            price = official if official is not None and endpoint[0] + 300 == end else endpoint[1]
            values['Performance (4 Hours)'] = (price / baseline[-1][1] - 1) * 100
            values['Performance (4 Hours) Status'] = 'ROLLING_SESSION_4H_NOT_FINVIZ_VALIDATED'
            values['Performance (4 Hours) Baseline Timestamp'] = datetime.fromtimestamp(baseline[-1][0] + 300, timezone.utc).isoformat()
    ah_end = datetime.combine(day, datetime.min.time(), NY).replace(hour=20).timestamp()
    after = [b for b in ordered if end <= b[0] < ah_end and b[0] + 300 <= ah_end and b[2] is not None and b[2] > 0]
    # A lone boundary bar may be a closing auction. It cannot prove extended trading.
    beyond_boundary = [b for b in after if b[0] > end]
    if beyond_boundary:
        last = beyond_boundary[-1]
        values['After-Hours Close'] = last[1]
        values['After-Hours Price At'] = datetime.fromtimestamp(last[0] + 300, timezone.utc).isoformat()
        values['After-Hours Change'] = (last[1] / official - 1) * 100 if official is not None and official > 0 else None
        values['After-Hours Status'] = 'SIP_EXTENDED_PRICE' if official is not None else 'REGULAR_CLOSE_UNAVAILABLE'
        # Publish a qualified source value, never an asserted Finviz equivalent.
        values['After-Hours Volume'] = sum(b[2] for b in after)
        values['After-Hours Volume Status'] = 'SIP_WINDOW_SUM_CLOSE_BOUNDARY_NOT_FINVIZ_VALIDATED'
    elif after:
        values['After-Hours Status'] = values['After-Hours Volume Status'] = 'CLOSE_BOUNDARY_ONLY_UNVERIFIED'
    return values
