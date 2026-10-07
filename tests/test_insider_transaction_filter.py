import ast
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _load_date_filter():
    source = (ROOT / "collectors/smcolab_extended.py").read_text()
    tree = ast.parse(source)
    node = next(
        item for item in tree.body
        if isinstance(item, ast.FunctionDef)
        and item.name == "_filter_form4_transactions_by_date"
    )
    namespace = {"pd": pd}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<collector>", "exec"), namespace)
    return namespace[node.name]


def test_transaction_dates_are_limited_to_window_and_asof_date():
    filter_rows = _load_date_filter()
    rows = [
        {"Insider Name": "Old", "Transaction Date": "2026-04-01", "Shares": 100},
        {"Insider Name": "Start", "Transaction Date": "2026-04-02", "Shares": 100},
        {"Insider Name": "End", "Transaction Date": "2026-10-02", "Shares": 100},
        {"Insider Name": "Future", "Transaction Date": "2026-10-03", "Shares": 100},
    ]
    result = filter_rows(rows, pd.Timestamp("2026-04-02").date(), "2026-10-02")
    assert result["Insider Name"].tolist() == ["Start", "End"]


def test_identical_legitimate_transactions_are_preserved():
    filter_rows = _load_date_filter()
    row = {"Insider Name": "A", "Transaction Date": "2026-09-30", "Shares": 100}
    result = filter_rows([row, row.copy()], pd.Timestamp("2026-04-02").date(), "2026-10-02")
    assert len(result) == 2
