#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from screener.calendar import current_session, inside_window
from screener.morning import build_morning_snapshot
from screener.runner import run_snapshot


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if not args.force and not inside_window("MORNING"):
        print("Outside morning window; no action")
        return
    evening_files = sorted((ROOT / "data/snapshots/evening").glob("*_evening_full.csv"))
    if not evening_files:
        print("No evening snapshot exists yet; morning runs begin after the first evening run")
        return
    session = current_session().strftime("%Y-%m-%d")
    target = ROOT / f"data/snapshots/morning/{session}_morning_full.csv"
    if not target.exists():
        build_morning_snapshot(evening_files[-1], target)
    runs, picks = run_snapshot(target, ROOT, "MORNING")
    print(f"Saved {target.relative_to(ROOT)}")
    print(f"Frozen {len(picks)} picks across {len(runs)} separate strategies/tiers")


if __name__ == "__main__":
    main()
