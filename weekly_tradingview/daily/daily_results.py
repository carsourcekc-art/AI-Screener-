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


def receipt_row(run, links, drive, attempts=()):
    day = run["trading_date"]
    n = run.get("ticker_count")
    counts = run.get("news_coverage", {})
    headlines = counts.get("headlines")
    pct = f"{100*headlines/n:.1f}%" if n and headlines is not None else "—"
    started = datetime.fromisoformat(run["started_at"]).astimezone(CENTRAL)
    timing = started.strftime("%b %d, %I:%M %p CT")
    fields = run.get("field_coverage", {})
    empty = [key for key, value in fields.items() if value == 0]
    news = run.get("daily_news_added", {})
    articles = news.get("records")
    status = "🟡" if (run.get("status") != "complete" or empty or not drive) else "🟢"
    if n is None:
        status = "🔴"
    downloads = "<br>".join(f'<a href="{escape(url, quote=True)}">{label}</a>' for label,url in links.items()) or "Pending"
    lines = [f"Started: {timing}."]
    if run.get("runtime_seconds") is not None:
        seconds = run["runtime_seconds"]
        lines.append(f"Runtime: {seconds//60}m {seconds%60}s.")
    if n is not None:
        lines.append(f"Stock fields: {len(fields)}; completely empty: {len(empty)}.")
    if headlines is not None:
        lines.append(f"News tickers: {headlines:,}/{n:,}; confirmed no news: {counts.get('confirmed_no_news', 'unknown')}; failed requests: {counts.get('failed_request', 'not recorded')}.")
    if articles is not None:
        fills = news.get("filled", {})
        lines.append(f"New news records: {articles:,}. " + "; ".join(
            f"{label}: {fills[key]}/{articles} ({100*fills[key]/articles:.1f}%)" if articles else f"{label}: 0 records"
            for key,label in (("title","Title"),("url","URL"),("publisher","Publisher"),("published","Date")) if key in fills))
    if run.get("news_http_stop"):
        lines.append(f"News stopped with HTTP {run['news_http_stop']}.")
    sources = run.get("supplemental_catalyst_sources")
    if sources:
        lines.append("Catalyst source report: " + json.dumps(sources, ensure_ascii=False, sort_keys=True))
    if empty:
        lines.append("Empty fields: " + ", ".join(empty) + ".")
    if run.get("status") == "recovered_legacy":
        lines.append("Recovered legacy archive; same-day news fill not recorded.")
    if run.get("status") == "failed":
        lines.append("Collection did not complete; no verified daily download.")
    lines.append("Drive: " + ("Verified monthly publication." if drive else "Not verified for this revision."))
    month = day[:7]
    details = "".join(f"<p>{escape(line)}</p>" for line in lines)
    details += f'<p><a href="{DRIVE}">Drive files</a> · <a href="{BASE}/releases/tag/daily-csv-{month}">Monthly CSV</a></p>'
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
            rows[day] = rows[day].replace("</details>", note+"</details>", 1)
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
