from datetime import datetime
import importlib.util
import json
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

import pytest

SPEC = importlib.util.spec_from_file_location("scheduled_dispatch", Path(__file__).resolve().parents[1] / "scripts/scheduled_dispatch.py")
dispatcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dispatcher)
ET = ZoneInfo("America/New_York")


def at(hour, minute, month=10, day=8):
    return datetime(2026, month, day, hour, minute, tzinfo=ET)


def records(root):
    return [json.loads(path.read_text()) for path in (root / "outputs/run_health").glob("*/*.json")]


@pytest.mark.parametrize("hour,minute,expected", [(9,39,None), (9,40,"morning"), (9,55,"morning"), (10,15,"morning"), (10,16,None), (17,14,None), (17,15,"evening"), (18,15,"evening"), (18,16,None)])
def test_existing_windows_are_unchanged(hour, minute, expected):
    assert dispatcher.scheduled_kind(at(hour, minute)) == expected


def test_gate_skips_late_morning_and_records_actual_time(tmp_path, monkeypatch):
    output = tmp_path / "github-output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("SCREENER_SCHEDULE", "55 13,14 * * 1-5")
    assert not dispatcher.gate("auto", at(16,22), tmp_path)
    assert output.read_text() == "eligible=false\n"
    record = records(tmp_path)[0]
    assert record["status"] == "outside_window"
    assert "16:22" in record["started_at_et"]
    assert record["scheduled_cron"] == "55 13,14 * * 1-5"


def test_explicit_morning_cannot_force_afternoon(tmp_path, monkeypatch):
    monkeypatch.setattr(dispatcher, "run", lambda *args: pytest.fail("must not collect outside morning window"))
    assert dispatcher.dispatch("morning", at(13,0), tmp_path)["status"] == "outside_window"


@pytest.mark.parametrize("mode,hour,kind,date", [("auto",9,"morning","2026-10-08"), ("auto",17,"evening","2026-10-08"), ("evening",13,"evening","2026-10-07")])
def test_collection_verifies_expected_output_and_preserves_bootstrap(tmp_path, monkeypatch, mode, hour, kind, date):
    calls = []
    def fake_run(script, *args):
        calls.append((script, *args))
        if script.startswith("run_"):
            target = tmp_path / f"data/snapshots/{kind}/{date}_{kind}_full.csv"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("Ticker,Price\nTEST,1\n")
    monkeypatch.setattr(dispatcher, "run", fake_run)
    result = dispatcher.dispatch(mode, at(hour,55 if hour == 9 else 30), tmp_path)
    assert result["status"] == "collected"
    assert result["session_date"] == date
    assert calls[-1] == (f"run_{kind}.py", *(["--force"] if mode == "evening" else []))
    assert records(tmp_path)[0]["status"] == "collected"


def test_existing_snapshot_still_recovers_frozen_pick_processing(tmp_path, monkeypatch):
    target = tmp_path / "data/snapshots/morning/2026-10-08_morning_full.csv"
    target.parent.mkdir(parents=True)
    target.write_text("Ticker,Price\nTEST,1\n")
    calls = []
    monkeypatch.setattr(dispatcher, "run", lambda *args: calls.append(args))
    assert dispatcher.dispatch("auto", at(9,55), tmp_path)["status"] == "existing"
    assert calls == [("run_morning.py",)]
    assert target.read_text() == "Ticker,Price\nTEST,1\n"


def test_child_success_without_snapshot_is_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(dispatcher, "run", lambda *args: None)
    with pytest.raises(RuntimeError, match="Snapshot was not produced"):
        dispatcher.dispatch("auto", at(9,55), tmp_path)
    assert records(tmp_path)[0]["status"] == "failed"


def test_child_failure_saved_and_propagated(tmp_path, monkeypatch):
    def fail(*args):
        raise subprocess.CalledProcessError(1, ["run_morning.py"])
    monkeypatch.setattr(dispatcher, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        dispatcher.dispatch("auto", at(9,55), tmp_path)
    assert records(tmp_path)[0]["error_type"] == "CalledProcessError"


def test_market_holiday_skips_without_collecting(tmp_path, monkeypatch):
    monkeypatch.setattr(dispatcher, "run", lambda *args: pytest.fail("holiday must not collect"))
    result = dispatcher.dispatch("auto", at(9,55,month=12,day=25), tmp_path)
    assert result["status"] == "non_trading_day"


def test_timeout_finalizer_does_not_change_success_or_other_run(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_RUN_ID", "123")
    record = dispatcher.base_record("auto", at(9,55))
    record["status"] = "started"
    dispatcher.health_record(record, tmp_path)
    second = dispatcher.base_record("auto", at(10,5))
    second["status"] = "collected"
    dispatcher.health_record(second, tmp_path)
    third = dispatcher.base_record("auto", at(10,15))
    third.update(status="started", workflow_run_id="different")
    dispatcher.health_record(third, tmp_path)
    dispatcher.finalize_failure(tmp_path)
    assert sorted(record["status"] for record in records(tmp_path)) == ["collected", "failed", "started"]
    assert next(record for record in records(tmp_path) if record["status"] == "failed")["error_type"] == "InterruptedRun"


@pytest.mark.parametrize("date_text,utc_text", [("2026-10-08T09:55:00-04:00", "2026-10-08T13:55:00+00:00"), ("2026-12-08T09:55:00-05:00", "2026-12-08T14:55:00+00:00")])
def test_dst_and_standard_time_inputs_agree(date_text, utc_text):
    assert dispatcher.scheduled_kind(datetime.fromisoformat(date_text)) == dispatcher.scheduled_kind(datetime.fromisoformat(utc_text)) == "morning"


def test_cli_expired_window_returns_non_publishable_exit(monkeypatch):
    monkeypatch.setattr("sys.argv", ["scheduled_dispatch.py", "--mode", "auto"])
    monkeypatch.setattr(dispatcher, "dispatch", lambda *args: {"status": "outside_window"})
    with pytest.raises(SystemExit) as result:
        dispatcher.main()
    assert result.value.code == 78
