#!/usr/bin/env python3
"""Finish the SAME source run; do not repeat stock discovery or provider pulls."""
import argparse
import csv
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from screener.chatgpt_supplement import timestamp
from screener.full_run import finalize, read_csv, blank


def gemini_followup(stage, cutoff, symbols):
    key = os.getenv("GEMINI_API_KEY")
    if not symbols:
        return {"status": "NO_NEW_NEWS", "new_digests": 0}
    if not key:
        return {"status": "GEMINI_API_KEY_MISSING", "new_digests": 0}
    import pandas as pd
    from screener.news_digest import enrich_news_frame
    path = stage / "extended_chatgpt_reviewed.csv"
    columns, rows = read_csv(path)
    selected = [row for row in rows if row["Ticker"] in symbols and blank(row.get("Daily Digest"))]
    if not selected:
        return {"status": "NO_MISSING_NEW_DIGESTS", "new_digests": 0}
    enhanced = enrich_news_frame(pd.DataFrame(selected), gemini_key=key, now=timestamp(cutoff))
    updates, added = {}, 0
    for row in enhanced.to_dict("records"):
        updates[row["Ticker"]] = {name: row.get(name, "") for name in
                                  ("Daily Digest AI Status", "News Evidence JSON")}
        if not blank(row.get("Daily Digest")):
            updates[row["Ticker"]]["Daily Digest"] = row["Daily Digest"]
            added += 1
    # Preserve the exact strings/units in every unrelated source cell.
    for name, compatibility in (("extended_chatgpt_reviewed.csv", False),
                                 ("screener_chatgpt_reviewed.csv", True)):
        file = stage / name
        fields, data = read_csv(file)
        for row in data:
            if row["Ticker"] not in updates:
                continue
            for field, value in updates[row["Ticker"]].items():
                if field not in fields and compatibility:
                    continue
                if field not in fields:
                    fields.append(field)
                row[field] = value
            if "Populated Field Count" in row:
                row["Populated Field Count"] = sum(not blank(value) for field, value in row.items()
                                                  if field != "Populated Field Count")
        with file.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(data)
    statuses = enhanced["Daily Digest AI Status"].value_counts(dropna=False).to_dict()
    return {"status": "ATTEMPTED", "new_digests": added, "statuses": statuses}


def main():
    parser = argparse.ArgumentParser()
    for name in ("run-directory", "evidence", "research-log", "output"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    allowed = (ROOT / "outputs/research").resolve()
    for value in (args.run_directory, args.evidence, args.research_log, args.output):
        if not Path(value).resolve().is_relative_to(allowed):
            parser.error("All run paths must stay inside outputs/research")
    result = finalize(args.run_directory, args.evidence, args.research_log, args.output,
                      digest_enricher=gemini_followup)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
