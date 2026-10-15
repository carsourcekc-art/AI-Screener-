#!/usr/bin/env python3
"""Daily file only: fresh discovery, existing calculations, no archive/scoring."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import hashlib
import os
from pathlib import Path
import shutil
import sys
import time

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from screener.calendar import latest_completed_session, session_for_day
from screener.collection_supervisor import run_supervised
from screener.compact import atomic_json, comparison, coverage, export_frame, immutable_csv, strict_view, validate_publication
from screener.profiles import fingerprint, load_settings


def schedule_eligible(now=None):
    now = pd.Timestamp.now(tz="America/New_York") if now is None else pd.Timestamp(now).tz_convert("America/New_York")
    try:
        session_for_day(now.date().isoformat())
    except ValueError:
        return False
    return latest_completed_session(now).date() == now.date() and 17*60+15 <= now.hour*60+now.minute <= 18*60+15


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scheduled", action="store_true")
    parser.add_argument("--max-candidates", type=int, help="Cap a live test to 1–200 qualifying tickers")
    parser.add_argument("--max-universe", type=int, help="Sample at most 1–2000 tickers before price history in a live test")
    args = parser.parse_args()
    if args.max_candidates is not None and not 1 <= args.max_candidates <= 200:
        parser.error("--max-candidates must be between 1 and 200")
    if args.max_universe is not None and not 1 <= args.max_universe <= 2000:
        parser.error("--max-universe must be between 1 and 2000")
    if args.max_universe is not None and args.max_candidates is None:
        parser.error("--max-universe can only be used with a capped live test")
    session = latest_completed_session().strftime("%Y-%m-%d")
    run_id = os.environ.get("GITHUB_RUN_ID", datetime.now(timezone.utc).strftime("local-%Y%m%dT%H%M%SZ"))
    test_only = args.max_candidates is not None
    attempt_root = ROOT / ("outputs/compact/tests/attempts" if test_only else "outputs/compact/attempts")
    attempt = attempt_root / (run_id + ".json")
    started = time.monotonic()
    health = {"status": "STARTED", "session": session,
              "run_id": run_id, "run_mode": "SMALL_LIVE_TEST" if test_only else "FULL_LIVE_RUN",
              "test_only": test_only, "test_candidate_limit": args.max_candidates,
              "test_universe_limit": args.max_universe,
              "code_commit": os.environ.get("COLLECT_CODE_COMMIT", os.environ.get("GITHUB_SHA")),
              "started_utc": datetime.now(timezone.utc).isoformat()}
    def save(status, **values):
        health.update(status=status, runtime_seconds=round(time.monotonic()-started, 3), **values)
        atomic_json(attempt, health)
        if not test_only:
            atomic_json(ROOT / "outputs/compact/latest_attempt.json", health)
    if args.scheduled and not schedule_eligible():
        save("OUTSIDE_WINDOW", detail="No collection: holiday/weekend/before close/outside ET window")
        return
    destination = (ROOT / "outputs/compact/tests" / f"{session}-{run_id}" if test_only
                   else ROOT / "outputs/compact" / session)
    if (destination / "screener.csv").exists():
        if not (destination / "health.json").exists():
            save("FAILED", detail="Existing CSV has no publication health; recovery review required")
            raise RuntimeError("Incomplete prior publication")
        try:
            validate_publication(destination)
        except Exception as exc:
            save("FAILED", detail=str(exc))
            raise
        save("REUSED_IMMUTABLE", detail="Digest/shape verified; no fresh collection claimed", output=str(destination.relative_to(ROOT)))
        return
    cache = ROOT / ".cache/compact"
    work = ROOT / ".cache/compact_run"
    results = work / "results"
    for path in (cache, results):
        path.mkdir(parents=True, exist_ok=True)
    # Optional one-time copy of earlier caches; archive execution is never needed.
    # The source namespace is never mutated. Once seeded, compact owns its copy.
    if not (cache / "seeded.json").exists():
        legacy = ROOT / ".cache/smcolab"
        copied = []
        if legacy.exists():
            for path in legacy.iterdir():
                if path.is_file() and path.suffix in {".pkl", ".gz", ".json"} and not (cache/path.name).exists():
                    shutil.copy2(path, cache/path.name)
                    copied.append(path.name)
        atomic_json(cache / "seeded.json", {"optional_legacy_copy": copied})
    env = os.environ.copy()
    env.update(SCREENER_COLLECTION_MODE="compact", SCREENER_SETTINGS_FILE=str(ROOT / "config/compact.json"),
               SCREENER_CACHE_DIR=str(cache), SCREENER_RESULTS_DIR=str(results),
               SCREENER_EVIDENCE_DIR=str(ROOT / ("outputs/compact/tests/evidence" if test_only else "outputs/compact/evidence") / f"{session}-{run_id}"),
               SCREENER_COMPACT_DISCOVERY=str(cache / "compact_discovery.json"),
               SCREENER_KEYLESS_NEWS_PRIMARY="1", SCREENER_USE_YAHOO_PREFILTER="0")
    if test_only:
        env["SCREENER_COMPACT_MAX_CANDIDATES"] = str(args.max_candidates)
    if args.max_universe is not None:
        env["SCREENER_COMPACT_TEST_UNIVERSE_LIMIT"] = str(args.max_universe)
    save("DISCOVERY_RUNNING")
    try:
        run_supervised([sys.executable, str(ROOT / "scripts/compact_discovery.py"), "--session", session,
                        "--output", env["SCREENER_COMPACT_DISCOVERY"]], cwd=work, env=env,
                       deadline_seconds=90, stall_seconds=60, heartbeat_seconds=20,
                       progress_prefixes=("Compact discovery:",), checkpoint_file=cache/"discovery_supervisor.json")
        save("COLLECTION_RUNNING")
        # Remove attempt-specific output so a previous failed run cannot publish it.
        for name in ("compact_extended.csv", "compact_collection_report.json"):
            (results / name).unlink(missing_ok=True)
        run_supervised([sys.executable, str(ROOT / "collectors/smcolab_extended.py")], cwd=work, env=env,
                       deadline_seconds=29*60, stall_seconds=180, heartbeat_seconds=20,
                       progress_prefixes=("Compact stage:", "Collection progress:", "News:", "Insiders:",
                           "Insider catch-up:", "Saved", "Updated", "Checking", "Stocks proceeding",
                           "Market session", "Tested field", "Saving", "Downloading"),
                       progress_file=cache/"compact_stage.json", checkpoint_file=cache/"collection_supervisor.json")
        frame = pd.read_csv(results / "compact_extended.csv", low_memory=False)
        settings = load_settings(ROOT / "config/compact.json")
        selected, reasons = strict_view(frame, settings["profiles"]["current"], session)
        if selected.empty:
            raise RuntimeError("No verified qualifying rows; not accepted as a source-complete empty screen")
        reference = json.loads((ROOT / "docs/reference/finviz_reference.json").read_text())
        output = export_frame(selected, reference)
        report = json.loads((results / "compact_collection_report.json").read_text())
        field_inventory = pd.read_csv(ROOT / "docs/SCREENER_FIELD_STATUS.csv", keep_default_na=False)
        field_status = []
        populated = coverage(output)
        extended_populated = coverage(selected)
        for _, row in field_inventory.iterrows():
            item = row.to_dict()
            item["deployed"] = True
            item["code_commit"] = os.environ.get("COLLECT_CODE_COMMIT", os.environ.get("GITHUB_SHA"))
            item["current_populated_rows"] = populated.get(item["field"], extended_populated.get(item["collector_field"], 0))
            item["current_row_count"] = len(output)
            if item["field"] in ("All-Time High", "All-Time Low", "Insider Transactions", "Institutional Transactions"):
                item["status"] = "STILL_EMPTY"
                item["exception"] = "No compatible exact implementation; source-specific estimates/ranges retained in extended file"
            item["availability_note"] = "Population does not prove accuracy; accepted source evidence and exceptions retained"
            field_status.append(item)
        health.update(row_count=len(output), requested_columns=len(output.columns),
                      coverage=coverage(output), filters_sha256=fingerprint(settings["profiles"]["current"]),
                      collection=report, limits=["Reference date alignment and >=95% recall unproved",
                         "News coverage partial; incomplete insider history remains missing",
                         "Lifetime ranges and exact ownership transaction changes unavailable",
                         "Three distinct-session reliability runs pending"],
                      all_published_rows_meet_known_required_filters=True,
                      news_insider_cutoff_utc=report.get("news_insider_cutoff_utc"),
                      collected_utc=report.get("collected_utc"),
                      missing_columns=[c for c, count in populated.items() if count == 0])
        staging = work / (("test_" if test_only else "publication_") + run_id)
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        # Extended provenance precedes the exact-schema immutable output.
        immutable_csv(staging / "extended.csv", selected)
        atomic_json(staging / "comparison.json", comparison(output, ROOT/"docs/reference/1013Smuni.csv", reference))
        atomic_json(staging / "fields.json", field_status)
        if (results / "compact_preselection_exclusions.json").exists():
            shutil.copy2(results / "compact_preselection_exclusions.json", staging / "preselection_exclusions.json")
        atomic_json(staging / "exclusions.json", {"counts": reasons[reasons.ne("")].value_counts().to_dict()})
        health.update(status="PARTIAL", runtime_seconds=round(time.monotonic()-started, 3))
        immutable_csv(staging / "screener.csv", output)
        health["csv_sha256"] = hashlib.sha256((staging / "screener.csv").read_bytes()).hexdigest()
        atomic_json(staging / "health.json", health)
        validate_publication(staging)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise ValueError("Publication directory already exists; review required")
        staging.rename(destination)
        save("PARTIAL", output=str((destination / "screener.csv").relative_to(ROOT)))
        print(f"Saved compact daily CSV: {session}; {len(output)} stocks; field limits explicit", flush=True)
    except Exception as exc:
        save("FAILED", failure_type=type(exc).__name__, detail=str(exc)[:300],
             next_action="RESUME: inspect this run/cache checkpoint; no whole-job automatic retry")
        raise


if __name__ == "__main__":
    main()
