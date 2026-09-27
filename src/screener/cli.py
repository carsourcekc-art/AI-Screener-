from __future__ import annotations

import argparse
from pathlib import Path

from .runner import run_snapshot


def main() -> None:
    parser = argparse.ArgumentParser(prog="ai-screener")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Freeze strategy picks from a snapshot CSV")
    run.add_argument("csv")
    run.add_argument("--type", choices=["EVENING", "MORNING"])
    run.add_argument("--root", default=str(Path.cwd()))
    args = parser.parse_args()
    if args.command == "run":
        runs, picks = run_snapshot(args.csv, args.root, args.type)
        for row in runs.itertuples(index=False):
            selected = picks[picks["strategy_id"].eq(row.strategy_id)]["ticker"].tolist()
            print(f"{row.strategy_id}: {', '.join(selected) if selected else 'NO PICKS'}")


if __name__ == "__main__":
    main()

