"""Past close-to-close drawdowns from existing, adjusted daily price history.

The caller supplies a complete exchange session calendar, ending at the latest
completed target session. No data fetching, filtering, forecasting, or filling.
"""
import numpy as np
import pandas as pd


DRAWDOWN_WINDOWS = (20, 63, 126)
DRAWDOWN_COLUMNS = tuple(f"Maximum Drawdown ({n}D)" for n in DRAWDOWN_WINDOWS)


def drawdown_fields(frame, target_date, expected_sessions, *, adjusted_close=False):
    """Return negative percentage points (or zero) for each trailing window.

    N denotes N completed session transitions, requiring N+1 positive finite
    adjusted closes: the preceding anchor plus N sessions including target.
    Calendar gaps, invalid closes, or conflicting duplicate dates yield NaN
    for affected windows. Unsorted rows and identical duplicates are safe.
    Adj Close/AdjClose is preferred; Close is eligible only when the caller
    explicitly verifies its adjusted provenance via adjusted_close=True.
    The caller must provide all exchange sessions, not merely observed rows.
    """
    result = dict.fromkeys(DRAWDOWN_COLUMNS, np.nan)
    if frame is None or frame.empty or expected_sessions is None:
        return result
    try:
        target = pd.Timestamp(target_date)
        if target.tz is not None:
            target = target.tz_convert("America/New_York").tz_localize(None)
        target = target.normalize()
        sessions = pd.DatetimeIndex(pd.to_datetime(expected_sessions, errors="coerce"))
        # Exchange calendar labels are dates, commonly UTC-midnight labels.
        if sessions.tz is not None:
            sessions = sessions.tz_localize(None)
        sessions = sessions.normalize()
        if sessions.hasnans or sessions.has_duplicates:
            return result
        sessions = sessions[sessions <= target].sort_values()
        if len(sessions) == 0 or sessions[-1] != target:
            return result
        dates = pd.DatetimeIndex(pd.to_datetime(frame.index, errors="coerce"))
        if dates.tz is not None:
            dates = dates.tz_convert("America/New_York").tz_localize(None)
        dates = dates.normalize()
        if dates.hasnans:
            return result
    except (TypeError, ValueError, OverflowError):
        return result

    columns = [name for name in ("Adj Close", "AdjClose") if name in frame.columns]
    if not columns and adjusted_close and "Close" in frame.columns:
        columns = ["Close"]
    if not columns or any(list(frame.columns).count(name) != 1 for name in columns):
        return result
    values = pd.to_numeric(frame[columns[0]], errors="coerce").to_numpy(
        dtype=float, na_value=np.nan, copy=True
    )
    for other in columns[1:]:
        alternate = pd.to_numeric(frame[other], errors="coerce").to_numpy(
            dtype=float, na_value=np.nan
        )
        values[~(values == alternate)] = np.nan
    series = pd.Series(values, index=dates)
    series = series.loc[series.index <= target]
    # Preserve contradictory duplicate observations as invalid rather than
    # silently accepting whichever provider/cache row happens to come last.
    grouped = series.groupby(level=0)
    unique = grouped.first()
    conflict = (grouped.min() != grouped.max()) | (grouped.count() != grouped.size())
    unique.loc[conflict] = np.nan
    for n, column in zip(DRAWDOWN_WINDOWS, DRAWDOWN_COLUMNS):
        if len(sessions) < n + 1:
            continue
        window_dates = sessions[-(n + 1):]
        observed_dates = unique.index[(unique.index >= window_dates[0]) & (unique.index <= target)]
        if not observed_dates.isin(window_dates).all():
            continue
        closes = unique.reindex(window_dates).to_numpy(dtype=float)
        if not (np.isfinite(closes) & (closes > 0)).all():
            continue
        peaks = np.maximum.accumulate(closes)
        result[column] = float(np.min(closes / peaks - 1.0) * 100.0)
    return result
