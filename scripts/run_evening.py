#!/usr/bin/env python3
from __future__ import annotations

import argparse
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
        return

    work = ROOT / ".cache/evening_run"
    work.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["SCREENER_CACHE_DIR"] = str(ROOT / ".cache/smcolab")
    env["SCREENER_RESULTS_DIR"] = str(ROOT / ".cache/collector_results")
    env["SCREENER_EVIDENCE_DIR"] = str(ROOT / "data/source_snapshots")
    subprocess.run([sys.executable, str(ROOT / "collectors/smcolab_extended.py")], cwd=work, env=env, check=True)
    candidates = sorted(work.glob("*smcolab.csv"), key=lambda path: path.stat().st_mtime, reverse=True)
    if not candidates:
        raise RuntimeError("Collector did not create a CSV")
    source = candidates[0]
    frame = pd.read_csv(source, low_memory=False)
    try:
        frame = enrich_from_environment(frame)
        print("News status counts:", frame["News Status"].value_counts(dropna=False).to_dict())
        print("Digest status counts:", frame["Daily Digest AI Status"].value_counts(dropna=False).to_dict())
    except Exception as exc:
        # Optional news enrichment must not block the core screener snapshot.
        print(f"Optional Alpha Vantage/Gemini news enrichment failed: {type(exc).__name__}")
    data_date = pd.to_datetime(frame["Data Date"], errors="raise").iloc[0].strftime("%Y-%m-%d")
    now_et = pd.Timestamp.now(tz="America/New_York")
    bootstrap = os.environ.get("SCREENER_BOOTSTRAP", "0") == "1"
    frame["Snapshot Type"] = "EVENING"
    frame["Snapshot Timestamp ET"] = now_et.isoformat()
    frame["Snapshot Status"] = (
        "BOOTSTRAP_WEEKEND_FOR_NEXT_OPEN"
        if bootstrap
        else "FINAL_SESSION_PLUS_EXTENDED_FIELDS"
    )
    frame["Source Collector"] = "smcolab_extended"
    target = ROOT / f"data/snapshots/evening/{data_date}_evening_full.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(target, index=False)
    runs, picks = run_snapshot(target, ROOT, "EVENING")
    print(f"Saved {target.relative_to(ROOT)}")
    print(f"Frozen {len(picks)} picks across {len(runs)} separate strategies/tiers")


if __name__ == "__main__":
    main()

