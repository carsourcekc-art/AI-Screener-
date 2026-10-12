"""Daily candidate priority and a stable, bounded research detail cohort."""
from __future__ import annotations

import hashlib
import math

import pandas as pd

from .profiles import truth_values


DEFAULT_POLICY = {
    "research_detail_limit": 500,
    "yahoo_max_inflight": 2,
    "yahoo_spacing_seconds": 1.0,
    "yahoo_cooldown_seconds": 60.0,
    "yahoo_optional_request_limit": 1000,
}


def validate_collection_policy(raw=None):
    raw = {} if raw is None else raw
    if not isinstance(raw, dict) or set(raw) - set(DEFAULT_POLICY):
        raise ValueError("Invalid collection request policy")
    policy = {**DEFAULT_POLICY, **raw}
    for name in ("research_detail_limit", "yahoo_max_inflight", "yahoo_optional_request_limit"):
        value = policy[name]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a nonnegative integer")
    if not 1 <= policy["yahoo_max_inflight"] <= 2:
        raise ValueError("Yahoo concurrency must be one or two")
    for name in ("yahoo_spacing_seconds", "yahoo_cooldown_seconds"):
        value = policy[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be a finite positive number")
    return policy


def plan_details(technical, universe_symbols, research_limit=500):
    """Keep every current price candidate; sampling never caps daily candidates.

    The research cohort depends only on the listing symbols, not returns,
    future outcomes or daily membership. An unchanged listing set yields the
    same cohort every day. Cheap bars remain archived for the entire universe.
    """
    if isinstance(research_limit, bool) or not isinstance(research_limit, int) or research_limit < 0:
        raise ValueError("Invalid research detail limit")
    symbols = sorted(set(str(s) for s in universe_symbols if pd.notna(s)),
                     key=lambda s: (hashlib.sha256(s.encode()).hexdigest(), s))
    cohort = set(symbols[:research_limit])
    frame = technical.copy()
    current = truth_values(frame["Current Price Filter Match"])
    research = frame["Yahoo Ticker"].isin(cohort) & ~current
    frame["Detail Collection Tier"] = "PRICE_ONLY_ARCHIVE"
    frame.loc[research, "Detail Collection Tier"] = "RESEARCH_SAMPLE"
    frame.loc[current, "Detail Collection Tier"] = "CURRENT_CANDIDATE"
    chosen = frame.loc[current | research].sort_values(
        "Current Price Filter Match", ascending=False, kind="stable").copy()
    report = {"research_detail_limit": research_limit,
              "research_cohort_symbols": sorted(cohort),
              "current_candidate_rows": int(current.sum()),
              "research_detail_rows": int(research.sum()),
              "price_only_rows": int((~(current | research)).sum())}
    return frame, chosen, report
