#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from screener.calendar import inside_window, latest_completed_session
from screener.news_digest import enrich_from_environment
from screener.runner import run_snapshot
from screener.archive import read_archive, publish_archive, write_frame
from screener.profiles import profile_view
from screener.collection_supervisor import run_supervised


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if not args.force and not inside_window("EVENING"):
        print("Outside evening window; no action")
        return

    expected_session = latest_completed_session().strftime("%Y-%m-%d")
    target = ROOT / f"data/snapshots/evening/{expected_session}_evening_full.csv"
    if target.exists():
        print(
            f"Immutable EVENING snapshot already exists for {expected_session}; "
            "skipping duplicate collection."
        )
        if pd.read_csv(target, nrows=1).empty:
            print("Saved current profile has no candidates; no pick run to recover")
            return
        # Preserve the file but allow recovery if pick freezing was interrupted.
        run_snapshot(target, ROOT, "EVENING")
        return

    work = ROOT / ".cache/evening_run"
    work.mkdir(parents=True, exist_ok=True)
    archive_root = ROOT / "data/archives/evening"
    archive_manifest = archive_root / expected_session / "manifest.json"
    pointer = work / "capture_manifest.json"
    if archive_manifest.exists():
        frame, saved = read_archive(archive_manifest)
        views = {name: profile_view(frame, saved["settings"], name) for name in ["current", "expanded"]}
        print("Reusing completed archive; no provider collection or digest requests")
    else:
        views = None
    env = os.environ.copy()
    env["SCREENER_CACHE_DIR"] = str(ROOT / ".cache/smcolab")
    env["SCREENER_RESULTS_DIR"] = str(ROOT / ".cache/collector_results")
    env["SCREENER_EVIDENCE_DIR"] = str(ROOT / "data/source_snapshots")
    env["SCREENER_ARCHIVE_DIR"] = str(archive_root)
    env["SCREENER_SETTINGS_FILE"] = str(ROOT / "config/system.json")
    env["SCREENER_CAPTURE_MANIFEST"] = str(pointer)
    if views is None:
        pointer.unlink(missing_ok=True)
        run_supervised(
            [sys.executable, str(ROOT / "collectors/smcolab_extended.py")],
            cwd=work, env=env, deadline_seconds=165*60, stall_seconds=180,
            heartbeat_seconds=30,
            progress_prefixes=("Collection progress:", "News:", "Insiders:",
                "Insider catch-up:", "Saved", "Updated", "Checking", "Stocks proceeding",
                "Market session", "Tested field", "Saving", "Downloading"),
            checkpoint_file=ROOT / ".cache/smcolab/collection_supervisor.json",
        )
        if not pointer.exists():
            raise RuntimeError("Collector did not create the broad capture manifest")
        context = json.loads(pointer.read_text())
        if context["session_date"] != expected_session:
            raise RuntimeError("Collector returned an unexpected market session")
        frame = pd.read_csv(context["collector_file"], low_memory=False)
        try:
            # Current candidates precede expanded/archive-only candidates. The
            # existing four-call limit stays intact; all raw headlines survive.
            frame = enrich_from_environment(frame)
            print("News status counts:", frame["News Status"].value_counts(dropna=False).to_dict())
            print("Digest status counts:", frame["Daily Digest AI Status"].value_counts(dropna=False).to_dict())
        except Exception as exc:
            print(f"Optional Gemini digest enrichment failed: {type(exc).__name__}")
        frame["Snapshot Type"] = "EVENING"
        frame["Snapshot Timestamp ET"] = pd.Timestamp.now(tz="America/New_York").isoformat()
        frame["Snapshot Status"] = (
            "BOOTSTRAP_WEEKEND_FOR_NEXT_OPEN" if os.environ.get("SCREENER_BOOTSTRAP", "0") == "1"
            else "FINAL_SESSION_PLUS_EXTENDED_FIELDS"
        )
        frame["Source Collector"] = "smcolab_extended"
        views = publish_archive(archive_root, context, frame)
        print(f"Saved broad archive: {len(frame)} rows; expanded daily: {len(views['expanded'])} rows")
    frame = views["current"]
    data_date = expected_session
    target = ROOT / f"data/snapshots/evening/{data_date}_evening_full.csv"
    expanded_target = ROOT / f"data/snapshots/expanded/{data_date}_evening_expanded.csv"
    write_frame(expanded_target, views["expanded"])
    write_frame(target, frame)
    if frame.empty:
        print("Current profile has no candidates; archive and expanded file saved; no pick run frozen")
        return
    runs, picks = run_snapshot(target, ROOT, "EVENING")
    print(f"Saved {target.relative_to(ROOT)}")
    print(f"Frozen {len(picks)} picks across {len(runs)} separate strategies/tiers")


if __name__ == "__main__":
    main()

