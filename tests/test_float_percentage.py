import ast
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]


def test_float_percentage_validation_is_ticker_independent():
    source = (ROOT / "collectors/smcolab_extended.py").read_text()
    tree = ast.parse(source)
    node = next(
        item for item in tree.body
        if isinstance(item, ast.FunctionDef)
        and item.name == "validate_float_percentage"
    )
    namespace = {
        "pd": pd,
        "np": np,
        "safe_number": lambda value: pd.to_numeric(value, errors="coerce"),
    }
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<collector>", "exec"), namespace)
    validate = namespace["validate_float_percentage"]

    assert validate(25, 100) == (25.0, "Valid")
    invalid, status = validate(125, 100)
    assert np.isnan(invalid)
    assert status == "Conflict: float exceeds shares outstanding"
    assert validate(25, 0)[1] == "Invalid share count"
    assert validate(None, 100)[1] == "Missing float or shares outstanding"
