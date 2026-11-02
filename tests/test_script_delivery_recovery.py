"""Exercise the direct script layout used by Actions, without repo-root imports."""
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("finished", [False, True])
def test_direct_preserver_keeps_selected_rows_and_emits_download(tmp_path, finished):
    fixture = tmp_path / "checkout"
    (fixture / "scripts").mkdir(parents=True)
    shutil.copy2(ROOT / "scripts/preserve_research_outputs.py", fixture / "scripts")
    # setuptools installs src packages, not the repository's collectors folder.
    shutil.copytree(ROOT / "src", fixture / "src", ignore=shutil.ignore_patterns("__pycache__"))
    reference = fixture / "docs/reference"
    reference.mkdir(parents=True)
    shutil.copy2(ROOT / "docs/reference/research_export_schema.json", reference)
    output = fixture / "outputs/research/2026-10-30/123"
    output.mkdir(parents=True)
    selected = pd.DataFrame({"Ticker": [f"T{i}" for i in range(25)], "Price": 3.0,
                             "Company": [f"Company {i}" for i in range(25)]})
    selected.to_csv(output / "selected_basic.csv", index=False)
    checkpoint = selected.iloc[:24].copy()
    checkpoint["Price"] = 4.0
    checkpoint.to_csv(output / "source_checkpoint.csv", index=False)
    final = fixture / ".cache/research_run/123/results"
    final.mkdir(parents=True)
    checkpoint["Price"] = 5.0
    checkpoint.to_csv(final / "compact_extended.csv", index=False)
    (output / "health.json").write_text(json.dumps({"cutoff": "2026-10-30T23:59:59-04:00",
                                                   "collector_completed": finished}))
    if finished:
        selected.to_csv(output / "screener.csv", index=False)
    github_output = tmp_path / "github-output"
    env = dict(os.environ, GITHUB_OUTPUT=str(github_output))
    env["PYTHONPATH"] = str(Path(pd.__file__).resolve().parents[1])
    command = [sys.executable, str(fixture / "scripts/preserve_research_outputs.py"), "--run-id", "123"]
    process = subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, text=True, check=True)
    receipt = json.loads(process.stdout)
    assert "checkpoint_export_error" not in receipt
    assert receipt["rows"] == 25
    assert receipt["kind"] == ("source" if finished else "partial_source")
    data = (output / receipt["csv"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == receipt["sha256"]
    assert (output / "download/screener.csv").read_bytes() == data
    expected_download = "screener.csv" if finished else "finviz.csv"
    assert github_output.read_text().strip() == "csv_path=outputs/research/2026-10-30/123/download/" + expected_download
    if not finished:
        display = pd.read_csv(output / "finviz.csv")
        assert len(display.columns) == 85 and len(display) == 25
        assert display.loc[0, "Price"] == 5.0
        assert (output / "download/screener_details.csv").read_bytes() == (output / "screener_details.csv").read_bytes()
    with (output / receipt["csv"]).open(newline="") as handle:
        rows = {row["Ticker"]: row for row in csv.DictReader(handle)}
    assert len(rows) == 25 and float(rows["T24"]["Price"]) == 3.0
    assert float(rows["T0"]["Price"]) == (3.0 if finished else 5.0)
    if not finished:
        assert json.loads((output / "source_quality.json").read_text())["status"] == "PARTIAL"


def test_installed_news_checks_have_no_collector_dependency(tmp_path):
    shutil.copytree(ROOT / "src/screener", tmp_path / "screener",
                    ignore=shutil.ignore_patterns("__pycache__"))
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(tmp_path), str(Path(pd.__file__).resolve().parents[1])])
    probe = '''
import pandas as pd
from datetime import datetime, timezone
from screener.news_history import rebucket_news_frame
frame = pd.DataFrame([{"Ticker":"ACRE", "Company":"Ares Commercial Real Estate",
 "News Title":"Franklin BSP reports earnings", "News URL":"https://example.com/story",
 "News Published At":"2026-10-29T12:00:00Z"}])
assert pd.isna(rebucket_news_frame(frame, datetime(2026,10,30,tzinfo=timezone.utc)).iloc[0]["News Title"])
'''
    subprocess.run([sys.executable, "-c", probe], cwd=tmp_path, env=env,
                   capture_output=True, text=True, check=True)


def test_preserver_copies_verified_final_display_bytes_without_reformatting(tmp_path, monkeypatch):
    import importlib.util
    import screener.finviz_export as formatter
    spec = importlib.util.spec_from_file_location("preserve_display_test", ROOT / "scripts/preserve_research_outputs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    output = tmp_path / "outputs/research/2026-10-30/123"
    output.mkdir(parents=True)
    pd.DataFrame([{"Ticker": "ABC", "Price": 3.123456789, "Raw Value": "00017"}]).to_csv(
        output / "extended.csv", index=False)
    source = b"Ticker,Price\nABC,3.123456789\n"
    (output / "screener.csv").write_bytes(source)
    (output / "health.json").write_text(json.dumps({"collector_completed": True}))
    display = b"Ticker,Price\nABC,3.12\n"
    details = b"Ticker,Raw Value\nABC,00017\n"
    metadata = {}
    for name, data in (("finviz.csv", display), ("screener_details.csv", details)):
        (output / name).write_bytes(data)
        metadata[name] = {"rows": 1, "sha256": hashlib.sha256(data).hexdigest()}
    (output / "source_delivery.json").write_text(json.dumps({
        "run_id": "123", "csv": "screener.csv", "rows": 1,
        "sha256": hashlib.sha256(source).hexdigest(), "primary_csv": "finviz.csv",
        "details_csv": "screener_details.csv", "display_exports": metadata}))
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Verified immutable display must not be regenerated")
    monkeypatch.setattr(formatter, "write_finviz_exports", forbidden)
    receipt = module.preserve(tmp_path, "123")
    assert "display_export_error" not in receipt
    assert receipt["primary_download_csv"] == "download/finviz.csv"
    assert (output / "download/finviz.csv").read_bytes() == display
    assert (output / "download/screener_details.csv").read_bytes() == details
