import json
from pathlib import Path

import pandas as pd

from screener.finviz_export import (
    FINVIZ_COLUMNS,
    finviz_compatible_exports,
    write_finviz_exports,
)


ROOT = Path(__file__).resolve().parents[1]


def test_contract_fixture_matches_exact_reference_header():
    fixture = json.loads((ROOT / "docs/reference/finviz_compatible_schema.json").read_text())
    assert fixture["column_count"] == 72
    assert fixture["rows"] == 710
    assert fixture["columns"] == list(FINVIZ_COLUMNS)
    assert fixture["sha256"] == "5ad774aee17cd014d9ebda38d3d9fd34bb04b7f207a64f9d09353bf52b74c766"


def test_formats_reference_units_and_keeps_extra_metadata():
    frame = pd.DataFrame([{
        "Ticker": "ABC", "Market Cap": 2_789_280_000, "Sales": 3_367_670_000,
        "Shares Float": 87_060_000, "Short Interest": 20_940_000,
        "Average Volume": 1_629_910, "EPS (ttm)": -12.456,
        "EPS Growth This Year": -23.69, "Revenue Surprise %": 2.56,
        "Price": 29.3, "Prev Close": 29.456, "Volume": 2_574_491,
        "Trades": 16_770.0, "5-Year High": 118.12, "5-Year Low": -75.2,
        "Price Source": "fixture quote", "Daily Digest Method": "fixture",
    }])

    primary, extras = finviz_compatible_exports(frame)

    assert list(primary.columns) == list(FINVIZ_COLUMNS)
    assert primary.loc[0, "No."] == "1"
    assert primary.loc[0, "Market Cap"] == "2789.28"
    assert primary.loc[0, "Sales"] == "3367.67"
    assert primary.loc[0, "Shares Float"] == "87.06"
    assert primary.loc[0, "Short Interest"] == "20.94"
    assert primary.loc[0, "Average Volume"] == "1629.91"
    assert primary.loc[0, "EPS (ttm)"] == "-12.46"
    assert primary.loc[0, "EPS Growth This Year"] == "-23.69%"
    assert primary.loc[0, "Revenue Surprise"] == "2.56%"
    assert primary.loc[0, "Price"] == "29.30"
    assert primary.loc[0, "Prev Close"] == "29.46"
    assert primary.loc[0, "Volume"] == "2574491"
    assert primary.loc[0, "Trades"] == "16770"
    assert list(extras.columns) == [
        "Ticker", "Revenue Surprise %", "5-Year High", "5-Year Low", "Price Source", "Daily Digest Method"
    ]
    assert extras.loc[0, "Ticker"] == "ABC"
    assert extras.loc[0, "5-Year High"] == 118.12
    assert extras.loc[0, "5-Year Low"] == -75.2


def test_all_time_fields_require_lifetime_distance_values_and_missing_stays_blank():
    frame = pd.DataFrame([
        {"Ticker": "NO-RANGE", "5-Year High": 80.0, "5-Year Low": -60.0},
        {"Ticker": "PRICE-ONLY", "All-Time High": 100.0, "All-Time Low": 25.0,
         "All-Time High/Low Period": "lifetime"},
        {"Ticker": "WITH-RANGE", "All-Time High": 100.0, "All-Time Low": 50.0,
         "All-Time High/Low Period": "lifetime", "From All-Time High %": -20.0,
         "From All-Time Low %": 60.0},
    ])

    primary, extras = finviz_compatible_exports(frame)

    assert primary["All-Time High"].tolist() == ["", "", "-20.00%"]
    assert primary["All-Time Low"].tolist() == ["", "", "60.00%"]
    assert extras.loc[0, "5-Year High"] == 80.0
    assert extras.loc[0, "5-Year Low"] == -60.0
    assert extras.loc[1, "All-Time High Price"] == 100.0
    assert extras.loc[1, "All-Time Low Price"] == 25.0
    assert extras.loc[2, "All-Time High Price"] == 100.0
    assert extras.loc[2, "All-Time Low Price"] == 50.0


def test_explicit_five_year_period_moves_misnamed_range_values_to_extras():
    frame = pd.DataFrame([{
        "Ticker": "ABC", "All-Time High": 100.0, "All-Time Low": 50.0,
        "From All-Time High %": -20.0, "From All-Time Low %": 60.0,
        "All-Time High Date": "2025-03-10", "All-Time Low Date": "2024-05-02",
        "All-Time High/Low Period": "rolling five years",
        "All-Time High/Low Source": "source fixture",
    }])

    primary, extras = finviz_compatible_exports(frame)

    assert primary.loc[0, "All-Time High"] == ""
    assert primary.loc[0, "All-Time Low"] == ""
    assert extras.loc[0, "5-Year High"] == 100.0
    assert extras.loc[0, "5-Year Low"] == 50.0
    assert extras.loc[0, "5-Year High Date"] == "2025-03-10"
    assert extras.loc[0, "5-Year Low Date"] == "2024-05-02"
    assert extras.loc[0, "Reported Range Period"] == "rolling five years"
    assert extras.loc[0, "Reported Range Source"] == "source fixture"
    assert "All-Time High" not in extras.columns
    assert "All-Time Low" not in extras.columns


