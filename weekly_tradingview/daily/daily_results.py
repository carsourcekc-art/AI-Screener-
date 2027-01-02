"""Optional daily downloads and compact index from already verified A archives."""
import argparse
import base64
import csv
from datetime import date, datetime, timedelta
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zoneinfo import ZoneInfo

from archive_github import gh

REPO = "carsourcekc-art/AI-Screener-"
BASE = "https://github.com/" + REPO
DRIVE = "https://drive.google.com/drive/folders/1geeFXxAnvA36ewQ82MapqWifddTmDeK0"
GROUPS = ("Nano_Mid", "Large_Mega", "Unresolved")
PAGE = "TRADINGVIEW_RESULTS.md"
ROW = re.compile(r"<!-- day:(\d{4}-\d{2}-\d{2}) -->\n(.*?)\n<!-- /day -->", re.S)
ATTEMPT = re.compile(r"<!-- attempt:(\d+\.\d+) -->.*?<!-- /attempt -->", re.S)
CENTRAL = ZoneInfo("America/Chicago")


def digest(path):
    with path.open("rb") as src:
        return sha256(src.read()).hexdigest()


def source_lines(sources):
    """Human-readable source status; full structured diagnostics stay in the receipt."""
    issues, samples = [], []
    for name, report in sources.items():
        status = report.get("status", "unknown")
        feeds = report.get("feeds", [])
        subreports = list((report.get("publisher_results") or {}).values()) + [x for x in (report.get("errors") or []) if isinstance(x, dict)]
        codes = sorted({str(f["http_status"]) for f in [report, *feeds, *subreports] if f.get("http_status")})
        if codes:
            issues.append(f"{name}: HTTP {', '.join(codes)}")
        elif name == "ClinicalTrials.gov" and status == "stale_or_unverified_refresh":
            issues.append(f"{name}: refresh {str(report.get('refresh') or 'unverified')[:10]}, not current")
        elif status in {"unavailable_or_partial", "unavailable", "partial", "unknown", "failed", "timeout"}:
            issues.append(f"{name}: incomplete")
        if feeds and any("same_day" in f for f in feeds):
            samples.append(f"{name}: {sum(f.get('same_day', 0) for f in feeds)} feed records (sample)")
        if name == "PressReleaseFeed" and report.get("pages"):
            samples.append(f"{name}: {sum(report.get('counts', {}).values())} records; {report.get('matched_tickers', 'unknown')} matched tickers")
    return issues, samples


