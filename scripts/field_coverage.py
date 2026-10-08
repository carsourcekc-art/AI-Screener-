"""Descriptive saved-CSV coverage; no provider requests or accuracy acceptance."""
from __future__ import annotations

from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import re

INSIDER_FIELDS = [f"Insider {side} Count 180D" for side in ("Buy", "Sell")] + [f"Insider {side} Shares 180D" for side in ("Buy", "Sell", "Net")] + [f"Insider {side} Value 180D" for side in ("Buy", "Sell", "Net")]
NEWS_FIELDS = ["News Status", "News Count 24H", "News Count Lookback", "Daily Digest AI Status"]
DRAWDOWN_FIELDS = [f"Maximum Drawdown ({days}D)" for days in (20, 63, 126)]
PRIOR_FIELDS = ["Average Dollar Volume (20D)", "ATR %", "Institutional Transactions % Est", "LT Debt/Equity"]
METADATA_FIELDS = ["Insider Activity Flag", "Insider Source", "Institutional Transactions Source", "Institutional Transactions Basis", "Institutional Transactions Status", "Institutional Transactions Report Date", "Institutional Transactions Holder Count", "Institutional Transactions Retrieved At", "LT Debt/Equity Source", "LT Debt/Equity Basis", "LT Debt/Equity Status", "LT Debt/Equity Period End", "LT Debt/Equity Retrieved At"]
STATUS_FIELDS = ["News Status", "Daily Digest AI Status", "Insider Activity Flag", "Institutional Transactions Status", "LT Debt/Equity Status"]
NUMERIC_FIELDS = set(INSIDER_FIELDS + DRAWDOWN_FIELDS + PRIOR_FIELDS + ["News Count 24H", "News Count Lookback", "Institutional Transactions Holder Count"])
EMPTY_MARKERS = {"", "nan", "na", "n/a", "none", "null", "nat", "<na>"}


def populated(value: str | None, numeric: bool) -> bool:
    if value is None or value.strip().lower() in EMPTY_MARKERS:
        return False
    if numeric:
        try:
            return math.isfinite(float(value))
        except (ValueError, TypeError):
            return False
    return True


def write_coverage(snapshot: Path, root: Path, kind: str, session_date: str, run_id: str | None, existing: bool) -> Path:
    raw = snapshot.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    columns = reader.fieldnames or []
    if len(columns) != len(set(columns)):
        raise ValueError("Duplicate CSV column names prevent unambiguous coverage counts")
    rows = list(reader)
    groups = {"insider_8": INSIDER_FIELDS, "news_4": NEWS_FIELDS, "drawdowns_3": DRAWDOWN_FIELDS, "prior_checks": PRIOR_FIELDS, "metadata": METADATA_FIELDS}
    fields = list(dict.fromkeys(field for group in groups.values() for field in group))
    counts = {}
    for field in fields:
        count = sum(populated(row.get(field), field in NUMERIC_FIELDS) for row in rows)
        counts[field] = {"column_present": field in columns, "value_type": "finite_number" if field in NUMERIC_FIELDS else "text", "populated": count, "missing_or_invalid": len(rows) - count}
    distributions = {}
    for field in STATUS_FIELDS:
        if field in columns:
            distributions[field] = dict(sorted(Counter(row.get(field).strip() if populated(row.get(field), False) else "MISSING" for row in rows).items()))
    report = {
        "schema_version": 1,
        "status": "DESCRIPTIVE_COVERAGE_ONLY",
        "accuracy_accepted": False,
        "limitation": "Populated counts are not source accuracy, completeness, or acceptance checks. Existing snapshots retain their original data; morning news/digest and insider fields may be inherited from the evening input and are not newly sourced by this report.",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "workflow_run_id": run_id,
        "snapshot_kind": kind,
        "session_date": session_date,
        "snapshot_reused": existing,
        "snapshot_is_new": not existing,
        "snapshot_state": "existing" if existing else "new",
        "data_file": str(snapshot.relative_to(root)),
        "data_sha256": hashlib.sha256(raw).hexdigest(),
        "data_bytes": len(raw),
        "snapshot_timestamps_et": sorted({row.get("Snapshot Timestamp ET", "").strip() for row in rows if populated(row.get("Snapshot Timestamp ET"), False)}),
        "rows": len(rows),
        "present_columns": [field for field in fields if field in columns],
        "missing_columns": [field for field in fields if field not in columns],
        "groups": groups,
        "fields": counts,
        "status_distributions": distributions,
    }
    token = re.sub(r"[^a-zA-Z0-9_-]", "_", run_id or "local-" + report["generated_at_utc"])
    target = root / "outputs/field_coverage" / kind / session_date / f"{token}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)
    return target
