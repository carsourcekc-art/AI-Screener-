"""Use saved source fixtures only; never import the collecting script."""
import ast
from pathlib import Path
from types import SimpleNamespace
import time

import numpy as np
import pandas as pd
import pytest

from collectors.field_enrichment import TestedEnrichment


SOURCE = Path(__file__).resolve().parents[1] / "collectors" / "smcolab_extended.py"


def helpers():
    names = {"safe_number", "safe_percent", "first_value", "fetch_company_bundle",
             "migrate_yahoo_quarterly_eps_cache_record", "pct_change_from_latest",
             "distance_percent", "wilder_rsi", "wilder_atr", "consecutive_days",
             "technical_snapshot"}
    tree = ast.parse(SOURCE.read_text())
    selected = ast.Module(body=[node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names], type_ignores=[])
    namespace = {"np": np, "pd": pd, "time": time, "COMPACT_MODE": True,
                 "next_earnings_date": lambda *_: (np.nan, np.nan)}
    exec(compile(selected, str(SOURCE), "exec"), namespace)
    return namespace


@pytest.mark.parametrize("earnings_growth", [.5, 0, -.25])
def test_yahoo_total_earnings_growth_never_fills_eps(earnings_growth, tmp_path):
    ns = helpers()
    # Earnings 100 -> 150 and diluted shares 100 -> 125 gives EPS 1 -> 1.2:
    # total earnings growth is 50%, whereas diluted EPS growth is 20%.
    info = {"earningsQuarterlyGrowth": earnings_growth, "revenueGrowth": .3}
    ns["yf"] = SimpleNamespace(Ticker=lambda _: SimpleNamespace(get_info=lambda: info))
    row = ns["fetch_company_bundle"]("ABC")
    assert "Fundamental Error" not in row
    assert pd.isna(row["EPS Growth Quarter Over Quarter"])
    assert row["Earnings Growth Quarter YoY"] == earnings_growth * 100
    assert row["Sales Growth Quarter Over Quarter"] == 30

    client = TestedEnrichment("2026-10-30", "2026-10-30T20:00:00Z", tmp_path, tmp_path)
    client.tv_loaded = True
    frame = pd.DataFrame([{**row, "Ticker": "ABC"}])
    client.apply_tradingview(frame)
    assert pd.isna(frame.at[0, "EPS Growth Quarter Over Quarter"])
    assert frame.at[0, "Earnings Growth Quarter YoY"] == earnings_growth * 100

    client.tv = {"ABC": {"earnings_per_share_diluted_yoy_growth_fq": 20}}
    client.apply_tradingview(frame)
    assert frame.at[0, "EPS Growth Quarter Over Quarter"] == 20
    assert frame.at[0, "Earnings Growth Quarter YoY"] == earnings_growth * 100


def test_legacy_yahoo_cache_separates_proxy_before_fresh_or_stale_reuse():
    migrate = helpers()["migrate_yahoo_quarterly_eps_cache_record"]
    record = {"data": {"EPS Growth Quarter Over Quarter": 50,
                       "EPS Growth This Year": -25}}
    assert migrate(record)
    assert pd.isna(record["data"]["EPS Growth Quarter Over Quarter"])
    assert record["data"]["Earnings Growth Quarter YoY"] == 50
    assert record["data"]["EPS Growth This Year"] == -25
    assert not migrate(record)
    already_separated = {"data": {"EPS Growth Quarter Over Quarter": np.nan,
                                  "Earnings Growth Quarter YoY": 30}}
    assert migrate(already_separated)
    assert already_separated["data"]["Earnings Growth Quarter YoY"] == 30


@pytest.mark.parametrize("compact", [False, True])
def test_annual_performance_uses_252_observations_inclusive(compact):
    ns = helpers()
    dates = pd.bdate_range("2025-10-01", periods=253)
    close = np.arange(100., 353.)
    frame = pd.DataFrame({"Open": close, "High": close + 1, "Low": close - 1,
                          "Close": close, "Volume": 1000}, index=dates)
    ns.update(COMPACT_MODE=compact, TARGET_DATE=dates[-1],
              TARGET_DATE_STR=str(dates[-1].date()), output_symbol=lambda x: x)
    result = ns["technical_snapshot"](frame, "ABC")
    assert result["Performance (Year)"] == pytest.approx((352 / 101 - 1) * 100)
