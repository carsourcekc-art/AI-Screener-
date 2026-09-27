from __future__ import annotations

from datetime import date

import pandas as pd
import pandas_market_calendars as mcal

ET = "America/New_York"


def _schedule(start: date | str, end: date | str) -> pd.DataFrame:
    return mcal.get_calendar("NYSE").schedule(start_date=start, end_date=end)


def latest_completed_session(now: pd.Timestamp | None = None) -> pd.Timestamp:
    now_et = now if now is not None else pd.Timestamp.now(tz=ET)
    if now_et.tzinfo is None:
        now_et = now_et.tz_localize(ET)
    else:
        now_et = now_et.tz_convert(ET)
    schedule = _schedule((now_et - pd.Timedelta(days=20)).date(), now_et.date())
    completed = schedule[schedule["market_close"] <= now_et.tz_convert("UTC")]
    if completed.empty:
        raise RuntimeError("No completed NYSE session found")
    return pd.Timestamp(completed.index[-1]).normalize()


def session_for_day(value: str | pd.Timestamp) -> pd.Timestamp:
    day = pd.Timestamp(value).normalize()
    schedule = _schedule((day - pd.Timedelta(days=7)).date(), (day + pd.Timedelta(days=7)).date())
    normalized = pd.DatetimeIndex(schedule.index).tz_localize(None).normalize()
    exact = normalized[normalized == day]
    if len(exact) != 1:
        raise ValueError(f"{day.date()} is not an NYSE session")
    return pd.Timestamp(exact[0])


def next_session(value: str | pd.Timestamp) -> pd.Timestamp:
    day = pd.Timestamp(value).normalize()
    schedule = _schedule((day + pd.Timedelta(days=1)).date(), (day + pd.Timedelta(days=14)).date())
    if schedule.empty:
        raise RuntimeError(f"No NYSE session found after {day.date()}")
    return pd.Timestamp(schedule.index[0]).normalize()


def current_session(now: pd.Timestamp | None = None) -> pd.Timestamp:
    now_et = now if now is not None else pd.Timestamp.now(tz=ET)
    if now_et.tzinfo is None:
        now_et = now_et.tz_localize(ET)
    else:
        now_et = now_et.tz_convert(ET)
    return session_for_day(now_et.tz_localize(None).normalize())


def inside_window(kind: str, now: pd.Timestamp | None = None) -> bool:
    now_et = now if now is not None else pd.Timestamp.now(tz=ET)
    if now_et.tzinfo is None:
        now_et = now_et.tz_localize(ET)
    else:
        now_et = now_et.tz_convert(ET)
    minutes = now_et.hour * 60 + now_et.minute
    if kind.upper() == "MORNING":
        return 9 * 60 + 40 <= minutes <= 10 * 60 + 15
    if kind.upper() == "EVENING":
        return 17 * 60 + 15 <= minutes <= 18 * 60 + 15
    raise ValueError(f"Unknown snapshot kind: {kind}")

