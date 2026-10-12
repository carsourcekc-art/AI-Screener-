"""Small read-only Yahoo check; never runs the production collector or writes picks."""
import argparse
import json
from pathlib import Path
import sys
import time

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from screener.yahoo_requests import PacedYahooClient, YahooRequestGate
from screener.profiles import load_settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--primary", nargs="+", required=True)
    parser.add_argument("--research", nargs="*", default=[])
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    symbols = list(dict.fromkeys(args.primary + args.research))
    if not 1 <= len(symbols) <= 6:
        parser.error("Use one to six symbols for this bounded check")
    policy = load_settings(ROOT / "config/system.json")["request_policy"]
    start = time.monotonic()
    gate = YahooRequestGate(max_inflight=policy["yahoo_max_inflight"],
                           spacing_seconds=policy["yahoo_spacing_seconds"],
                           cooldown_seconds=policy["yahoo_cooldown_seconds"],
                           optional_request_limit=policy["yahoo_optional_request_limit"],
                           deadline=start + 85.)
    client = PacedYahooClient(yf, policy, gate=gate)
    client.set_detail_priority(args.primary)
    error = None
    frame = pd.DataFrame()
    try:
        frame = client.download(tickers=symbols, start=args.start, end=args.end,
                                interval="1d", group_by="ticker", timeout=10,
                                progress=False, auto_adjust=False, actions=False)
    except Exception as exc:
        # Provider messages can contain authentication tokens; store class only.
        error = type(exc).__name__
    available = []
    if isinstance(frame.columns, pd.MultiIndex):
        for symbol in symbols:
            if symbol in frame.columns.get_level_values(0) and frame[symbol].get("Close", pd.Series(dtype=float)).notna().any():
                available.append(symbol)
    report = {"status": "PASS" if set(available) == set(symbols) else "SOURCE_INCOMPLETE",
              "production_collector_executed": False,
              "requested": symbols, "available": available, "error_type": error,
              "start_date": args.start, "end_date_exclusive": args.end,
              "policy": policy, "request_report": gate.report(),
              "elapsed_seconds": round(time.monotonic() - start, 3),
              "limit": "Small transport check; not broad-universe reliability or a new production snapshot."}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
