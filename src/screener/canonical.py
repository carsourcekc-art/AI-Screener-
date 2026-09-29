from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from .calendar import next_session, session_for_day
from .schema import validate_frame


def numeric(series: pd.Series, percent: bool = False) -> pd.Series:
    if series.dtype == object:
        text = series.astype(str).str.replace(",", "", regex=False).str.strip()
        had_percent = text.str.endswith("%")
        out = pd.to_numeric(text.str.rstrip("%"), errors="coerce")
        if percent:
            out = out / 100.0
        elif had_percent.any():
            out = out.where(~had_percent, out / 100.0)
        return out
    out = pd.to_numeric(series, errors="coerce")
    return out / 100.0 if percent else out


def _get(frame: pd.DataFrame, column: str, percent: bool = False) -> pd.Series:
    if column not in frame:
        return pd.Series(np.nan, index=frame.index, dtype=float)
    return numeric(frame[column], percent=percent)


def _data_date(frame: pd.DataFrame, path: Path) -> pd.Timestamp:
    values = pd.to_datetime(frame["Data Date"], errors="coerce").dropna()
    if len(values):
        unique = values.dt.normalize().unique()
        if len(unique) != 1:
            raise ValueError("Data Date contains more than one session")
        return pd.Timestamp(unique[0]).normalize()
    match = re.match(r"(\d{1,2})(\d{2})", path.stem)
    if not match:
        raise ValueError(f"Cannot determine data date from {path.name}")
    return pd.Timestamp(pd.Timestamp.now().year, int(match.group(1)), int(match.group(2)))


def canonicalize(path: str | Path, snapshot_type: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    csv_path = Path(path)
    # Some saved vendor CSVs contain a few non-UTF-8 company/news characters.
    # Preserve the rows and replace only undecodable text instead of aborting.
    raw = pd.read_csv(csv_path, low_memory=False, encoding_errors="replace")
    # The collector provides an explicitly labeled estimate; map it to the
    # canonical Finviz field so the schema accepts the generated screener CSV.
    # Preserve Finviz's native field whenever it is already present.
    if "Insider Transactions" not in raw and "Insider Transactions % Est" in raw:
        raw["Insider Transactions"] = raw["Insider Transactions % Est"]
    validate_frame(raw)
    kind = (snapshot_type or str(raw.get("Snapshot Type", pd.Series(["EVENING"])).iloc[0])).upper()
    if kind not in {"EVENING", "MORNING"}:
        raise ValueError("Snapshot Type must be EVENING or MORNING")

    f = pd.DataFrame(index=raw.index)
    for column in ["Ticker", "Company", "Sector", "Industry"]:
        f[column] = raw[column].fillna("")
    f["Ticker"] = f["Ticker"].astype(str).str.strip().str.upper()
    f["News_Title"] = raw["News Title"]
    f["Daily_Digest"] = raw["Daily Digest"]
    f["Earnings_Date"] = raw["Earnings Date"]

    percent_fields = {
        "After_Hours_Change": "After-Hours Change",
        "Performance_4_Hours": "Performance (4 Hours)",
        "Change": "Change",
        "Performance_Week": "Performance (Week)",
        "Performance_Month": "Performance (Month)",
        "Gap": "Gap",
        "Insider_Transactions": "Insider Transactions",
    }
    for target, source in percent_fields.items():
        f[target + "__num"] = _get(raw, source, percent=True)
    for target, source in {
        "Sales": "Sales",
        "Volume": "Volume",
        "After_Hours_Volume": "After-Hours Volume",
    }.items():
        f[target + "__num"] = _get(raw, source)

    price_source = "Snapshot Price" if kind == "MORNING" and "Snapshot Price" in raw else "Price"
    f["Price__num"] = _get(raw, price_source)
    f["Relative_Volume__num"] = _get(raw, "Relative Volume")
    f["Shares_Float__num"] = _get(raw, "Shares Float") / 1_000_000
    f["Average_Volume__num"] = _get(raw, "Average Volume") / 1_000
    f["Performance_Quarter__num"] = _get(raw, "Performance (Quarter)", percent=True)
    f["Field_52_Week_High__num"] = _get(raw, "52-Week High", percent=True)
    f["Market_Cap__num"] = _get(raw, "Market Cap") / 1_000_000
    f["Average_True_Range__num"] = _get(raw, "Average True Range")

    data_date = session_for_day(_data_date(raw, csv_path))
    entry_session = data_date if kind == "MORNING" else next_session(data_date)
    f["Run_Date"] = data_date
    f["Entry_Session"] = entry_session
    f["Evidence_ID"] = [f"{csv_path.stem}:{i}" for i in range(len(f))]
    f["Snapshot_Type"] = kind
    f["Entry_Reference_Price"] = f["Price__num"] if kind == "MORNING" else np.nan
    qqq_reference = pd.to_numeric(raw.get("QQQ Snapshot Price", pd.Series(np.nan, index=raw.index)), errors="coerce")
    f["QQQ_Entry_Reference"] = qqq_reference
    return f, raw
