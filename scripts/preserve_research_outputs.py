"""Preserve a run's actual partial CSV and news receipts without new collection."""
import argparse
import csv
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from screener.compact import atomic_json, finish_stage_report
from screener.run_metrics import save_run_summary
from screener.source_cache import source_cache_paths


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
    fresh = health.get('source_cache', {}).get('mode') == 'FRESH_SOURCES'
    cache, news_ledger, usage_ledger = source_cache_paths(root, run_id, fresh)
    finish_stage_report(output / "stage_timings.json", status="INTERRUPTED")
    started = datetime.fromisoformat(health["started_utc"]).timestamp() if health.get("started_utc") else 0
    archived = []
    for name in ("keyed_news_discovery_partial.json", "keyed_news_discovery_report.json",
                 "keyless_news_report.json", "news_stage_progress.json"):
        path = cache / name
        if path.is_file() and path.stat().st_mtime >= started:
            shutil.copy2(path, output / name)
            archived.append(name)
    for name, path in (("rolling_news_v1.json", news_ledger),
                       ("news_api_usage.json", usage_ledger)):
        if path.is_file():
            shutil.copy2(path, output / name)
            archived.append(name)
    export_error = None
    retained = None
    checkpoint = output / "source_checkpoint.csv"
    if not (output / "screener.csv").exists() and any((output / name).is_file()
            for name in ("selected_basic.csv", "source_checkpoint.csv")):
        try:
            import pandas as pd
            from screener.compact import export_frame
            from screener.research import atomic_frame, merge_useful
            from screener.news_history import rebucket_news_frame
            from screener.digest_runtime import RECEIPT, overlay_digest_fields
            reference = json.loads((root / "docs/reference/research_export_schema.json").read_text())
            retained = pd.DataFrame()
            # Keep every selected stock even if the collector only finished a
            # subset. Later completed values override earlier checkpoints.
            sources = [output / "selected_basic.csv",
                       output / "financial_apis/priority_checkpoint.csv", checkpoint,
                       root / ".cache/research_run" / run_id / "results/compact_extended.csv"]
            for source in sources:
                if source.is_file():
                    retained = merge_useful(retained, pd.read_csv(source, low_memory=False))
            enhanced_path = root / ".cache/research_run" / run_id / "results/enhanced.csv"
            enhanced = pd.read_csv(enhanced_path, low_memory=False) if enhanced_path.is_file() else None
            if enhanced is not None:
                retained = merge_useful(retained, enhanced)
            if health.get("cutoff"):
                cutoff = datetime.fromisoformat(health["cutoff"])
                retained = rebucket_news_frame(retained, cutoff)
                if enhanced is not None and (output / RECEIPT).is_file():
                    retained = overlay_digest_fields(retained, enhanced, cutoff)
            atomic_frame(output / "partial_screener.csv",
                         export_frame(retained, reference))
            selected_path = output / "selected_basic.csv"
            selected_count = len(pd.read_csv(selected_path)) if selected_path.exists() else None
            quality = {"run_id": run_id, "status": "PARTIAL", "rows": len(retained),
                       "selected_rows": selected_count,
                       "quote_field_counts": {name: int(pd.to_numeric(retained.get(name,
                           pd.Series(dtype=float)), errors="coerce").notna().sum())
                           for name in ("Price", "Volume", "Open", "High", "Low", "Prev Close", "Change")},
                       "note": "Recovered from saved inputs after source finishing failed; no new collection."}
            (output / "source_quality.json").write_text(json.dumps(quality, indent=2) + "\n")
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
        # One stable artifact filename works for final and partial results.
        download = output / "download/screener.csv"
        download.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(csv_path, download)
        receipt["download_csv"] = "download/screener.csv"
        receipt["collection_complete"] = health.get("collector_completed") is True
        # Format from raw values only. Legacy screener.csv is already scaled.
        raw_path = output / "extended.csv"
        try:
            import pandas as pd
            from screener.finviz_export import write_finviz_exports
            # A final immutable display has already been hashed by collection.
            # Copy those exact bytes rather than reformatting a pandas CSV
            # round trip, which can change raw detail dtypes or precision.
            display_names = ("finviz.csv", "screener_details.csv")
            saved_displays = receipt.get("display_exports", {})
            have_verified_displays = all(
                (output / name).is_file()
                and saved_displays.get(name, {}).get("rows") == rows
                and hashlib.sha256((output / name).read_bytes()).hexdigest()
                    == saved_displays.get(name, {}).get("sha256")
                for name in display_names)
            raw = None if have_verified_displays else (
                pd.read_csv(raw_path, low_memory=False) if raw_path.exists() else retained)
            if have_verified_displays or (raw is not None and len(raw) == rows):
                if not have_verified_displays:
                    write_finviz_exports(output, raw, immutable=csv_path.name == "screener.csv")
                receipt["primary_csv"] = "finviz.csv"
                receipt["details_csv"] = "screener_details.csv"
                receipt["display_exports"] = {
                    name: {"sha256": hashlib.sha256((output / name).read_bytes()).hexdigest(),
                           "rows": rows}
                    for name in display_names}
                for name in receipt["display_exports"]:
                    shutil.copy2(output / name, output / "download" / name)
                receipt["primary_download_csv"] = "download/finviz.csv"
        except (ImportError, OSError, ValueError, KeyError) as exc:
            receipt["display_export_error"] = type(exc).__name__
    else:
        receipt.update(kind="no_csv", csv=None, rows=0)
    temporary = previous.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(receipt, indent=2) + "\n")
    temporary.replace(previous)
    save_run_summary(output, health)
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
    receipt = preserve(ROOT, args.run_id)
    if receipt.get("download_csv") and os.environ.get("GITHUB_OUTPUT"):
        output = next((ROOT / "outputs/research").glob("*/" + args.run_id))
        with open(os.environ["GITHUB_OUTPUT"], "a") as handle:
            handle.write("csv_path=" + str((output / receipt.get("primary_download_csv", receipt["download_csv"])).relative_to(ROOT)) + "\n")
    print(json.dumps(receipt))