def receipt_row(run, links, drive, attempts=()):
    day = run["trading_date"]
    n = run.get("ticker_count")
    counts = run.get("news_coverage", {})
    headlines = counts.get("headlines")
    daily = run.get("news_publication_date") == day
    pct = f"{100*headlines/n:.1f}%" if daily and n and headlines is not None else "—"
    started = datetime.fromisoformat(run["started_at"]).astimezone(CENTRAL)
    timing = started.strftime("%b %d, %I:%M %p CT")
    fields = run.get("field_coverage", {})
    empty = [key for key, value in fields.items() if value == 0]
    news = run.get("daily_news_added", {})
    articles = news.get("records")
    issues, samples = source_lines(run.get("supplemental_catalyst_sources") or {})
    optional = run.get("optional_enrichment_sources") or {}
    optional_issues, _ = source_lines(optional)
    issues.extend(optional_issues)
    status = "🟡" if (run.get("status") != "complete" or empty or issues or not drive) else "🟢"
    if n is None:
        status = "🔴"
    downloads = "<br>".join(f'<a href="{escape(url, quote=True)}">{label}</a>' for label,url in links.items()) or "Pending"
    timing_line = f"Started: {timing}"
    if run.get("runtime_seconds") is not None:
        seconds = run["runtime_seconds"]
        timing_line += f" · {seconds//60}m {seconds%60}s"
    lines = [timing_line]
    if n is not None:
        lines.append(f"Fields: {len(fields)} · {len(empty)} empty columns")
    if headlines is not None and n:
        if daily:
            absent = counts.get("confirmed_no_news")
            failed = counts.get("failed_request")
            if failed is None and absent is not None and headlines + absent == n:
                failed = 0
            lines.append(f"Daily news: {headlines:,}/{n:,} tickers ({pct}); no same-day result returned: {absent if absent is not None else 'unknown'}; failed: {failed if failed is not None else 'not recorded'}.")
        else:
            lines.append(f"Historical news coverage: {headlines:,}/{n:,} ({100*headlines/n:.1f}%); not comparable to daily coverage.")
    if articles is not None:
        fills = news.get("filled", {})
        keys = ("title", "url", "publisher", "published")
        if articles and all(fills.get(key) == articles for key in keys):
            lines.append(f"New records: {articles:,} (includes benchmarks); title, URL, publisher, date all 100%.")
        else:
            lines.append(f"New records: {articles:,}; " + "; ".join(
                f"{label}: {fills.get(key, 'unknown')}/{articles}"
                for key,label in zip(keys, ("Title","URL","Publisher","Date"))))
    sample = run.get("news_feed_sample") or {}
    if sample.get("measured_symbols"):
        lines.append(f"Feed sample: {sample['returned_cards']:,} usable cards from {sample['measured_symbols']:,}/{sample['total_symbols']:,} tickers; {sample['outside_day_cards']:,} outside date; {sample['future_cards']:,} future. Not a market-wide census.")
    if run.get("news_http_stop"):
        issues.append(f"TradingView news stopped with HTTP {run['news_http_stop']}")
    if issues:
        lines.append("Source issues: " + "; ".join(issues) + ".")
    if samples:
        lines.append("Wire coverage: " + "; ".join(samples) + ".")
    if report := optional.get("TickerTick"):
        lines.append(f"TickerTick: {report.get('retained_records', 0):,} retained additional records; {report.get('retained_tickers', 0):,} matched tickers; {report.get('complete_chunks', 0)}/{report.get('chunks', 0)} batches complete.")
    if report := optional.get("finra_interest"):
        if report.get("settlement_date"):
            lines.append(f"FINRA short interest: {report.get('matched', 0):,} matched tickers; settlement {report['settlement_date']}.")
    if report := optional.get("finra_volume"):
        if report.get("trade_date"):
            lines.append(f"FINRA short volume: {report.get('matched', 0):,} matched tickers; off-exchange reported volume only.")
    if run.get("status") == "recovered_legacy":
        lines.append("Recovered legacy archive; same-day news fill not recorded.")
    if run.get("status") == "failed":
        lines.append("Collection did not complete; no verified daily download.")
    lines.append("Drive: " + ("Verified monthly publication." if drive else "Not verified for this revision."))
    details = "".join(f"<p>{escape(line)}</p>" for line in lines)
    if empty:
        details += f"<details><summary>Empty columns ({len(empty)})</summary><p>{escape(', '.join(empty))}</p></details>"
    details += f'<p><a href="{DRIVE}">Drive files</a></p>'
    details += "".join(attempts)
    label = date.fromisoformat(day).strftime("%m/%d/%y")
    total = f"{n:,}" if n is not None else "—"
    return f'<tr><td>{label}</td><td>{downloads}</td><td>{total}</td><td>{pct}</td><td><details><summary>{status} Details</summary>{details}</details></td></tr>'


def release(month):
    return json.loads(gh("api", f"repos/{REPO}/releases/tags/daily-csv-{month}"))


def assets_by_name(info):
    return {a["name"]: a for a in info["assets"]}


def fetch_asset(month, name, path):
    gh("release", "download", f"daily-csv-{month}", "--repo", REPO,
       "--pattern", name, "--output", path)


def old_row(rows, day):
    return rows.get(day, "")


