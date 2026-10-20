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
    """Summarize new and previously failed news in small, independently retried batches."""
    key = os.getenv("GEMINI_API_KEY")

    path = stage / "extended_chatgpt_reviewed.csv"
    columns, rows = read_csv(path)
    retryable = lambda value: (str(value or "").startswith("GEMINI_ERROR_")
                               or str(value or "") == "AI_INPUT_LIMIT")
    selected = [row for row in rows
                if blank(row.get("Daily Digest"))
                and (row["Ticker"] in symbols or retryable(row.get("Daily Digest AI Status"))
                     or not blank(row.get("News Title"))))]
    if not selected:
        return {"status": "NO_MISSING_DIGESTS", "new_digests": 0,
                "eligible": 0, "retried_existing": 0}
    disabled = os.getenv("SCREENER_SKIP_GEMINI", "").lower() in {"1", "true", "yes"}
    if not key or disabled:
        return {"status": "SKIPPED_BY_REQUEST" if disabled else "GEMINI_API_KEY_MISSING", "new_digests": 0,
                "eligible": len(selected), "retried_existing": sum(
                    row["Ticker"] not in symbols for row in selected)}

    import pandas as pd
    from screener.news_digest import enrich_news_frame

    updates = {}
    api_calls = 0
    retry_count = 0
    batch_results = []
    # Five ticker requests keep each request below the former four-batch ceiling.
    for start in range(0, len(selected), 5):
        batch = selected[start:start + 5]
        pending = batch
        batch_statuses = {}
        for attempt in range(2):
            if not pending:
                break
            enhanced = enrich_news_frame(pd.DataFrame(pending), gemini_key=key,
                                         now=timestamp(cutoff))
            api_calls += 1
            retry = []
            for row in enhanced.to_dict("records"):
                symbol = str(row.get("Ticker") or "").strip().upper()
                status = str(row.get("Daily Digest AI Status") or "")
                updates[symbol] = {name: row.get(name, "") for name in
                                   ("Daily Digest AI Status", "News Evidence JSON")}
                if not blank(row.get("Daily Digest")):
                    updates[symbol]["Daily Digest"] = row["Daily Digest"]
                batch_statuses[symbol] = status
                if (attempt == 0 and blank(row.get("Daily Digest"))
                        and status.startswith("GEMINI_ERROR_")):
                    retry.append(next(item for item in batch if item["Ticker"] == symbol))
            if retry:
                retry_count += len(retry)
                pending = retry
            else:
                pending = []
        batch_results.append({"tickers": len(batch), "statuses": batch_statuses})

    # Update only digest fields; preserve every unrelated original value/string.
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
                row["Populated Field Count"] = sum(
                    not blank(value) for field, value in row.items()
                    if field != "Populated Field Count")
        with file.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(data)

    final_rows = read_csv(stage / "extended_chatgpt_reviewed.csv")[1]
    success = sum(not blank(updates.get(row["Ticker"], {}).get("Daily Digest"))
                  for row in selected)
    status_counts = {}
    for row in selected:
        status = str(updates.get(row["Ticker"], {}).get("Daily Digest AI Status") or "")
        status_counts[status] = status_counts.get(status, 0) + 1
    existing = sum(row["Ticker"] not in symbols for row in selected)
    return {"status": "ATTEMPTED", "eligible": len(selected),
            "retried_existing": existing, "new_digests": success,
            "batch_invocations": api_calls, "retried_after_error": retry_count,
            "updated_tickers": list(updates),
            "statuses": status_counts, "batches": batch_results}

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
                      digest_enricher=gemini_followup, continue_on_rejected=True)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
