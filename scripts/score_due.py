#!/usr/bin/env python3
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from screener.scoring import score_pending


if __name__ == "__main__":
    _, strategies = score_pending(ROOT)
    print(strategies.tail(20).to_string(index=False) if len(strategies) else "No completed runs to score")

