"""Restore an already published TradingView workbook without making source requests."""
from datetime import date, timedelta
import json
from pathlib import Path
import re
import sys
import tempfile

from export_month import export
from monthly_release import gh


def main():
    request = json.loads(Path(sys.argv[1]).read_text())
    day = date.fromisoformat(request["date"])
    monday = day - timedelta(days=day.weekday())
    tag = f"tradingview_week_{monday:%Y_%m_%d}"
    name = request["asset"]
    if not re.fullmatch(rf"TradingView_Week_{monday:%Y_%m_%d}_\d{{8}}_\d{{6}}_\d+_\d+\.xlsx", name):
        raise ValueError("Recovery asset is not a TradingView workbook for that week")
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / name
        gh("release", "download", tag, "--pattern", name, "--output", path)
        export(path, day.isoformat(), request.get("started"), request["run_id"])


if __name__ == "__main__":
    main()
