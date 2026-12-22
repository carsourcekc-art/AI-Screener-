"""Add an existing TradingView stock capture to the monthly GitHub downloads."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
import json
from pathlib import Path
import tempfile
import unicodedata

import openpyxl
import pyarrow as pa

from catalysts import archive_news, classify, counts
from monthly import file_hash, prepare_month
from monthly_release import dates, gh, publish, release_info, restore

LABELS = Path(__file__).resolve().parents[1] / "fields.txt"
ALIASES = {"Ticker": "ticker", "Company name": "company_name", "Regular session price": "close",
           "Previous regular session close": "previous_close", "Market capitalization": "market_cap",
           "4 hour bar change percent": "performance_4_hours"}
NUMERIC = pa.decimal128(38, 10)
TEXT = {"Ticker", "Company name", "Exchange", "Sector", "Industry", "Most recent earnings date",
        "Upcoming earnings date", "Analyst consensus rating"}
KEYS = {"trading_date", "snapshot_id", "security_id", "collected_at", "market_cap_category", "market_cap_quality"}
COLUMNS = tuple(ALIASES.get(title, "_".join(title.lower().split())) for title in (line.split("=", 1)[1] for line in LABELS.read_text().splitlines() if line))
LABEL_TYPES = {ALIASES.get(title, "_".join(title.lower().split())): pa.string() if title in TEXT else NUMERIC
               for title in (line.split("=", 1)[1] for line in LABELS.read_text().splitlines() if line)}
COUNT_FIELDS = [f"catalyst_{direction}_{window}d" for window in (7, 30, 60, 90) for direction in ("positive", "negative")]
TYPES = {key: pa.string() for key in sorted(KEYS)} | LABEL_TYPES | {name: pa.int32() for name in COUNT_FIELDS}


def numeric(value):
    try:
        parsed = Decimal(str(value))
        return parsed if parsed.is_finite() else None
    except InvalidOperation:
        return None


def transform(value, kind):
    if kind == pa.string():
        return "" if value is None else str(value)
    x = numeric(value)
    if x is None:
        return ""
    if kind == pa.int32():
        return int(x)
    max_places = kind.precision - kind.scale
    if x and x.adjusted() >= max_places:
        return ""
    with localcontext() as context:
        context.prec = kind.precision + 2
        rounded = x.quantize(Decimal("0.0000000001"))
    return "" if rounded and rounded.adjusted() >= max_places else format(rounded, "f")


def capitalization(stock):
    amount = numeric(stock.get("Market capitalization"))
    quality = "provider"
    if amount is None or amount <= 0:
        price = numeric(stock.get("Regular session price"))
        shares = numeric(stock.get("Shares outstanding"))
        amount = price * shares if price and price > 0 and shares and shares > 0 else None
        quality = "estimated"
    if amount is None:
        return "", "unresolved", None
    for label, maximum in [("Nano", 50_000_000), ("Micro", 300_000_000), ("Small", 2_000_000_000),
                           ("Mid", 10_000_000_000), ("Large", 200_000_000_000)]:
        if amount < maximum:
            return label, quality, amount
    return "Mega", quality, amount


def records(sheet):
    values = sheet.values
    header = next(values)
    return (dict(zip(header, row, strict=True)) for row in values)


def workbook_rows(path, day, start=None):
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        candidates = [row for row in records(book["Runs"]) if row["Trading date"] == day
                      and (start is None or row["Run time UTC"] == start)]
        if not candidates:
            raise ValueError("Workbook has no requested trading date and run time")
        receipt = max(candidates, key=lambda row: row["Run time UTC"])
        stamp = receipt["Run time UTC"]
        stocks = [row for row in records(book["All Stocks"])
                  if row["Trading date"] == day and row["Run time UTC"] == stamp]
        if not stocks or len(stocks) != receipt["Stocks"]:
            raise ValueError("Workbook stock count does not match the run receipt")
        items = []
        for row in records(book["News"]):
            if not row["Symbol"] or not row["Headline"] or not row["TradingView URL"]:
                continue
            title = unicodedata.normalize("NFC", row["Headline"])
            published, seen = row["Published UTC"], row["First captured UTC"]
            if not published or not seen or datetime.fromisoformat(published) > datetime.fromisoformat(seen):
                continue
            category, significance, direction = classify(title)
            exchange, ticker = row["Symbol"].split(":", 1)
            items.append(dict(symbol=row["Symbol"], exchange=exchange, ticker=ticker, title=title,
                url=row["TradingView URL"], source_id=row["TradingView URL"].rstrip("/"),
                publisher=row["Publisher"], published=published, first_seen=seen,
                day=published[:10], category=category, significance=significance, direction=direction))
        return receipt, stocks, items
    finally:
        book.close()


def export(path, day, start, run_id, news_path=None):
    month = day[:7].replace("-", "_")
    release = release_info(month, missing=True)
    complete = dates(release)
    if day in complete:
        print(f"Monthly files for {day} already verified in GitHub.")
        return release["url"]
    receipt, stocks, incoming = workbook_rows(path, day, start)
    if news_path:
        incoming.extend(json.loads(news_path.read_text()))
    with tempfile.TemporaryDirectory() as temporary:
        working = Path(temporary)
        previous = restore(month, release, working / "previous")
        def prior(name, default):
            return json.loads((previous / name).read_text()) if previous and (previous / name).exists() else default
        news = archive_news(prior("news.json", []), incoming)
        as_of = max([datetime.fromisoformat(receipt["Run time UTC"]), *
                     (datetime.fromisoformat(item["first_seen"]) for item in incoming)])
        totals = counts(news, as_of)
        with (working / "daily.csv").open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=list(TYPES))
            writer.writeheader()
            headers = dict(zip(COLUMNS, (line.split("=", 1)[1] for line in LABELS.read_text().splitlines() if line), strict=True))
            for stock in stocks:
                security = stock["Symbol"]
                category, quality, amount = capitalization(stock)
                record = {key: stock.get(header) for key, header in headers.items()}
                record.update(trading_date=day, snapshot_id=day, security_id=security,
                    collected_at=receipt["Run time UTC"], market_cap_category=category,
                    market_cap_quality=quality, market_cap=amount)
                record.update({field: totals.get(security, {}).get(field, 0) for field in COUNT_FIELDS})
                writer.writerow({key:transform(record.get(key), kind) for key, kind in TYPES.items()})
        bundle = working / "bundle"
        manifest = prepare_month(working / "daily.csv", [stock["Symbol"] for stock in stocks], TYPES, bundle, previous)
        runs = prior("runs.json", {})
        runs[day] = {"started_at":receipt["Run time UTC"], "stocks":len(stocks), "run_id":run_id,
                     "news_checked":receipt["News checked"], "status":receipt["Coverage"]}
        supplement = {"news.json":news, "runs.json":runs}
        for name, data in supplement.items():
            (bundle / name).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        manifest["supplemental"] = {name:file_hash(bundle / name) for name in supplement}
        (bundle / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        url = publish(month, release, bundle, complete | {day})
        print(f"Verified GitHub CSV and Parquet for {day}: {len(stocks):,} stocks. {url}", flush=True)
        return url


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("date")
    parser.add_argument("--workbook", type=Path)
    parser.add_argument("--started")
    parser.add_argument("--run-id", default="")
    parser.add_argument("--news", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    datetime.strptime(args.date, "%Y-%m-%d")
    if args.check:
        print("yes" if args.date in dates(release_info(args.date[:7].replace("-", "_"), missing=True)) else "no")
        return
    export(args.workbook, args.date, args.started, args.run_id, args.news)


if __name__ == "__main__":
    main()