def publish_month(folder, work, rows):
    month = folder.name
    pointer = json.loads((folder/"current.json").read_text())
    bundle = folder/"revisions"/pointer["revision"]
    manifest_path = bundle/"manifest.json"
    revision = digest(manifest_path)
    if revision != pointer["revision"]:
        raise ValueError("Monthly manifest pointer mismatch")
    info = release(month)
    if f"Current revision {revision[:24]}" not in info["body"].splitlines():
        return
    drive = f"Drive verified revision {revision}" in info["body"].splitlines()
    history_path = bundle/"run_history.json"
    manifest = json.loads(manifest_path.read_text())
    if digest(history_path) != manifest["supplemental"]["run_history.json"]:
        raise ValueError("Run history checksum mismatch")
    history = {k:v for k,v in json.loads(history_path.read_text()).items()
               if k == v.get("trading_date") and k.startswith(month+"-")}
    existing = assets_by_name(info)
    names = lambda day, group: f"TradingView_{day}_{group}.csv"
    pending = {day for day, run in history.items() if any(
        names(day, g) not in existing or names(day, g) not in rows.get(day, "") for g in GROUPS[:2]) or
        (run.get("cap_counts", {}).get("Unresolved", 0) and names(day, "Unresolved") not in existing)}
    if pending:
        counts = {day: {g:0 for g in GROUPS} for day in pending}
        for group in GROUPS:
            filename = f"{month.replace('-', '_')}_{group}"
            source = bundle/(filename+".csv")
            if not source.exists():
                source = work/(filename+".csv")
                fetch_asset(month, filename+"_"+revision[:24]+".csv", source)
            if digest(source) != manifest["files"][group]["csv_sha256"]:
                raise ValueError("Monthly source checksum mismatch")
            from contextlib import ExitStack
            with source.open(encoding="utf-8-sig", newline="") as src, ExitStack() as stack:
                reader = csv.DictReader(src, strict=True)
                writers = {}
                for day in pending:
                    out = stack.enter_context((work/names(day,group)).open("w",encoding="utf-8",newline=""))
                    header = list(history[day].get("field_coverage", {}))
                    if not header or reader.fieldnames[:len(header)] != header:
                        raise ValueError(f"Receipt schema differs from monthly CSV for {day}")
                    writer = csv.DictWriter(out, fieldnames=header, extrasaction="ignore", lineterminator="\r\n")
                    writer.writeheader()
                    writers[day] = writer
                for record in reader:
                    day = record["trade_date"]
                    if day in pending and record["snapshot_id"] == day:
                        if None in record or None in record.values():
                            raise ValueError("Invalid CSV row width")
                        if any(record[k] for k in reader.fieldnames[len(writers[day].fieldnames):]):
                            raise ValueError(f"Unexpected nonblank historical extension for {day}")
                        writers[day].writerow(record)
                        counts[day][group] += 1
        for day in sorted(pending):
            if sum(counts[day].values()) != history[day]["ticker_count"]:
                raise ValueError(f"Daily row count mismatch for {day}")
            for group in GROUPS:
                if group == "Unresolved" and not counts[day][group]:
                    continue
                name = names(day, group)
                source = work/name
                if name not in existing:
                    gh("release", "upload", f"daily-csv-{month}", source, "--repo", REPO)
                readback = work/("verified_"+name)
                fetch_asset(month, name, readback)
                if digest(source) != digest(readback):
                    raise ValueError(f"Daily CSV readback mismatch: {name}")
        existing = assets_by_name(release(month))
    for day, run in history.items():
        links = {}
        for group,label in zip(GROUPS, ("Nano/Mid","Large/Mega","Unresolved")):
            asset = existing.get(names(day,group))
            if asset and asset.get("state") == "uploaded" and (day in pending or names(day,group) in old_row(rows, day)):
                links[label] = asset["browser_download_url"]
        old = rows.get(day, "")
        rows[day] = receipt_row(run, links, drive or "Drive: Verified monthly publication." in old, (m.group(0) for m in ATTEMPT.finditer(old)))


def attempt_note(run_id, attempt, outcome):
    key = f"{run_id}.{attempt}"
    url = f"{BASE}/actions/runs/{run_id}/attempts/{attempt}"
    return f'<!-- attempt:{key} --><p><a href="{url}">Run attempt {key}</a>: {escape(outcome)}.</p><!-- /attempt -->'


def update_page(root, day, outcome):
    info = json.loads(gh("api", f"repos/{REPO}/contents/{PAGE}?ref=main"))
    page = base64.b64decode(info["content"]).decode()
    rows = dict(ROW.findall(page))
    if not rows or "<!-- daily rows -->" not in page:
        raise ValueError("Expected daily results markers missing")
    with tempfile.TemporaryDirectory() as temp:
        for folder in sorted(root.glob("????-??")):
            # Only the current and previous month; no unlimited historical rebuild.
            target = date.fromisoformat(day).replace(day=1)
            if folder.name not in (target.strftime("%Y-%m"), (target-timedelta(days=1)).strftime("%Y-%m")):
                continue
            if (folder/"current.json").exists():
                work = Path(temp)/folder.name
                work.mkdir()
                try:
                    publish_month(folder, work, rows)
                except Exception as exc:
                    print(f"Daily display export for {folder.name} incomplete: {type(exc).__name__}: {exc}", flush=True)
    if outcome == "failure" and day not in rows:
        run_info = json.loads(gh("api", f"repos/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"))
        run = {"trading_date":day, "started_at":run_info.get("run_started_at") or run_info["created_at"], "status":"failed"}
        rows[day] = receipt_row(run, {}, False)
    if day in rows:
        run_id, attempt = os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"]
        note = attempt_note(run_id, attempt, outcome)
        if f"<!-- attempt:{run_id}.{attempt} -->" not in rows[day]:
            rows[day] = rows[day].replace("</details></td></tr>", note+"</details></td></tr>", 1)
    output = page.split("<!-- daily rows -->")[0] + "<!-- daily rows -->\n" + "\n".join(
        f"<!-- day:{d} -->\n{rows[d]}\n<!-- /day -->" for d in sorted(rows, reverse=True)) + "\n</table>\n"
    if output == page:
        return
    body = json.dumps({"message":"Update TradingView A daily results index", "branch":"main",
                       "sha":info["sha"], "content":base64.b64encode(output.encode()).decode()})
    subprocess.run(["gh","api","--method","PUT",f"repos/{REPO}/contents/{PAGE}","--input","-"],
                   input=body, text=True, capture_output=True, check=True, timeout=45)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--day", required=True)
    parser.add_argument("--outcome", choices=["success","failure"], required=True)
    args = parser.parse_args()
    if os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise SystemExit("Wrong repository or branch")
    date.fromisoformat(args.day)
    update_page(args.root, args.day, args.outcome)
