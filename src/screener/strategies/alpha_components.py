from __future__ import annotations

from collections import Counter, defaultdict

import numpy as np
import pandas as pd


def select_daily(frame: pd.DataFrame, prompt: str) -> pd.DataFrame:
    """Exact preserved E0115, V3R8-1073, and AL0516 replay logic."""
    f = frame.copy()

    def pct(column: str) -> pd.Series:
        return pd.to_numeric(f[column + "__num"], errors="coerce").rank(pct=True, method="average")

    ah = pct("After_Hours_Change")
    h4 = pct("Performance_4_Hours")
    change = pct("Change")
    week = pct("Performance_Week")
    month = pct("Performance_Month")
    sales = pct("Sales")
    sector_ah = ah.groupby(f.Sector, dropna=False).rank(method="average", pct=True)
    sector_4h = h4.groupby(f.Sector, dropna=False).rank(method="average", pct=True)
    short = pd.concat([h4, change, ah], axis=1).mean(axis=1, skipna=True)
    medium = pd.concat([week, month], axis=1).mean(axis=1, skipna=True)
    count = f.Ticker.groupby(f.Industry, dropna=False).transform("count")
    short = short.groupby(f.Industry, dropna=False).transform("mean").where(count >= 3)
    medium = medium.groupby(f.Industry, dropna=False).transform("mean").where(count >= 3)
    news = (
        f.News_Title.fillna("").astype(str).str.strip().ne("")
        | f.Daily_Digest.fillna("").astype(str).str.strip().ne("")
    ).astype(float)
    veto_sales = np.isfinite(sales) & ((1 - sales) >= 0.8)

    def scored(score: pd.Series, mask: pd.Series, count_: int) -> list[int]:
        eligible = mask & np.isfinite(score)
        return (
            f.assign(_s=score)[eligible]
            .sort_values(["_s", "Ticker"], ascending=[False, True], kind="stable")
            .head(count_)
            .index.tolist()
        )

    components: dict[str, list[int]] = {}
    components["AL0516"] = (
        f.assign(_r=h4)[h4.le(0.15)]
        .sort_values(["_r", "Volume__num", "Ticker"], ascending=[True, False, True], kind="stable")
        .head(3)
        .index.tolist()
    )
    if prompt == "AL0516":
        return f.loc[components["AL0516"]].copy()

    components["V3R6-A00490"] = scored(1 - sector_ah, ~veto_sales, 5)
    score = ((1 - ah) + (1 - news)) / 2

    def legacy(count_: int, threshold: float) -> list[int]:
        veto_short = np.isfinite(short) & ((1 - short) >= threshold)
        veto_4h = np.isfinite(h4) & (h4 >= 0.8)
        return scored(score, ~veto_sales & ~veto_short & ~veto_4h, count_)

    components["V3R7-00001"] = legacy(3, 0.8)
    components["V3R7-00018"] = legacy(5, 0.75)
    matrix = pd.concat([1 - ah, medium, short], axis=1)
    votes = (matrix >= 0.6).sum(axis=1)
    valid = (
        matrix.notna().all(axis=1)
        & (votes >= 2)
        & np.isfinite(sector_4h)
        & ((1 - sector_4h) >= 0.65)
        & ~veto_sales
    )
    components["V3R7-00802"] = scored(100 * votes + matrix.mean(axis=1), valid, 5)

    if prompt == "V3R13-E0115":
        selected = ["AL0516", "V3R6-A00490", "V3R7-00802"]
        weights = [1, 1, 1]
        depth = 3
    elif prompt == "V3R8-1073":
        selected = ["V3R6-A00490", "V3R7-00001", "V3R7-00018", "V3R7-00802"]
        weights = [1, 1, 2, 1]
        depth = 5
    else:
        raise ValueError(prompt)

    counts: Counter[int] = Counter()
    scores: defaultdict[int, float] = defaultdict(float)
    for component, weight in zip(selected, weights):
        for rank, idx in enumerate(components[component], 1):
            counts[idx] += 1
            scores[idx] += weight * (1 + (depth - rank + 1) / depth)
    eligible = [idx for idx in counts if counts[idx] >= 2]
    eligible.sort(key=lambda idx: (-scores[idx], str(f.at[idx, "Ticker"])))
    return f.loc[eligible[:5]].copy()

