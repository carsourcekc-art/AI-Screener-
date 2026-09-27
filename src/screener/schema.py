from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


REQUIRED_COLUMNS = {
    "Ticker",
    "Company",
    "Sector",
    "Industry",
    "Price",
    "Change",
    "Performance (Week)",
    "Performance (Month)",
    "Performance (Quarter)",
    "Performance (4 Hours)",
    "Gap",
    "Volume",
    "Average Volume",
    "Relative Volume",
    "52-Week High",
    "Average True Range",
    "Market Cap",
    "Shares Float",
    "Sales",
    "After-Hours Change",
    "After-Hours Volume",
    "Insider Transactions",
    "Earnings Date",
    "News Title",
    "Daily Digest",
    "Data Date",
    "Run Timestamp ET",
}


@dataclass(frozen=True)
class SchemaAudit:
    rows: int
    columns: int
    missing_columns: tuple[str, ...]
    duplicate_tickers: tuple[str, ...]
    blank_tickers: int

    @property
    def passed(self) -> bool:
        return not self.missing_columns and not self.duplicate_tickers and self.blank_tickers == 0 and self.rows > 0


def audit_frame(frame: pd.DataFrame) -> SchemaAudit:
    missing = tuple(sorted(REQUIRED_COLUMNS - set(frame.columns)))
    if "Ticker" in frame:
        tickers = frame["Ticker"].fillna("").astype(str).str.strip().str.upper()
        blanks = int(tickers.eq("").sum())
        duplicates = tuple(sorted(tickers[tickers.ne("") & tickers.duplicated(keep=False)].unique()))
    else:
        blanks = len(frame)
        duplicates = ()
    return SchemaAudit(len(frame), len(frame.columns), missing, duplicates, blanks)


def validate_frame(frame: pd.DataFrame) -> SchemaAudit:
    audit = audit_frame(frame)
    if not audit.passed:
        problems: list[str] = []
        if audit.rows == 0:
            problems.append("CSV has no rows")
        if audit.missing_columns:
            problems.append("missing columns: " + ", ".join(audit.missing_columns))
        if audit.duplicate_tickers:
            problems.append("duplicate tickers: " + ", ".join(audit.duplicate_tickers[:20]))
        if audit.blank_tickers:
            problems.append(f"blank tickers: {audit.blank_tickers}")
        raise ValueError("Schema validation failed: " + "; ".join(problems))
    return audit

