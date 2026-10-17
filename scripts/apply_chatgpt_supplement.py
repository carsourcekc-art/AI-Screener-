#!/usr/bin/env python3
"""Save reviewed ChatGPT findings into a new research file and evidence report."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from screener.chatgpt_supplement import apply_file

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--compatibility", action="store_true", help="Preserve the short export's columns, units and formatting")
    args = parser.parse_args()
    print(json.dumps(apply_file(args.input, args.evidence, args.output, compatibility=args.compatibility), indent=2))
