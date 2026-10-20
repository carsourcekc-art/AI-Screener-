#!/usr/bin/env python3
"""Prepare, finish or verify a combined source + ChatGPT research run."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from screener.full_run import prepare, finalize, verify_saved


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="operation", required=True)
    start = sub.add_parser("prepare")
    start.add_argument("--run-directory", required=True)
    start.add_argument("--cutoff", required=True)
    finish = sub.add_parser("finalize")
    for name in ("run-directory", "evidence", "research-log", "output"):
        finish.add_argument("--" + name, required=True)
    verify = sub.add_parser("verify-saved")
    verify.add_argument("--downloaded-directory", required=True)
    verify.add_argument("--commit", required=True)
    args = parser.parse_args()
    if args.operation == "prepare":
        result = prepare(args.run_directory, args.cutoff)
    elif args.operation == "finalize":
        result = finalize(args.run_directory, args.evidence, args.research_log, args.output)
    else:
        result = verify_saved(args.downloaded_directory, args.commit)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
