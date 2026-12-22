"""Build one growing TradingView workbook per trading week."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import Cell, ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from catalysts import classify
from headlines import priority, rank, weekly_selection
from ticker_news import read_ticker
from universe import DISCOVERY_COLUMNS, ScanColumnMismatch, discover, exclusion, request_scan

ROOT = Path(__file__).resolve().parent
CENTRAL = ZoneInfo("America/Chicago")
NEWS = ["Symbol", "Headline", "Published UTC", "TradingView URL", "Publisher",
        "First captured UTC", "Story session date", "Priority"]
RUNS = ["Run time UTC", "Trading date", "Stocks", "News retained", "News checked", "News errors",
        "Universe reviewed", "Excluded by category", "Coverage"]
MARKET = ["Trading date", "Run time UTC", "Section", "Item", "Change percent", "Details", "Source"]
KEY = ["Trading date", "Run time UTC", "Symbol", "Market cap group", "Headline at run",
       "Headline published UTC", "Headline first captured UTC", "Headline URL"]
FIELDS = dict(line.split("=", 1) for line in (ROOT / "fields.txt").read_text().splitlines() if line)
PUBLISHERS = {
    "benzinga": "Benzinga", "business_wire": "Business Wire", "globenewswire": "GlobeNewswire",
    "gurufocus": "GuruFocus", "marketbeat": "MarketBeat", "prnewswire": "PR Newswire",
    "seekingalpha": "Seeking Alpha", "stockstory": "StockStory", "stocktwits": "Stocktwits",
    "tradingview": "TradingView", "zacks": "Zacks",
}
INDEXES = {"AMEX:SPY": "S&P 500 (SPY)", "NASDAQ:QQQ": "Nasdaq 100 (QQQ)",
           "AMEX:DIA": "Dow (DIA)", "AMEX:IWM": "Russell 2000 (IWM)"}
SECTORS = {
    "AMEX:XLB": "Materials", "AMEX:XLC": "Communication services", "AMEX:XLE": "Energy",
    "AMEX:XLF": "Financials", "AMEX:XLI": "Industrials", "AMEX:XLK": "Technology",
    "AMEX:XLP": "Consumer staples", "AMEX:XLRE": "Real estate", "AMEX:XLU": "Utilities",
    "AMEX:XLV": "Health care", "AMEX:XLY": "Consumer discretionary",
}


def session_date(instant):
    local = instant.astimezone(CENTRAL)
    return local.date() - timedelta(days=int(local.hour < 6))


def workbook_path(folder, day):
    monday = day - timedelta(days=day.weekday())
    return folder / f"TradingView_Week_{monday:%Y_%m_%d}.xlsx"


def publisher(url):
    slug = unquote(urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]).lower()
    provider = slug.split(":", 1)[0]
    if provider.startswith("reuters.com,"):
        return "Reuters"
    if provider.startswith("djn_"):
        return "Dow Jones"
    return PUBLISHERS.get(provider)


def cap_group(amount):
    if amount is None:
        return "Unknown"
    if amount < 300_000_000:
        return "Micro"
    if amount < 2_000_000_000:
        return "Small"
    if amount < 10_000_000_000:
        return "Mid"
    return "Large"


def link(cell, url):
    if url and urlsplit(url).scheme == "https" and urlsplit(url).hostname == "www.tradingview.com":
        cell.hyperlink = url
        cell.font = Font(color="141414", underline="single")


def append(sheet, row):
    # Create cells once so adding a row does not rescan the whole sheet.
    cells = []
    for value in row:
        if isinstance(value, str):
            cell = Cell(sheet, value=ILLEGAL_CHARACTERS_RE.sub("", value))
            cell.data_type = "s"
        else:
            cell = Cell(sheet, value=value)
        cells.append(cell)
    sheet.append(cells)
    if cells[0].row % 2 == 0:
        fill = PatternFill("solid", fgColor="BEE3F2")
        for cell in cells:
            cell.fill = fill
    return cells


def create_sheet(book, name, headers):
    sheet = book.create_sheet(name)
    sheet.append(headers)
    sheet.freeze_panes = "D2" if name in {"All Stocks", "Trading Days"} else "B2"
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="000000", size=11)
        cell.fill = PatternFill("solid", fgColor="FFFFFF")
        sheet.column_dimensions[cell.column_letter].width = min(36, max(15, len(cell.value) + 2))
        if cell.value in {"Headline", "Headline at run", "Details", "Excluded by category"}:
            sheet.column_dimensions[cell.column_letter].width = 60
    return sheet


def atomic_save(book, output):
    with NamedTemporaryFile(dir=output.parent, suffix=".xlsx", delete=False) as temp:
        temporary = Path(temp.name)
    try:
        book.save(temporary)
        os.replace(temporary, output)
    finally:
        book.close()
        temporary.unlink(missing_ok=True)


def save_week(output, day, started, stocks, articles, checked, errors, reviewed, excluded,
              market, missing=0):
    """Merge one run, keeping earlier stock snapshots and a bounded weekly news sheet."""
    output.parent.mkdir(parents=True, exist_ok=True)
    exists = output.exists()
    book = load_workbook(output) if exists else Workbook()
    if not exists:
        book.remove(book.active)
        create_sheet(book, "Trading Days", ["Trading date", "Run time UTC", "Stocks", "News retained",
                                            "Status", "Full stock data"])
        create_sheet(book, "All Stocks", KEY + list(FIELDS.values()))
        create_sheet(book, "News", NEWS)
        create_sheet(book, "Market Summary", MARKET)
        create_sheet(book, "Runs", RUNS)
    stock_sheet, news_sheet, runs = (book[name] for name in ("All Stocks", "News", "Runs"))
    snapshot = started.astimezone(timezone.utc).isoformat()
    prior_run = next((row for row in runs.iter_rows(min_row=2, values_only=True)
                      if row[0] == snapshot), None)
    if prior_run:
        book.close()
        return prior_run[3], prior_run[-1]
    by_symbol = {}
    for symbol, title, published, url, source, first, story_day, _ in news_sheet.iter_rows(
            min_row=2, values_only=True):
        by_symbol.setdefault(symbol, []).append(dict(title=title, published=published, url=url,
                                                     first_seen=first, day=story_day, publisher=source))
    for symbol, stories in articles.items():
        by_symbol.setdefault(symbol, []).extend(stories)
    selected = {symbol: weekly_selection(stories) for symbol, stories in by_symbol.items()}
    total_news = sum(map(len, selected.values()))
    if news_sheet.max_row > 1:
        news_sheet.delete_rows(2, news_sheet.max_row - 1)
    for symbol, stories in sorted(selected.items()):
        for story in stories:
            cells = append(news_sheet, [symbol, story["title"], story["published"], story["url"],
                                story.get("publisher") or publisher(story["url"]),
                                story["first_seen"], story["day"],
                                ("General", "Company news", "Catalyst")[priority(story["title"])]])
            link(cells[3], story["url"])

    first_stock_row = stock_sheet.max_row + 1
    for symbol, values in stocks.items():
        candidates = [story for story in selected.get(symbol, ())
                      if datetime.fromisoformat(story["day"]).date() <= day]
        featured = max(candidates, key=rank) if candidates else {}
        row = [day.isoformat(), snapshot, symbol, cap_group(values.get("market_cap_basic")),
               featured.get("title"), featured.get("published"), featured.get("first_seen"),
               featured.get("url")]
        native = []
        for code in FIELDS:
            value = values.get(code)
            if code in {"earnings_release_date", "earnings_release_next_date"} and isinstance(value, (int, float)):
                try:
                    value = datetime.fromtimestamp(value, timezone.utc).isoformat()
                except (OverflowError, OSError, ValueError):
                    value = None
            native.append(value)
        cells = append(stock_sheet, row + native)
        link(cells[7], featured.get("url"))
    status = "Complete with gaps" if errors or missing or checked < len(stocks) or not market else "Complete"
    daily = book["Trading Days"]
    cells = append(daily, [day.isoformat(), snapshot, len(stocks), total_news, status, "Open stock rows"])
    cells[5].hyperlink = f"#'All Stocks'!A{first_stock_row}"
    append(runs, [snapshot, day.isoformat(), len(stocks), total_news, checked, errors, reviewed,
                  ", ".join(f"{reason} ({count})" for reason, count in sorted(excluded.items())), status])
    summary = book["Market Summary"]
    for section, item, change, details, url in market:
        cells = append(summary, [day.isoformat(), snapshot, section, item, change, details, url])
        link(cells[6], url)
    for sheet in book:
        sheet.auto_filter.ref = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    atomic_save(book, output)
    return total_news, status


def article_rows(items, as_of, monday, day, limit=None):
    collected = []
    for item in items:
        if item["status"] != "ok":
            continue
        published = datetime.fromisoformat(item["published_at"])
        story_day = session_date(published)
        if published <= as_of and monday <= story_day <= day:
            collected.append(dict(title=item["title"], url=item["url"].rstrip("/") + "/",
                                  published=published.astimezone(timezone.utc).isoformat(),
                                  first_seen=as_of.isoformat(), day=story_day.isoformat(),
                                  publisher=item.get("publisher")))
    collected.sort(key=lambda article: article["published"], reverse=True)
    return collected[:limit]


def market_summary(feed, report):
    try:
        _, readings = request_scan(["change"], symbols=list(INDEXES | SECTORS),
                                   count=len(INDEXES | SECTORS))
    except (OSError, ValueError, KeyError):
        readings = {}
    changes = {symbol: entry["change"] for symbol, entry in readings.items()
               if isinstance(entry["change"], (int, float))}
    market = []
    for symbol, name in INDEXES.items():
        market.append(("Index proxies", name, changes.get(symbol), "", symbol_url(symbol)))
    ordered = sorted((symbol for symbol in SECTORS if symbol in changes), key=changes.get)
    for section, symbols, direction in (("Leading sectors", reversed(ordered[-3:]), 1),
                                          ("Lagging sectors", ordered[:3], -1)):
        for symbol in symbols:
            if changes[symbol] * direction > 0:
                market.append((section, SECTORS[symbol], changes[symbol], "Sector ETF", symbol_url(symbol)))
    if not ordered:
        market.append(("Sectors", "Sector readings unavailable", None, "", None))
    picks = weekly_selection(feed, limit=3)
    for story in picks:
        market.append(("Market headlines", story["title"], None, story["published"], story["url"]))
    if not picks:
        market.append(("Market headlines", "No current headlines returned", None, "", None))
    report("Market summary", len(changes), len(INDEXES | SECTORS))
    return market, len(changes) < len(INDEXES | SECTORS) or not picks


def symbol_url(symbol):
    return "https://www.tradingview.com/symbols/" + symbol.replace(":", "-") + "/"


def news_failed(items):
    return items[0]["status"] in {"http_error", "request_error"}


def collect_news(symbols, report):
    results = {}
    stopped = []
    for stage, pending, workers in (("Collecting news", symbols, 12),
                                   ("Retrying news errors", None, 6)):
        if stopped:
            break
        if pending is None:
            pending = [symbol for symbol, (items, _) in results.items() if news_failed(items)]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for offset in range(0, len(pending), workers):
                batch = pending[offset:offset + workers]
                for symbol, items in zip(batch, pool.map(read_ticker, batch), strict=True):
                    results[symbol] = (items, datetime.now(timezone.utc))
                    code = items[0].get("detail")
                    if items[0]["status"] == "http_error" and code in {"401", "403", "429"}:
                        stopped.append((symbol, code))
                report(stage, offset + len(batch), len(pending))
                if stopped:
                    codes = ", ".join(f"{symbol} HTTP {code}" for symbol, code in stopped)
                    report(f"TradingView news stopped ({codes})", len(results), len(symbols))
                    break
    return results, stopped


def stock_details(symbols, report):
    core = list(dict.fromkeys([*DISCOVERY_COLUMNS, "name", "exchange", "close", "market_cap_basic"]))
    columns = list(dict.fromkeys([*FIELDS, *core]))
    fallback = False
    output, excluded = {}, {}
    for start in range(0, len(symbols), 100):
        batch = symbols[start:start + 100]
        try:
            _, rows = request_scan(columns, symbols=batch, count=len(batch))
        except (HTTPError, ScanColumnMismatch) as exc:
            if fallback or isinstance(exc, HTTPError) and exc.code not in {400, 422}:
                raise
            report("Some optional TradingView columns were rejected. Continuing with core fields", start, len(symbols))
            fallback = True
            columns = core
            _, rows = request_scan(columns, symbols=batch, count=len(batch))
        missing = [symbol for symbol in batch if symbol not in rows]
        if missing:
            _, recovered = request_scan(columns, symbols=missing, count=len(missing))
            rows.update(recovered)
        for symbol, row in rows.items():
            has_identity = all(row.get(field) is not None for field in ("country", "type", "is_primary", "typespecs"))
            reason = exclusion(symbol, row) if has_identity else None
            if reason:
                excluded[reason] = excluded.get(reason, 0) + 1
            else:
                output[symbol] = row
        report("Collecting stock fields", min(start + 100, len(symbols)), len(symbols))
    return output, excluded, fallback


def run(folder, report, *, limit=None, news_tickers=None, news_per_ticker=None, started=None):
    started = started or datetime.now(timezone.utc)
    day = session_date(started)
    monday = day - timedelta(days=day.weekday())
    symbols, reviewed, excluded = discover(report, limit)
    if not symbols:
        raise RuntimeError("No eligible stocks were returned.")
    stocks, changed, field_fallback = stock_details(symbols, report)
    for reason, count in changed.items():
        excluded[reason] = excluded.get(reason, 0) + count
    if not any(isinstance(row.get('close'), (float, int)) and row['close'] > 0 for row in stocks.values()):
        raise RuntimeError("TradingView returned no usable stock prices.")

    selection = list(stocks)[:news_tickers]
    news_results, stopped = collect_news(selection, report)
    checked = len(news_results)
    errors = sum(news_failed(items) for items, _ in news_results.values())
    articles = {symbol: article_rows(items, cutoff, monday, day, news_per_ticker)
                for symbol, (items, cutoff) in news_results.items()}
    monthly_news = []
    for symbol, (items, observed) in news_results.items():
        exchange, ticker = symbol.split(":", 1)
        for item in items:
            if item["status"] != "ok" or datetime.fromisoformat(item["published_at"]) > observed:
                continue
            category, significance, direction = classify(item["title"])
            monthly_news.append({"symbol":symbol, "exchange":exchange, "ticker":ticker,
                "title":item["title"], "url":item["url"], "source_id":item["url"].rstrip("/"),
                "publisher":item.get("publisher") or publisher(item["url"]), "published":item["published_at"],
                "first_seen":observed.isoformat(), "day":item["published_at"][:10],
                "category":category, "significance":significance, "direction":direction})
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "latest_news.json").write_text(json.dumps(monthly_news, ensure_ascii=False), encoding="utf-8")
    feed = []
    if not stopped:
        with ThreadPoolExecutor(max_workers=2) as pool:
            for items in pool.map(read_ticker, ("AMEX:SPY", "NASDAQ:QQQ")):
                feed.extend(article_rows(items, datetime.now(timezone.utc), monday, day, news_per_ticker))
    market, market_gap = market_summary(feed, report)
    output = workbook_path(folder, day)
    report("Writing workbook", 0, 1)
    retained, status = save_week(output, day, started, stocks, articles, checked, errors,
                                 reviewed, excluded, market, len(symbols) - len(stocks) + market_gap + field_fallback)
    return {"trading_date": day.isoformat(), "started": started.isoformat(), "stocks": len(stocks),
            "news": retained, "news_checked": checked, "news_target": len(selection),
            "news_errors": errors, "field_fallback": field_fallback, "news_stop_codes": sorted({code for _, code in stopped}), "status": status,
            "file": output.name, "market": market}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("weekly_results"))
    parser.add_argument("--started-at", type=datetime.fromisoformat, help=argparse.SUPPRESS)
    parser.add_argument("--limit", type=int, help="Limit eligible stocks for a test.")
    parser.add_argument("--news-tickers", type=int, help="Limit tickers checked for news.")
    parser.add_argument("--news-per-ticker", type=int, help="Limit incoming stories per ticker for a test.")
    args = parser.parse_args()
    if any(value is not None and value <= 0 for value in (args.limit, args.news_tickers, args.news_per_ticker)):
        parser.error("Limits must be positive.")
    receipt = run(args.output, lambda stage, done, total: print(f"{stage}: {done}/{total}", flush=True),
                  limit=args.limit, news_tickers=args.news_tickers, news_per_ticker=args.news_per_ticker,
                  started=args.started_at)
    print(json.dumps(receipt, ensure_ascii=False))
    (args.output / "latest.json").write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
