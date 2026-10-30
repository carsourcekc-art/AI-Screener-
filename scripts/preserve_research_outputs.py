"""Preserve a run's actual partial CSV and news receipts without new collection."""
import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def preserve(root, run_id):
    root = Path(root)
    if not re.fullmatch(r"[0-9]{1,20}", run_id):
        raise ValueError("Expected the exact GitHub run ID")
    outputs = [p for p in (root / "outputs/research").glob("*/" + run_id) if p.is_dir()]
    if len(outputs) > 1:
        raise ValueError("Run ID appears under more than one saved session")
    if not outputs:
        return {"status": "NO_SOURCE_OUTPUT_YET", "run_id": run_id}
    output = outputs[0]
    health_path = output / "health.json"
    health = json.loads(health_path.read_text()) if health_path.exists() else {}
    started = datetime.fromisoformat(health["started_utc"]).timestamp() if health.get("started_utc") else 0
    archived = []
    for name in ("keyed_news_discovery_partial.json", "keyed_news_discovery_report.json",
                 "keyless_news_report.json", "news_stage_progress.json"):
        path = root / ".cache/compact" / name
        if path.is_file() and path.stat().st_mtime >= started:
            shutil.copy2(path, output / name)
            archived.append(name)
    for name in ("rolling_news_v1.json", "news_api_usage.json"):
        path = root / "state" / name
        if path.is_file():
            shutil.copy2(path, output / name)
            archived.append(name)
    export_error = None
    checkpoint = output / "source_checkpoint.csv"
    if not (output / "screener.csv").exists() and checkpoint.is_file():
        try:
            import pandas as pd
            from screener.compact import export_frame
            from screener.research import atomic_frame
            reference = json.loads((root / "docs/reference/research_export_schema.json").read_text())
            atomic_frame(output / "partial_screener.csv",
                         export_frame(pd.read_csv(checkpoint, low_memory=False), reference))
        except (ImportError, OSError, ValueError, KeyError) as exc:
            export_error = type(exc).__name__
    csv_path = next((output / name for name in
                     ("screener.csv", "partial_screener.csv", "source_checkpoint.csv", "selected_basic.csv")
                     if (output / name).is_file()), None)
    receipt = {"run_id": run_id, "archived_news_files": archived,
               "cutoff": health.get("cutoff"), "deliver_before_gpt_research": True,
               "publication_status": "AWAITING_GITHUB_SAVE_AND_READBACK"}
    if export_error:
        receipt["checkpoint_export_error"] = export_error
    previous = output / "source_delivery.json"
    if previous.exists():
        receipt = {**json.loads(previous.read_text()), **receipt}
    if csv_path is not None:
        with csv_path.open(newline="", encoding="utf-8-sig") as handle:
            rows = sum(1 for _ in csv.DictReader(handle))
        receipt.update(csv=csv_path.name, rows=rows,
                       kind="source" if csv_path.name == "screener.csv" else "partial_source",
                       sha256=hashlib.sha256(csv_path.read_bytes()).hexdigest())
    else:
        receipt.update(kind="no_csv", csv=None, rows=0)
    temporary = previous.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(receipt, indent=2) + "\n")
    temporary.replace(previous)
    # This file joins the immutable manifest only if one was already finalized.
    manifest_path = output / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        for path in output.iterdir():
            if path.is_file() and path.name not in {"manifest.json", "gemini_request_usage.json"}:
                manifest[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    print(json.dumps(preserve(ROOT, args.run_id)))