def test_ownership_transaction_values_require_supported_status_and_provenance():
    finviz_provenance = {
        "Insider Transactions Status": "FINVIZ_REPORTED_OWNERSHIP_CHANGE_PERIOD_UNKNOWN",
        "Insider Transactions Source": "Finviz (finvizfinance scraper)",
        "Insider Transactions Source Definition": "Percent change in total insider ownership",
        "Insider Transactions Definition URL": "https://finviz.com/help/screener",
        "Insider Transactions Source URL": "https://finviz.com/quote.ashx?t=FINVIZ",
    }
    frame = pd.DataFrame([
        {"Ticker": "EXACT", "Insider Transactions": -2.5,
         "Insider Transactions Status": "OK_EXPLICIT_TOTAL_POSITION_CHANGE"},
        {"Ticker": "FINVIZ", "Insider Transactions": 1.25, **finviz_provenance},
        {"Ticker": "WRONG-SOURCE", "Insider Transactions": 9.0,
         **{**finviz_provenance, "Insider Transactions Source": "Other",
            "Insider Transactions Source URL": "https://finviz.com/quote.ashx?t=WRONG-SOURCE"}},
        {"Ticker": "MISMATCH", "Insider Transactions": 8.5,
         **{**finviz_provenance,
            "Insider Transactions Source URL": "https://finviz.com/quote.ashx?t=FINVIZ"}},
        {"Ticker": "SAMPLE", "Institutional Transactions": 3.0,
         "Institutional Transactions Status": "OK_LISTED_HOLDER_SAMPLE"},
    ])

    primary, _ = finviz_compatible_exports(frame)

    assert primary["Insider Transactions"].tolist() == ["-2.50%", "1.25%", "", "", ""]
    assert primary["Institutional Transactions"].tolist() == ["", "", "", "", ""]


def test_writer_uses_expected_files_and_immutable_or_replace_mode(tmp_path):
    primary_path, details_path = write_finviz_exports(
        tmp_path, pd.DataFrame([{"Ticker": "ABC", "Price": 1.2, "Price Source": "one"}]), immutable=False)
    assert primary_path.name == "finviz.csv"
    assert details_path.name == "screener_details.csv"
    assert pd.read_csv(primary_path, keep_default_na=False, dtype=str).loc[0, "Price"] == "1.20"
    assert pd.read_csv(details_path, keep_default_na=False).loc[0, "Price Source"] == "one"

    write_finviz_exports(
        tmp_path, pd.DataFrame([{"Ticker": "XYZ", "Price": 5.6, "Price Source": "two"}]), immutable=False)
    assert pd.read_csv(primary_path, keep_default_na=False, dtype=str).loc[0, "Ticker"] == "XYZ"

    immutable_dir = tmp_path / "immutable"
    immutable_primary, _ = write_finviz_exports(
        immutable_dir, pd.DataFrame([{"Ticker": "LOCK", "Price": 4.0}]), immutable=True)
    immutable_bytes = immutable_primary.read_bytes()
    try:
        write_finviz_exports(
            immutable_dir, pd.DataFrame([{"Ticker": "OTHER", "Price": 8.0}]), immutable=True)
    except ValueError as exc:
        assert "overwrite" in str(exc).lower() or "conflict" in str(exc).lower()
    else:
        raise AssertionError("Immutable export accepted changed data")
    assert immutable_primary.read_bytes() == immutable_bytes


def test_missing_and_invalid_numeric_values_export_as_empty():
    primary, _ = finviz_compatible_exports(pd.DataFrame([{
        "Ticker": "ABC", "Price": float("nan"), "Change": "-",
        "Market Cap": "not reported", "Shares Float": None,
    }]))

    assert primary.loc[0, "Price"] == ""
    assert primary.loc[0, "Change"] == ""
    assert primary.loc[0, "Market Cap"] == ""
    assert primary.loc[0, "Shares Float"] == ""


def test_duplicate_input_headers_are_rejected():
    try:
        finviz_compatible_exports(pd.DataFrame([["ABC", "DEF"]], columns=["Ticker", "Ticker"]))
    except ValueError as exc:
        assert "unique" in str(exc)
    else:
        raise AssertionError("Duplicate headers must be rejected")
