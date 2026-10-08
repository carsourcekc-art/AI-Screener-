import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from field_coverage import write_coverage


def save(root, rows, columns):
    path = root / "data/snapshots/morning/2026-10-08_morning_full.csv"
    path.parent.mkdir(parents=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_actual_csv_zero_is_populated_but_invalid_numbers_are_not(tmp_path):
    fields = ["Insider Buy Count 180D", "Maximum Drawdown (20D)"]
    values = ["0", "1.5", "", "NaN", "inf", "-inf", "unknown", "None"]
    path = save(tmp_path, [dict(zip(fields, [value, value])) for value in values], fields)
    report = json.loads(write_coverage(path, tmp_path, "morning", "2026-10-08", "123", False).read_text())
    assert report["rows"] == 8
    assert report["fields"][fields[0]]["populated"] == 2
    assert report["fields"][fields[1]]["missing_or_invalid"] == 6
    assert not report["fields"]["ATR %"]["column_present"]
    assert "ATR %" in report["missing_columns"]
    assert report["data_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert report["status"] == "DESCRIPTIVE_COVERAGE_ONLY"
    assert report["accuracy_accepted"] is False


def test_status_counts_and_reused_morning_are_explicit(tmp_path):
    fields = ["News Status", "Daily Digest AI Status", "Insider Activity Flag", "Snapshot Timestamp ET"]
    rows = [dict(zip(fields, values)) for values in [("FOUND", "OK", "Verified", "2026-10-08T09:55:00-04:00"), ("SOURCE_UNAVAILABLE", "SKIPPED", "Not Verified", "2026-10-08T09:55:00-04:00"), ("", "NaN", "", "")]]
    path = save(tmp_path, rows, fields)
    target = write_coverage(path, tmp_path, "morning", "2026-10-08", "456", True)
    report = json.loads(target.read_text())
    assert target == tmp_path / "outputs/field_coverage/morning/2026-10-08/456.json"
    assert report["status_distributions"]["News Status"] == {"FOUND": 1, "MISSING": 1, "SOURCE_UNAVAILABLE": 1}
    assert report["status_distributions"]["Daily Digest AI Status"] == {"MISSING": 1, "OK": 1, "SKIPPED": 1}
    assert report["snapshot_reused"] and report["snapshot_state"] == "existing"
    assert report["snapshot_is_new"] is False
    assert "inherited" in report["limitation"]
    assert report["snapshot_timestamps_et"] == ["2026-10-08T09:55:00-04:00"]
    assert sum(len(report["groups"][group]) for group in ["insider_8", "news_4", "drawdowns_3"]) == 15


def test_header_only_snapshot_reports_zero_rows_and_missing_metadata(tmp_path):
    path = save(tmp_path, [], ["Ticker"])
    report = json.loads(write_coverage(path, tmp_path, "morning", "2026-10-08", "789", False).read_text())
    assert report["rows"] == 0
    assert report["fields"]["LT Debt/Equity Period End"]["populated"] == 0
    assert report["fields"]["LT Debt/Equity Period End"]["column_present"] is False


def test_duplicate_headers_do_not_produce_ambiguous_counts(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("News Status,News Status\nFOUND,FAILED\n")
    with pytest.raises(ValueError, match="Duplicate"):
        write_coverage(path, tmp_path, "morning", "2026-10-08", "1", False)


def test_report_failure_is_visible_without_invalidating_saved_snapshot(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("coverage_dispatch", SCRIPTS / "scheduled_dispatch.py")
    dispatcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dispatcher)
    snapshot = save(tmp_path, [{"Ticker": "TEST"}], ["Ticker"])
    monkeypatch.setattr(dispatcher, "run", lambda *args: None)
    def fail(*args):
        raise OSError("report path unavailable")
    monkeypatch.setattr("field_coverage.write_coverage", fail)
    result = dispatcher.dispatch("morning", dispatcher.datetime(2026, 10, 8, 9, 55, tzinfo=dispatcher.ET), tmp_path)
    assert result["status"] == "existing"
    assert result["coverage_status"] == "failed"
    assert result["coverage_error"] == "report path unavailable"
    assert snapshot.exists()
