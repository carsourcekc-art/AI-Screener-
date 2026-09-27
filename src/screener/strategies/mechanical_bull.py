from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd


def _num(frame: pd.DataFrame, column: str) -> pd.Series:
    return pd.to_numeric(frame[column], errors="coerce")


def _news_veto(frame: pd.DataFrame) -> pd.Series:
    text = frame["Daily_Digest"].fillna("").astype(str)
    backup = frame["News_Title"].fillna("").astype(str)
    text = text.where(text.str.strip().ne(""), backup).str.lower()
    patterns = [
        "atm offering",
        "at-the-market",
        "secondary offering",
        "follow-on offering",
        "public offering",
        "dilution",
        "sec investigation",
        "fraud",
        "trading halt",
        "halted",
    ]
    return text.str.contains("|".join(patterns), regex=True, na=False)


def _earnings_soon(frame: pd.DataFrame) -> pd.Series:
    earnings = pd.to_datetime(frame["Earnings_Date"], errors="coerce")
    run = pd.to_datetime(frame["Run_Date"], errors="coerce")
    result: list[bool] = []
    for run_date, earnings_date in zip(run, earnings):
        if pd.isna(run_date) or pd.isna(earnings_date) or earnings_date < run_date:
            result.append(False)
        else:
            result.append(np.busday_count(run_date.date(), earnings_date.date()) <= 5)
    return pd.Series(result, index=frame.index)


def _cms(frame: pd.DataFrame) -> pd.Series:
    week = _num(frame, "Performance_Week__num")
    month = _num(frame, "Performance_Month__num")
    quarter = _num(frame, "Performance_Quarter__num")
    high52 = _num(frame, "Field_52_Week_High__num")
    change = _num(frame, "Change__num")
    score = 100 * (0.25 * week + 0.45 * month + 0.15 * quarter)
    score += np.select([high52 >= -0.05, high52 >= -0.10, high52 >= -0.15], [5, 3, 1], default=0)
    ratio = week / month.where(month > 0)
    exhaustion = np.select(
        [ratio > 0.70, ratio >= 0.50, ratio >= 0.20, (ratio < 0.20) & (week > 0)],
        [-8, -3, 0, 2],
        default=0,
    )
    score += np.where(month > 0, exhaustion, 0)
    score += np.where((change >= -0.03) & (change <= 0.03) & (week > 0), 3, 0)
    return score


def _base_clean(day: pd.DataFrame) -> pd.DataFrame:
    frame = day.copy()
    price = _num(frame, "Price__num")
    rvol = _num(frame, "Relative_Volume__num")
    float_m = _num(frame, "Shares_Float__num")
    average_volume_k = _num(frame, "Average_Volume__num")
    quarter = _num(frame, "Performance_Quarter__num")
    base = (
        (price >= 2)
        & (rvol >= 0.70)
        & float_m.between(7.5, 140)
        & (average_volume_k >= 100)
        & (quarter <= 1.75)
    )
    base &= ~_earnings_soon(frame) & ~_news_veto(frame)
    frame = frame[base].copy()
    if frame.empty:
        frame["CMS"] = pd.Series(dtype=float)
        return frame
    frame["CMS"] = _cms(frame)
    dollar_volume = _num(frame, "Average_Volume__num") * 1000 * _num(frame, "Price__num")
    top_tier = frame["CMS"] >= frame["CMS"].quantile(0.90)
    return frame[(dollar_volume >= 500_000) | ((dollar_volume >= 350_000) & top_tier)].copy()


