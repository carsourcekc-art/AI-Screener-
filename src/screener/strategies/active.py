from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd

from .alpha_components import select_daily


def _rank_percentile(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").rank(method="average", pct=True)


def _r17(frame: pd.DataFrame) -> pd.DataFrame:
    e0115 = select_daily(frame, "V3R13-E0115")
    r1073 = select_daily(frame, "V3R8-1073")
    al0516 = select_daily(frame, "AL0516")
    components = [e0115.index.tolist(), r1073.index.tolist(), al0516.index.tolist()]
    votes = Counter(idx for component in components for idx in component)
    union = sorted(votes)
    gap = _rank_percentile(frame["Gap__num"])
    ah_volume = _rank_percentile(frame["After_Hours_Volume__num"])
    ah_change = _rank_percentile(frame["After_Hours_Change__num"])
    volume = pd.to_numeric(frame["Volume__num"], errors="coerce")
    score = pd.Series(np.nan, index=frame.index)
    for idx in union:
        if pd.isna(gap[idx]) or gap[idx] < 0.60:
            continue
        score[idx] = (
            0.49 * gap[idx]
            + 0.11 * (0 if pd.isna(ah_volume[idx]) else ah_volume[idx])
            + 0.20 * (0 if pd.isna(ah_change[idx]) else 1 - ah_change[idx])
            + 0.20 * (votes[idx] / 3)
        )
    eligible = [idx for idx in union if pd.notna(score[idx])]
    eligible.sort(
        key=lambda idx: (
            -score[idx],
            -(-np.inf if pd.isna(volume[idx]) else volume[idx]),
            str(frame.at[idx, "Ticker"]),
        )
    )
    chosen = eligible[:5]
    out = frame.loc[chosen, ["Ticker", "Company", "Sector"]].copy()
    out["Score"] = [score[idx] for idx in chosen]
    out["Rank"] = range(1, len(out) + 1)
    return out


def _r18(frame: pd.DataFrame, r17: pd.DataFrame | None = None) -> pd.DataFrame:
    r17 = _r17(frame) if r17 is None else r17
    e0115 = select_daily(frame, "V3R13-E0115")
    r1073 = select_daily(frame, "V3R8-1073")
    votes = Counter(r17.index.tolist() + e0115.index.tolist() + r1073.index.tolist())
    insider = 1 - _rank_percentile(frame["Insider_Transactions__num"])
    volume = pd.to_numeric(frame["Volume__num"], errors="coerce")
    score = pd.Series(np.nan, index=frame.index)
    for idx in sorted(votes):
        if pd.isna(insider[idx]) or insider[idx] < 0.60:
            continue
        score[idx] = 0.22 * insider[idx] + 0.78 * (votes[idx] / 3)
    eligible = [idx for idx in votes if pd.notna(score[idx])]
    eligible.sort(
        key=lambda idx: (
            -score[idx],
            -(-np.inf if pd.isna(volume[idx]) else volume[idx]),
            str(frame.at[idx, "Ticker"]),
        )
    )
    chosen: list[int] = []
    sectors: Counter[str] = Counter()
    for idx in eligible:
        sector = str(frame.at[idx, "Sector"])
        if sectors[sector] >= 1:
            continue
        sectors[sector] += 1
        chosen.append(idx)
        if len(chosen) == 7:
            break
    out = frame.loc[chosen, ["Ticker", "Company", "Sector"]].copy()
    out["Score"] = [score[idx] for idx in chosen]
    out["Rank"] = range(1, len(out) + 1)
    return out


def _r8(frame: pd.DataFrame) -> pd.DataFrame:
    out = select_daily(frame, "V3R8-1073").copy()
    if out.empty:
        return pd.DataFrame(columns=["Ticker", "Company", "Sector", "Rank"])
    out = out[["Ticker", "Company", "Sector"]]
    out["Rank"] = range(1, len(out) + 1)
    return out


def run_alpha_strategies(frame: pd.DataFrame) -> dict[str, pd.DataFrame]:
    r17 = _r17(frame)
    return {
        "V3R18-0213": _r18(frame, r17),
        "V3R17-0313": r17,
        "V3R8-1073": _r8(frame),
    }

