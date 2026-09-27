#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def run(script: str, *args: str) -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args], cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["auto", "morning", "evening", "score", "all"], default="auto")
    args = parser.parse_args()
    mode = args.mode
    if mode == "all":
        run("score_due.py")
        run("run_evening.py", "--force")
        return
    if mode == "morning":
        run("run_morning.py", "--force")
        return
    if mode == "evening":
        run("score_due.py")
        run("run_evening.py", "--force")
        return
    if mode == "score":
        run("score_due.py")
        return

    now = pd.Timestamp.now(tz="America/New_York")
    minutes = now.hour * 60 + now.minute
    if 9 * 60 + 40 <= minutes <= 10 * 60 + 15:
        run("run_morning.py")
    elif 17 * 60 + 15 <= minutes <= 18 * 60 + 15:
        run("score_due.py")
        run("run_evening.py")
    else:
        print(f"No scheduled task at {now.isoformat()}")


if __name__ == "__main__":
    main()