def _regime_and_sectors(frame: pd.DataFrame, previous: Counter[str]):
    if frame.empty:
        return "NO_DATA", [], set(), [], Counter(), 0.0, pd.DataFrame()
    green = float((_num(frame, "Change__num") > 0).mean())
    regime = "OVERHEATED" if green > 0.80 else ("NORMAL" if green >= 0.40 else "WASHOUT")
    sectors = (
        frame.groupby("Sector", dropna=False)
        .agg(
            Weekly=("Performance_Week__num", "median"),
            Green=("Change__num", lambda x: (pd.to_numeric(x, errors="coerce") > 0).mean()),
            Near52=("Field_52_Week_High__num", lambda x: (pd.to_numeric(x, errors="coerce") >= -0.10).mean()),
        )
        .sort_values("Weekly", ascending=False)
    )
    raw_top = list(sectors.head(3).index)
    confirmed = [sector for sector in raw_top if sectors.loc[sector, "Green"] >= 0.50]
    if not confirmed:
        confirmed = raw_top
    emerging = [
        sector
        for sector in sectors.index
        if sector not in raw_top and sectors.loc[sector, "Green"] > 0.80 and sectors.loc[sector, "Near52"] > 0.50
    ]
    streak: Counter[str] = Counter()
    for sector in emerging:
        streak[sector] = previous[sector] + 1
    for sector in confirmed:
        streak[sector] = max(streak[sector], previous[sector] + 1)
    confirmed_all = set(confirmed) | {sector for sector in emerging if streak[sector] >= 2}
    return regime, raw_top, confirmed_all, emerging, streak, green, sectors


def select_tiers(day: pd.DataFrame, previous_streak: Counter[str]):
    frame = _base_clean(day)
    regime, raw_top, confirmed, emerging, new_streak, green, sector_table = _regime_and_sectors(frame, previous_streak)
    buy_cap = 2 if regime == "OVERHEATED" else (1 if regime == "WASHOUT" else 3)
    small = frame[_num(frame, "Market_Cap__num").between(300, 5000) & frame["Sector"].isin(confirmed)].copy()
    if regime == "WASHOUT":
        small = small[_num(small, "Change__num") > 0]
    first_sight = [
        sector
        for sector in emerging
        if not sector_table.empty and sector_table.loc[sector, "Green"] > 0.85 and new_streak[sector] == 1
    ]
    early = (
        frame[frame["Sector"].isin(first_sight) & _num(frame, "Market_Cap__num").between(300, 5000)]
        .sort_values(["CMS", "Ticker"], ascending=[False, True])
        .head(1)
    )
    small_pool = (
        pd.concat([small, early], ignore_index=False)
        .drop_duplicates("Evidence_ID")
        .sort_values(["CMS", "Ticker"], ascending=[False, True])
    )
    buy = small_pool.head(buy_cap)
    hold = small_pool.iloc[buy_cap:10]
    micro = (
        frame[_num(frame, "Market_Cap__num").between(100, 300) & frame["Sector"].isin(confirmed)]
        .sort_values(["CMS", "Ticker"], ascending=[False, True])
        .head(5)
    )
    top_industries = (
        list(frame.groupby("Industry", dropna=False)["Performance_Week__num"].median().sort_values(ascending=False).head(5).index)
        if not frame.empty
        else []
    )
    combined = (
        frame[frame["Sector"].isin(confirmed) | frame["Industry"].isin(top_industries)]
        .sort_values(["CMS", "Ticker"], ascending=[False, True])
        .head(5)
    )
    audit = {
        "Run_Date": str(day["Run_Date"].iloc[0])[:10],
        "Entry_Session": str(day["Entry_Session"].iloc[0])[:10],
        "Raw_Rows": len(day),
        "Clean_Rows": len(frame),
        "Green_Share": green,
        "Regime": regime,
        "Top_Sectors": "|".join(map(str, raw_top)),
        "Confirmed_Sectors": "|".join(map(str, confirmed)),
        "Emerging_Sectors": "|".join(map(str, emerging)),
        "BUY_Picks": len(buy),
        "HOLD_Picks": len(hold),
        "MICRO_Picks": len(micro),
        "COMBINED_Picks": len(combined),
    }
    return {"BUY": buy, "HOLD": hold, "MICRO_TOP5": micro, "COMBINED_TOP5": combined}, new_streak, audit

