#!/usr/bin/env python3
"""Plan/merge conversation worker checkpoints without running provider calls."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from screener.parallel_research import make_plan, merge_shards


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("--run-directory", required=True)
    plan.add_argument("--output", required=True)
    plan.add_argument("--workers", type=int, default=5)
    merge = sub.add_parser("merge")
    merge.add_argument("--plan", required=True)
    merge.add_argument("--template", required=True)
    merge.add_argument("--checkpoint", action="append", default=[])
    merge.add_argument("--output", required=True)
    args = parser.parse_args()
    if args.command == "plan":
        run = Path(args.run_directory)
        result = make_plan(read(run / "chatgpt_work_queue.json"),
                           read(run / "chatgpt_evidence_template.json"),
                           run.name, args.workers)
        write(args.output, result)
    else:
        result = merge_shards(read(args.plan), read(args.template),
                              [read(path) for path in args.checkpoint])
        destination = Path(args.output)
        destination.mkdir(parents=True, exist_ok=False)
        for name, value in (("research_log.json", result["research_log"]),
                            ("approved_evidence.json", result["evidence"]),
                            ("merge_report.json", result["report"])):
            write(destination / name, value)
        print(json.dumps(result["report"], indent=2))


if __name__ == "__main__":
    main()
