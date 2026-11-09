"""Compare selected screener fields with a pinned Finviz reference.

This tool is intentionally offline. It reads saved CSVs only and never calls
provider APIs. Additional source result CSVs can be added to the config so the
same tickers and Finviz values are used for every comparison.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[1]
FIELDS = {
    "Revenue Surprise": ("Revenue Surprise", "Revenue Surprise", "percent_points"),
    "EPS Next Q": ("EPS Next Q", "EPS Next Q", "USD_per_share"),
    "EPS Surprise": ("EPS Surprise", "EPS Surprise", "percent_points"),
    "Analyst Recom": ("Analyst Recom", "Analyst Recom", "rating_1_to_5"),
    "EPS Growth This Year": ("EPS Growth This Year", "EPS Growth This Year", "percent_points"),
    "EPS Growth Quarter": ("EPS Growth Quarter Over Quarter", "EPS Growth Quarter Over Quarter", "percent_points"),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "Ticker" not in reader.fieldnames:
            raise ValueError(f"{path}: CSV must include a Ticker column")
        rows = list(reader)
    tickers = [str(row.get("Ticker", "")).strip().upper() for row in rows]
    if any(not ticker for ticker in tickers):
        raise ValueError(f"{path}: blank ticker")
    if len(set(tickers)) != len(tickers):
        raise ValueError(f"{path}: duplicate ticker")
    for ticker, row in zip(tickers, rows):
        row["Ticker"] = ticker
    return rows


def number(value: object) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.upper() in {"NA", "N/A", "NAN", "NONE", "NULL", "-"}:
        return None
    text = text.replace(",", "").replace("$", "")
    if text.endswith("%"):
        text = text[:-1].strip()
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def load_config(path: Path) -> dict:
    config = json.loads(path.read_text(encoding="utf-8"))
    if config.get("version") != 1:
        raise ValueError("config version must be 1")
    tickers = config.get("tickers")
    if not isinstance(tickers, list) or not 1 <= len(tickers) <= 10:
        raise ValueError("config must pin between 1 and 10 tickers")
    tickers = [str(t).strip().upper() for t in tickers]
    if len(set(tickers)) != len(tickers) or any(not re.fullmatch(r"[A-Z0-9.\-]{1,15}", t) for t in tickers):
        raise ValueError("config tickers must be unique ticker symbols")
    fields = config.get("fields")
    if not isinstance(fields, list) or not fields or set(fields) - set(FIELDS):
        raise ValueError("config fields must be selected from the six supported fields")
    config["tickers"] = tickers
    return config


def compare(config_path: Path) -> tuple[list[dict], dict]:
    config_path = config_path.resolve()
    config = load_config(config_path)
    base = config_path.parents[2]
    ref_path = (base / config["reference_csv"]).resolve()
    if base not in ref_path.parents:
        raise ValueError("reference_csv must stay inside the repository")
    reference = {row["Ticker"]: row for row in read_rows(ref_path)}
    if config.get("reference_sha256") and sha256(ref_path) != config["reference_sha256"]:
        raise ValueError("Finviz reference hash does not match the pinned config")

    candidates = []
    for source in config.get("candidate_sources", []):
        name, raw_path = source.get("name"), source.get("csv")
        if not isinstance(name, str) or not name.strip() or not isinstance(raw_path, str):
            raise ValueError("each candidate source needs a name and CSV path")
        path = (base / raw_path).resolve()
        if base not in path.parents:
            raise ValueError("candidate CSV must stay inside the repository")
        rows = {row["Ticker"]: row for row in read_rows(path)}
        candidates.append((name.strip(), path, rows))

    results = []
    summaries = {}
    for field in config["fields"]:
        reference_column, candidate_column, unit = FIELDS[field]
        for name, path, values in candidates:
            attempted = filled = matched = 0
            source_gaps = []
            for ticker in config["tickers"]:
                ref_value = number(reference.get(ticker, {}).get(reference_column))
                candidate_value = number(values.get(ticker, {}).get(candidate_column))
                if candidate_value is not None:
                    attempted += 1
                if ref_value is None or candidate_value is None:
                    status = "REFERENCE_MISSING" if ref_value is None else "CANDIDATE_MISSING"
                    gap = None
                else:
                    filled += 1
                    gap = candidate_value - ref_value
                    source_gaps.append(abs(gap))
                    tolerance = 0.0051
                    matched += int(abs(gap) < tolerance)
                    status = "MATCH" if abs(gap) < tolerance else "DIFFERS"
                results.append({
                    "ticker": ticker, "field": field, "source": name,
                    "unit": unit,
                    "finviz_value": "" if ref_value is None else ref_value,
                    "candidate_value": "" if candidate_value is None else candidate_value,
                    "difference_candidate_minus_finviz": "" if gap is None else gap,
                    "status": status,
                })
            summaries.setdefault(field, {})[name] = {
                "reference_values": sum(number(reference.get(t, {}).get(reference_column)) is not None for t in config["tickers"]),
                "candidate_values": attempted,
                "paired_values": filled,
                "display_matches": matched,
                "display_match_rate": round(matched / filled, 4) if filled else None,
                "mean_absolute_gap": round(sum(source_gaps) / len(source_gaps), 6) if source_gaps else None,
                "max_absolute_gap": round(max(source_gaps), 6) if source_gaps else None,
            }

    summary = {
        "test_id": config["test_id"],
        "cutoff": config["cutoff"],
        "tickers": config["tickers"],
        "fields": config["fields"],
        "reference_file": config["reference_csv"],
        "reference_sha256": sha256(ref_path),
        "candidate_sources": [{"name": n, "csv": str(p.relative_to(base)), "sha256": sha256(p)} for n, p, _ in candidates],
        "api_calls": 0,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "results": summaries,
    }
    return results, summary


def write_outputs(config_path: Path, results: list[dict], summary: dict) -> Path:
    config = load_config(config_path)
    base = config_path.resolve().parents[2]
    out = (base / config["output_directory"]).resolve()
    if base not in out.parents:
        raise ValueError("output_directory must stay inside the repository")
    out.mkdir(parents=True, exist_ok=True)
    fields = ["ticker", "field", "source", "unit", "finviz_value", "candidate_value",
              "difference_candidate_minus_finviz", "status"]
    with (out / "results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = [f"# Financial field comparison: {summary['test_id']}", "",
             f"Cutoff: {summary['cutoff']}", f"Tickers: {', '.join(summary['tickers'])}",
             "", "This comparison used saved CSVs only. API calls: 0.", "",
             "| Field | Source | Paired | Display matches | Mean gap | Worst gap |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for field, sources in summary["results"].items():
        for source, values in sources.items():
            lines.append(f"| {field} | {source} | {values['paired_values']} | {values['display_matches']} | {values['mean_absolute_gap']} | {values['max_absolute_gap']} |")
    (out / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/field_lab/financial_six_template.json")
    args = parser.parse_args(argv)
    config_path = (ROOT / args.config).resolve()
    try:
        results, summary = compare(config_path)
        out = write_outputs(config_path, results, summary)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Financial field comparison failed: {exc}", file=sys.stderr)
        return 2
    print(f"Saved CSV comparison to {out}")
    print("No API calls were made.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
