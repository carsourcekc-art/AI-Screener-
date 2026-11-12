"""Offline checks of unit boundaries, source preservation and display gaps."""
import ast
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from screener.compact import export_frame
from screener.finviz_export import details_frame, finviz_frame, write_finviz_exports


ROOT = Path(__file__).resolve().parents[1]


def test_legacy_recovery_does_not_scale_display_units_twice(tmp_path):
    raw = pd.DataFrame([{"Ticker": "ABC", "Market Cap": 2_789_280_000,
                         "Shares Float": 87_060_000, "Average Volume": 1_629_910,
                         "Change": 1.7, "Revenue Surprise %": 2.56, "Price": 29.956}])
    columns = ["Ticker", "Market Cap", "Shares Float", "Average Volume", "Change",
               "Revenue Surprise", "Price"]
    legacy = export_frame(raw, {"columns": columns, "percent_columns": ["Change", "Revenue Surprise"]})
    expected = finviz_frame(raw)
    actual = finviz_frame(legacy, input_format="legacy")
    pd.testing.assert_frame_equal(expected, actual)
    primary, details = write_finviz_exports(tmp_path, legacy, input_format="legacy")
    assert pd.read_csv(primary, dtype=str).at[0, "Market Cap"] == "2789.28"
    assert pd.read_csv(details).at[0, "Market Cap"] == 2789.28
    with pytest.raises(ValueError, match="input_format"):
        finviz_frame(raw, input_format="guessed")


def test_unknown_or_negated_lifetime_basis_is_never_treated_as_all_time():
    frame = pd.DataFrame([{"Ticker": "NONE", "All-Time High": 120, "All-Time Low": 3},
                          {"Ticker": "FIVE", "All-Time High": 120, "All-Time Low": 3,
                           "All-Time High/Low Period": "rolling five years"},
                          {"Ticker": "NEGATED", "All-Time High": 120,
                           "All-Time High/Low Period": "not lifetime"},
                          {"Ticker": "EXPLICIT", "All-Time High": 120, "All-Time Low": 3,
                           "All-Time High/Low Period": "lifetime",
                           "From All-Time High %": -50, "From All-Time Low %": 1900}])
    primary = finviz_frame(frame)
    assert "All-Time High" not in primary and "All-Time Low" not in primary
    assert primary["5-Year High"].tolist() == ["", "", "", ""]
    assert primary["5-Year Low"].tolist() == ["", "", "", ""]
    pd.testing.assert_frame_equal(details_frame(frame), frame)


def test_primary_five_year_distances_preserve_raw_price_levels():
    raw = pd.DataFrame([
        {"Ticker": "EXPLICIT", "Price": 80, "5-Year High": 100, "5-Year Low": 20,
         "From 5-Year High %": -20, "From 5-Year Low %": 300},
        {"Ticker": "DERIVED", "Price": 80, "5-Year High": 100, "5-Year Low": 20},
        {"Ticker": "MISSING", "Price": 80, "All-Time High": 160,
         "From All-Time High %": -50, "All-Time High/Low Period": "lifetime"},
    ])
    primary = finviz_frame(raw)
    assert len(primary.columns) == 137
    assert primary["5-Year High"].tolist() == ["-20.00%", "-20.00%", ""]
    assert primary["5-Year Low"].tolist() == ["300.00%", "300.00%", ""]
    pd.testing.assert_frame_equal(details_frame(raw), raw)


def test_counts_are_nonnegative_integers_and_original_invalid_values_remain_in_details():
    frame = pd.DataFrame({"Ticker": ["A", "B", "C", "D", "E"],
                          "Trades": [0, 5.5, -1, float("inf"), 16770],
                          "Volume": [0, 2.1, -2, float("nan"), 2_574_491]})
    primary = finviz_frame(frame)
    assert primary["Trades"].tolist() == ["0", "", "", "", "16770"]
    assert primary["Volume"].tolist() == ["0", "", "", "", "2574491"]
    assert details_frame(frame).at[1, "Trades"] == 5.5


def test_dates_show_reference_format_and_keep_unknown_times_date_only():
    frame = pd.DataFrame([
        {"Ticker": "CLOCK", "Earnings Date": "2026-11-04T21:30:00Z",
         "News Time": "2026-10-27 03:12 PM ET", "News Published At": "2026-10-27T19:12:24Z"},
        {"Ticker": "DAY", "Earnings Date": "2026-11-04", "News Published At": "2026-10-27"},
        {"Ticker": "INVALID", "Earnings Date": "pending", "News Time": "invalid"},
    ])
    primary = finviz_frame(frame)
    assert primary["Earnings Date"].tolist() == ["11/4/2026 4:30:00 PM", "11/4/2026", ""]
    assert "News Time" not in primary
    from screener.finviz_export import finviz_compatible_exports
    legacy = finviz_compatible_exports(frame)[0]
    assert legacy["News Time"].tolist() == ["2026-10-27 15:12:24", "2026-10-27", ""]
    assert details_frame(frame).at[0, "News Published At"] == "2026-10-27T19:12:24Z"


def test_detail_csv_preserves_every_original_column_and_precision(tmp_path):
    raw = pd.DataFrame([{"Ticker": "ABC", "Price": 29.956789, "Market Cap": 2_789_280_001,
                         "Revenue Surprise %": 2.56789, "5-Year High": 123.456789,
                         "From 5-Year High %": -20.987654, "Source Evidence": '{"value": 3.14159265}',
                         "Insider Transactions": 9, "Insider Transactions Status": "ESTIMATE"}])
    before = raw.copy(deep=True)
    _, details = write_finviz_exports(tmp_path, raw)
    restored = pd.read_csv(details, keep_default_na=False)
    pd.testing.assert_frame_equal(restored, raw)
    pd.testing.assert_frame_equal(raw, before)
    assert finviz_frame(raw).at[0, "Insider Transactions"] == ""
    report = json.loads((tmp_path / "finviz_export_report.json").read_text())
    assert report["columns"] == 137 and report["rows"] == 1
    assert report["sha256"][details.name] == hashlib.sha256(details.read_bytes()).hexdigest()


def test_rsi_of_monotonically_rising_prices_is_100_after_warmup():
    # Execute only the actual pure function, never the collector entrypoint.
    source = ast.parse((ROOT / "collectors/smcolab_extended.py").read_text())
    definition = next(node for node in source.body if isinstance(node, ast.FunctionDef) and node.name == "wilder_rsi")
    namespace = {"pd": pd, "np": np}
    exec(compile(ast.Module(body=[definition], type_ignores=[]), "collector_rsi", "exec"), namespace)
    rsi = namespace["wilder_rsi"](pd.Series(range(1, 31), dtype=float))
    assert rsi.iloc[:14].isna().all()
    assert rsi.iloc[14:].eq(100).all()
    falling = namespace["wilder_rsi"](pd.Series(range(30, 0, -1), dtype=float))
    assert falling.iloc[14:].eq(0).all()
