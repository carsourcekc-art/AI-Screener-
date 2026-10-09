#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
ET = ZoneInfo("America/New_York")


def run(script: str, *args: str) -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args], cwd=ROOT, check=True)


def scheduled_kind(now: datetime) -> str | None:
    """Morning stays narrow; evening retries expire at midnight in New York."""
    now = now.astimezone(ET)
    minutes = now.hour * 60 + now.minute
    if 9 * 60 + 40 <= minutes <= 10 * 60 + 15:
        return "morning"
    if 17 * 60 + 15 <= minutes <= 23 * 60 + 59:
        return "evening"
    return None


def auto_kind(now: datetime) -> str | None:
    """Do not reinterpret a delayed morning cron as evening, or vice versa."""
    kind = scheduled_kind(now)
    cron = os.environ.get("SCREENER_SCHEDULE")
    if cron:
        intent = {
            "55 13,14 * * 1-5": "morning",
            "5,15 14,15 * * 1-5": "morning",
            "30,40,50 21,22 * * 1-5": "evening",
            "0,10 22,23 * * 1-5": "evening",
        }.get(cron.strip())
        if intent != kind:
            return None
    return kind


def health_record(record: dict, root: Path = ROOT) -> Path:
    directory = root / "outputs/run_health" / record["started_at_et"][:10]
    directory.mkdir(parents=True, exist_ok=True)
    token = record["started_at_et"].replace(":", "").replace("+", "_")
    identity = f"{record.get('workflow_run_id') or 'local'}-{token}.json"
    path = directory / identity
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    print(f"Screener health: {record['status']} ({record.get('kind') or record['mode']}); {path.relative_to(root)}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary and record["status"] != "started":
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(f"\nScreener status: **{record['status']}** at {record['started_at_et']}. {record.get('detail', '')}\n")
    return path


def base_record(mode: str, now: datetime) -> dict:
    return {
        "schema_version": 1,
        "mode": mode,
        "started_at_et": now.astimezone(ET).isoformat(),
        "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
        "workflow_event": os.environ.get("GITHUB_EVENT_NAME"),
        "scheduled_cron": os.environ.get("SCREENER_SCHEDULE"),
    }


def gate(mode: str, now: datetime, root: Path = ROOT) -> bool:
    eligible = mode != "auto" or auto_kind(now) is not None
    # An explicit morning request also cannot label afternoon prices as morning.
    if mode == "morning":
        eligible = scheduled_kind(now) == "morning"
    if not eligible:
        record = base_record(mode, now)
        record.update(status="outside_window", detail="No collection: actual start time is outside the requested collection window.")
        health_record(record, root)
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"eligible={'true' if eligible else 'false'}\n")
    return eligible


