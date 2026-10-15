#!/usr/bin/env python3
"""Measure bulk completed-day history on the same bounded research sample."""
import argparse
from pathlib import Path
import json
import sys
import subprocess

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from screener.calendar import latest_completed_session
from screener.compact import deterministic_candidate_sample
from screener.research import discovery_values
from screener.bulk_prices import fetch_bulk_prices


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=500)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if not 1 <= args.target <= 500:
        parser.error("target must be between 1 and 500")
    root = Path(args.output)
    root.mkdir(parents=True, exist_ok=True)
    session = latest_completed_session().strftime("%Y-%m-%d")
    discovery = root / "discovery.json"
    subprocess.run([sys.executable, str(ROOT / "scripts/compact_discovery.py"), "--session", session,
        "--output", str(discovery), "--settings", str(ROOT / "config/research.json")], check=True, timeout=90)
    selected = deterministic_candidate_sample(discovery_values(json.loads(discovery.read_text()), session), args.target)
    selected.to_csv(root / "selected_basic.csv", index=False)
    seed, report = fetch_bulk_prices(selected, session, root)
    print(f"Bulk price pilot: {report.get('accepted_symbols', 0)}/{len(selected)} accepted; {report['requests']} requests; status {report['status']}", flush=True)


if __name__ == "__main__":
    main()
