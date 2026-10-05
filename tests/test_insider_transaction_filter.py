import ast
from datetime import date
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]


def load_filter():
    source = (ROOT / "collectors/smcolab_extended.py").read_text()
    tree = ast.parse(source)
    node = next(
        item for item in tree.body
        if isinstance(item, ast.FunctionDef)
        and item.name == "_filter_form4_transactions"
    )
    namespace = {"pd": pd}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<collector>", "exec"), namespace)
    return namespace[node.name]


def test_filters_transaction_dates_to_lookback_and_asof_day():
    apply_filter = load_filter()
    rows = [
        {"Insider Name": "A", "Transaction Date": "2026-04-01", "Transaction Code": "P",
         "Shares": 100, "Price": 2, "Post Shares": 1000, "Filing Date": "2026-04-02"},
        {"Insider Name": "B", "Transaction Date": "2026-04-02", "Transaction Code": "P",
         "Shares": 200, "Price": 2, "Post Shares": 2000, "Filing Date": "2026-09-30"},
        {"Insider Name": "C", "Transaction Date": "2026-10-03", "Transaction Code": "S",
         "Shares": 300, "Price": 2, "Post Shares": 3000, "Filing Date": "2026-10-04"},
    ]
    result = apply_filter(rows, date(2026, 4, 2), date(2026, 10, 2))
    assert result["Insider Name"].tolist() == ["B"]


def test_exact_duplicate_from_amendment_keeps_latest_filing_once():
    apply_filter = load_filter()
    common = {
        "Insider Name": "A", "Transaction Date": "2026-09-30",
        "Transaction Code": "P", "Shares": 100, "Price": 2, "Post Shares": 1000,
    }
    rows = [
        {**common, "Filing Date": "2026-10-01", "Filing Accession": "original",
         "Amended Filing": False},
        {**common, "Filing Date": "2026-10-02", "Filing Accession": "amended",
         "Amended Filing": True},
    ]
    result = apply_filter(rows, date(2026, 4, 2), date(2026, 10, 2))
    assert len(result) == 1
    assert result.iloc[0]["Filing Accession"] == "amended"
