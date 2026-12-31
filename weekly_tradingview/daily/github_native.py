"""Native private repository runner. GitHub is the authoritative monthly CSV store."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import zipfile

import pandas_market_calendars as calendars
import pyarrow as pa
from pyarrow import csv as arrow_csv, parquet

from archive_github import archive_bundle, check_archive, gh, read_release, verify_state
from catalysts import archive_news, counts
from monthly import CAP_GROUPS, file_hash, prepare_month, trading_date, schema_signature
from publish import publish, rclone
from run_daily import TYPES, LEGACY_TYPES, begin, create_stock_csv, read_json, write_json, summaries, save_summary


def tag(month):
    return "daily-csv-" + month.strftime("%Y-%m")


def restore(repo, month, root, supplemental_only=False):
    release = read_release(repo, tag(month), missing=True)
    if not release:
        return None
    match = re.search(r"^Current revision ([0-9a-f]{24})$", release["body"] or "", re.M)
    if not match:
        # An interrupted first publication can be retried; no generation was committed.
        if release["body"] == "CSV verification pending.":
            return None
        raise RuntimeError("Missing validated monthly release pointer")
    revision = match[1]
    folder = root / month.strftime("%Y-%m")
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        state = path / "state.zip"
        gh("release", "download", tag(month), "--repo", repo, "--pattern", f"state_{revision}.zip", "--output", state)
        bundle = path / "bundle"
        manifest = verify_state(state, revision, bundle)
        prefix = month.strftime("%Y_%m")
        if manifest["month"] != prefix:
            raise RuntimeError("Monthly state belongs to the wrong month")
        if not supplemental_only:
            # Reconstruct old archives using their original column types and
            # validate their original checksums before any schema migration.
            if manifest.get("schema") == schema_signature(TYPES):
                restore_types = TYPES
            elif manifest.get("schema") == schema_signature(LEGACY_TYPES):
                restore_types = LEGACY_TYPES
            else:
                raise RuntimeError("Unknown archived stock schema")
            for group in CAP_GROUPS:
                csv = bundle / f"{prefix}_{group}.csv"
                gh("release", "download", tag(month), "--repo", repo, "--pattern", f"{prefix}_{group}_{revision}.csv", "--output", csv)
                expected = manifest["files"][group]
                if file_hash(csv) != expected["csv_sha256"]:
                    raise RuntimeError(f"Restored CSV checksum mismatch: {group}")
                table = arrow_csv.read_csv(csv, convert_options=arrow_csv.ConvertOptions(column_types=restore_types, strings_can_be_null=False, null_values=[""]))
                target = csv.with_suffix(".parquet")
                parquet.write_table(table, target, compression="zstd")
                if file_hash(target) != expected["parquet_sha256"] or table.num_rows != expected["rows"] or not parquet.read_table(target).equals(table, check_metadata=True):
                    raise RuntimeError(f"Restored Parquet mismatch: {group}")
        # Local cache uses the same pointer protocol as the pipeline.
        import shutil
        generation = file_hash(bundle/"manifest.json")
        target = folder/"revisions"/generation
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(bundle, target, dirs_exist_ok=True)
        write_json(folder/"current.json", {"revision": generation, "month": prefix})
        return target


def deliver(repo, month, bundle, remote, summary):
    history = read_json(bundle / "run_history.json")
    release = read_release(repo, tag(month))
    generation = file_hash(bundle / "manifest.json")
    if not remote:
        print("Private GitHub CSV verified. Direct Drive configuration is absent; no Drive upload claimed.")
        if summary:
            with summary.open("a") as out:
                out.write("\nPrivate GitHub CSV verified. Direct Google Drive credentials unavailable to this runner.\n")
        raise RuntimeError("Private GitHub CSV is saved and verified, but required Google Drive delivery is not configured. Recovery can retry delivery without collecting again.")
    marker = f"Drive verified revision {generation}"
    if marker in release["body"].splitlines():
        print("GitHub and Drive already verified.")
        return
    # Retry the same verified GitHub bundle; never invoke collection again.
    for attempt in range(3):
        try:
            if remote.startswith("https://script.google.com/"):
                from drive_oidc import publish as publish_oidc
                if publish_oidc(bundle, remote) != generation:
                    raise RuntimeError("Drive OIDC publication revision did not verify.")
            else:
                publish(bundle, remote)
                # Publish exact named files in the monthly folder as well as the transactional generation.
                directory = remote.rstrip("/") + "/" + month.strftime("%Y-%m")
                for group in CAP_GROUPS:
                    for ext in ("csv", "parquet"):
                        name = f"{month:%Y_%m}_{group}.{ext}"
                        rclone("copyto", bundle/name, f"{directory}/{name}", "--checksum")
                        if rclone("cat", f"{directory}/{name}").stdout != (bundle/name).read_bytes():
                            raise RuntimeError(f"Drive visible file verification failed: {name}")
            break
        except (RuntimeError, OSError, subprocess.SubprocessError):
            if attempt == 2:
                raise
            print(f"Drive delivery attempt {attempt + 1} failed; retrying the same archived revision.")
            time.sleep(5 * (attempt + 1))
    gh("release", "edit", tag(month), "--repo", repo, "--notes", release["body"].replace("Google Drive publication not yet verified", "Google Drive CSV and Parquet validated") + "\n\n" + marker)
    print("Private Google Drive CSV and Parquet verified.")
    if summary:
        with summary.open("a") as out:
            out.write("\nPrivate Google Drive CSV and Parquet uploaded and read back successfully.\n")


def bootstrap(repo, request, root, previous, summary):
    from export_month import workbook_rows, LABELS
    day = date.fromisoformat(request["date"])
    snapshot = day.isoformat()
    name = request["asset"]
    monday = day - timedelta(days=day.weekday())
    if not re.fullmatch(rf"TradingView_Week_{monday:%Y_%m_%d}_\d{{8}}_\d{{6}}_\d+_\d+\.xlsx", name):
        raise ValueError("Unexpected legacy workbook name")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        workbook = path/name
        gh("release", "download", f"tradingview_week_{monday:%Y_%m_%d}", "--repo", repo, "--pattern", name, "--output", workbook)
        receipt, stocks, stories = workbook_rows(workbook, snapshot, request["started"])
        stamp = receipt["Run time UTC"]
        headers = dict(line.split("=",1) for line in LABELS.read_text().splitlines() if "=" in line)
        records = {}
        for stock in stocks:
            raw = {field:stock.get(label) for field,label in headers.items()}
            for field,value in list(raw.items()):
                if isinstance(value, datetime):
                    raw[field] = value.replace(tzinfo=value.tzinfo or timezone.utc).timestamp()
            raw["observed_at"] = stamp
            if stock["Symbol"] in records:
                raise ValueError("Duplicate security in recovered workbook")
            records[stock["Symbol"]] = raw
        if len(records) != receipt["Stocks"]:
            raise ValueError("Legacy universe differs from receipt")
        old = read_json(previous/"news.json") if previous else []
        news = archive_news(old, stories)
        end = max([datetime.fromisoformat(stamp), *(datetime.fromisoformat(x["first_seen"]) for x in stories)])
        daily = path/"snapshot.csv"
        caps, coverage = create_stock_csv(daily, day, snapshot, "legacy_recovery", records, {}, counts(news, end))
        run = dict(snapshot_id=snapshot, trading_date=snapshot, started_at=stamp, finished_at=end.isoformat(),
                   ticker_count=len(records), cap_counts=dict(caps), news_coverage={"legacy_archive_only":len(records)},
                   news_articles=len(news), major_articles=sum(x["significance"]=="major" for x in news),
                   runtime_seconds=None, news_history_sessions={}, news_history_complete=False, field_coverage=coverage,
                   market={}, status="recovered_legacy", legacy_run_id=request["run_id"])
        bundle = path/"bundle"
        manifest = prepare_month(daily, records, TYPES, bundle, previous, legacy_types=LEGACY_TYPES)
        history = read_json(previous/"run_history.json") if previous else {}
        history[snapshot] = run
        for filename,data in {"news.json":news,"news_coverage.json":{},"regular_closes.json":{},"run.json":run,"run_history.json":history}.items():
            write_json(bundle/filename,data)
        manifest["supplemental"] = {p.name:file_hash(p) for p in bundle.glob("*.json") if p.name!="manifest.json"}
        write_json(bundle/"manifest.json",manifest)
        result = archive_bundle(bundle, repo, summaries(history,False), with_state=True)
        print(f"Recovered {len(records):,} stocks for {snapshot}; {result['url']}")
        save_summary(argparse.Namespace(summary=summary), {**run,"github_csv":result,"drive_verified":False})
    # Read back from GitHub rather than reusing the input workbook.
    return restore(repo, day.replace(day=1), root)



def resume_checkpoint(repo, snapshot, root):
    if "-manual-" in snapshot:
        return
    response = json.loads(gh("api", f"repos/{repo}/actions/artifacts?per_page=100"))
    candidates = [a for a in response["artifacts"] if not a["expired"] and a["name"].startswith(f"tradingview-recovery-{snapshot}-")]
    if not candidates:
        return
    artifact = max(candidates,key=lambda a:a["created_at"])
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp)/"checkpoint.zip"
        with file.open("wb") as output:
            subprocess.run(["gh","api",f"repos/{repo}/actions/artifacts/{artifact['id']}/zip"],stdout=output,check=True,timeout=120)
        with zipfile.ZipFile(file) as source:
            for field in ("universe","stocks","validated_fields","news","daily_events"):
                name = f"{snapshot}/{field}.json"
                if name in source.namelist():
                    destination = root/"pending"/snapshot
                    destination.mkdir(parents=True,exist_ok=True)
                    write_json(destination/(field+".json"),json.loads(source.read(name)))
        print(f"Recovered checkpoint for {snapshot}.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["primary","backup","recovery","manual_snapshot","bootstrap"], required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--request", type=Path)
    parser.add_argument("--drive")
    parser.add_argument("--expected-date", type=date.fromisoformat)
    args = parser.parse_args()
    if args.mode == "manual_snapshot":
        # Treat all normal collection triggers as one snapshot per session.
        # Keep legacy historical records untouched.
        args.mode = "recovery"
    repo = os.environ["GITHUB_REPOSITORY"]
    check_archive(repo)
    now = datetime.now(timezone.utc)
    request = read_json(args.request) if args.request else None
    day = date.fromisoformat(request["date"]) if args.mode=="bootstrap" else trading_date(now)
    if args.expected_date is not None and day != args.expected_date:
        print(f"Scheduled collection window for {args.expected_date} closed before the collector started.")
        return
    if calendars.get_calendar("NYSE").schedule(start_date=day,end_date=day).empty:
        print(f"Market closed for {day}.")
        return
    month = day.replace(day=1)
    root = args.root
    root.mkdir(parents=True,exist_ok=True)
    summary = Path(os.environ["GITHUB_STEP_SUMMARY"]) if os.environ.get("GITHUB_STEP_SUMMARY") else None
    previous = restore(repo, month, root)
    snapshot = day.isoformat()
    history = read_json(previous/"run_history.json") if previous else {}
    if snapshot in history:
        print(f"Already saved {snapshot}; skipping collection.")
        deliver(repo, month, previous, args.drive, summary)
        return
    if args.mode=="bootstrap":
        previous = bootstrap(repo, request, root, previous, summary)
        deliver(repo, month, previous, args.drive, summary)
        return
    earlier = month - timedelta(days=1)
    while earlier >= day-timedelta(days=90):
        restore(repo, earlier.replace(day=1), root, supplemental_only=True)
        earlier = earlier.replace(day=1)-timedelta(days=1)
    resume_checkpoint(repo, snapshot, root)
    done = str(root/"runs"/f"{snapshot}.json")
    config = argparse.Namespace(remote=str(root), mode=args.mode, summary=summary, archive_repo=repo, github_native=True)
    begin(config, now, day, month, snapshot, done)
    pointer = read_json(root/month.strftime("%Y-%m")/"current.json")
    bundle = root/month.strftime("%Y-%m")/"revisions"/pointer["revision"]
    deliver(repo, month, bundle, args.drive, summary)


if __name__ == "__main__":
    main()
