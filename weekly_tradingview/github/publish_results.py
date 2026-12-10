"""Add one dated run and its verified release download to the TradingView results page."""
import argparse
from datetime import date, datetime
import json
from pathlib import Path
import re
from urllib.parse import quote
from zoneinfo import ZoneInfo


CENTRAL = ZoneInfo("America/Chicago")
MARKER = "<!-- tradingview results -->"


def add_result(page, receipt, repository_url, tag, asset, run_id, attempt):
    lines = page.splitlines()
    marker = f"<!-- run {run_id}.{attempt} -->"
    if any(marker in line for line in lines):
        return page
    expected_asset = r"TradingView_Week_\d{4}_\d{2}_\d{2}_\d{8}_\d{6}_\d+_\d+\.xlsx"
    if not re.fullmatch(expected_asset, asset):
        raise ValueError("Unexpected workbook asset name.")
    when = datetime.fromisoformat(receipt["started"]).astimezone(CENTRAL)
    trading_date = date.fromisoformat(receipt["trading_date"]).strftime("%b %d, %Y")
    download = f"{repository_url}/releases/download/{quote(tag, safe='')}/{quote(asset, safe='')}"
    details = f"{repository_url}/actions/runs/{run_id}/attempts/{attempt}"
    status = {"Complete": "Complete", "Complete with gaps": "Complete with gaps"}[receipt["status"]]
    brief = (f"{status}. {receipt['news']:,} headlines retained across the week. "
             f"News attempted for {receipt['news_checked']:,} of {receipt['news_target']:,} tickers.")
    if receipt["news_errors"]:
        brief += f" {receipt['news_errors']:,} news checks failed."
    if receipt["news_stop_codes"]:
        codes = ", ".join(f"HTTP {code}" for code in receipt["news_stop_codes"])
        brief += f" TradingView stopped news collection ({codes})."
    row = (f"| {trading_date} | {when:%b %d, %Y %I:%M %p} | {receipt['stocks']:,} | "
           f"[Download Excel]({download}) | {brief} [Run details]({details}) {marker} |")
    table_end = lines.index(MARKER)
    header_end = next(i for i, line in enumerate(lines[:table_end]) if line.startswith("| --- |"))
    lines.insert(header_end + 1, row)
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("repository_url")
    parser.add_argument("tag")
    parser.add_argument("asset")
    parser.add_argument("run_id", type=int)
    parser.add_argument("attempt", type=int)
    args = parser.parse_args()
    page = args.page.read_text(encoding="utf-8")
    receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
    updated = add_result(page, receipt, args.repository_url, args.tag, args.asset,
                         args.run_id, args.attempt)
    if page != updated:
        args.page.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