def dispatch(mode: str, now: datetime, root: Path = ROOT) -> dict:
    record = base_record(mode, now)
    kind = auto_kind(now) if mode == "auto" else mode
    if mode == "all":
        kind = "evening"
    record["kind"] = kind
    delayed_evening = mode == "auto" and kind == "evening" and (
        now.astimezone(ET).hour * 60 + now.astimezone(ET).minute > 18 * 60 + 15
    )
    if delayed_evening:
        record["collection_timing"] = "delayed_evening_actual_capture"
    if kind is None or (kind == "morning" and scheduled_kind(now) != "morning"):
        record.update(status="outside_window", detail="No collection: actual start time is outside the requested collection window.")
        health_record(record, root)
        return record

    target = None
    existed = False
    try:
        if kind in {"morning", "evening"}:
            # Import after the lightweight Actions gate, so skipped retries need no dependencies.
            sys.path.insert(0, str(root / "src"))
            from screener.calendar import current_session, latest_completed_session
            import pandas as pd
            market_now = pd.Timestamp(now)
            if mode == "auto":
                try:
                    today_session = current_session(market_now)
                except ValueError:
                    record.update(status="non_trading_day", detail="No collection: today is not an NYSE session.")
                    health_record(record, root)
                    return record
            session = current_session(market_now) if kind == "morning" else latest_completed_session(market_now)
            if mode == "auto" and kind == "evening" and session != today_session:
                record.update(status="outside_window", detail="No collection: today's NYSE session has not completed.")
                health_record(record, root)
                return record
            session_date = session.strftime("%Y-%m-%d")
            target = root / f"data/snapshots/{kind}/{session_date}_{kind}_full.csv"
            record.update(session_date=session_date, expected_snapshot=str(target.relative_to(root)))
            existed = target.exists()
        record["status"] = "started"
        health_record(record, root)
        if kind == "morning":
            run("run_morning.py")
        elif kind == "evening":
            run("score_due.py")
            if mode == "auto":
                # Scoring may cross midnight. Never start delayed collection for
                # the preceding date; its existing snapshot remains immutable.
                actual_now = datetime.now(ET)
                if auto_kind(actual_now) != "evening" or actual_now.date() != now.astimezone(ET).date():
                    record.update(status="outside_window", detail="No collection: delayed evening eligibility expired before collection.")
                    health_record(record, root)
                    return record
                delayed_evening = actual_now.hour * 60 + actual_now.minute > 18 * 60 + 15
                if delayed_evening:
                    record["collection_timing"] = "delayed_evening_actual_capture"
            run("run_evening.py", *(["--force"] if mode != "auto" or delayed_evening else []))
        elif kind == "score":
            run("score_due.py")
        if target is not None and (not target.exists() or target.stat().st_size == 0):
            raise RuntimeError("Snapshot was not produced; see collection logs (for example, missing prior evening input).")
        record.update(status="scored" if target is None else "existing" if existed else "collected")
        record["detail"] = "Scoring completed." if target is None else f"Verified {record['expected_snapshot']}; immutable snapshots and frozen picks preserved."
        if delayed_evening:
            record["detail"] += " Delayed same-date evening run; collection timestamps reflect actual capture time, not the scheduled time."
        if target is not None:
            try:
                sys.path.insert(0, str(ROOT / "scripts"))
                from field_coverage import write_coverage
                coverage = write_coverage(target, root, kind, record["session_date"], record["workflow_run_id"], existed)
                record.update(coverage_status="descriptive_only", coverage_report=str(coverage.relative_to(root)))
                print(f"Saved descriptive field coverage: {record['coverage_report']}")
            except Exception as exc:
                # A reporting failure must be visible, but cannot invalidate already
                # collected immutable snapshots or successfully frozen picks.
                record.update(coverage_status="failed", coverage_error_type=type(exc).__name__, coverage_error=str(exc))
                record["detail"] += f" Field coverage report failed: {type(exc).__name__}: {exc}"
                print(record["detail"])
        record["finished_at_et"] = datetime.now(ET).isoformat()
        health_record(record, root)
        return record
    except Exception as exc:
        record.update(status="failed", error_type=type(exc).__name__, detail=str(exc), finished_at_et=datetime.now(ET).isoformat())
        health_record(record, root)
        raise


def finalize_failure(root: Path = ROOT) -> None:
    """Turn a timeout's last 'started' marker into a durable failure, without publishing partial data."""
    run_id = os.environ.get("GITHUB_RUN_ID", "local")
    for path in (root / "outputs/run_health").glob(f"*/{run_id}-*.json"):
        record = json.loads(path.read_text())
        if record["status"] == "started":
            record.update(status="failed", error_type="InterruptedRun", detail="Collection did not complete (timeout or interrupted workflow).", finished_at_et=datetime.now(ET).isoformat())
            health_record(record, root)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["auto", "morning", "evening", "score", "all"], default="auto")
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--finalize-failure", action="store_true")
    args = parser.parse_args()
    if args.finalize_failure:
        finalize_failure()
    elif args.gate:
        gate(args.mode, datetime.now(ET))
    else:
        record = dispatch(args.mode, datetime.now(ET))
        if record["status"] == "outside_window":
            # The lightweight gate may have passed before a delayed/queued start.
            # Treat expiry as an unsuccessful collection, not a publishable run.
            raise SystemExit(78)


if __name__ == "__main__":
    main()
