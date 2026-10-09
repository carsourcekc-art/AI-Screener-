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


@pytest.mark.parametrize("hour,minute,expected", [(0,0,None), (9,39,None), (9,40,"morning"), (9,55,"morning"), (10,15,"morning"), (10,16,None), (16,59,None), (17,14,None), (17,15,"evening"), (18,15,"evening"), (18,16,"evening"), (23,59,"evening")])
def test_morning_window_and_same_date_evening_expiry(hour, minute, expected):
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
    freeze_clock(monkeypatch, at(hour,55 if hour == 9 else 30))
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


def freeze_clock(monkeypatch, value):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return value.astimezone(tz) if tz else value.replace(tzinfo=None)
    monkeypatch.setattr(dispatcher, "datetime", Clock)


@pytest.mark.parametrize("cron,hour,minute", [
    ("55 13,14 * * 1-5", 21, 17),
    ("5,15 14,15 * * 1-5", 17, 30),
    ("30,40,50 21,22 * * 1-5", 9, 55),
    ("0,10 22,23 * * 1-5", 0, 0),
    ("unknown schedule", 21, 17),
])
def test_cron_intent_cannot_change_with_delay(tmp_path, monkeypatch, cron, hour, minute):
    monkeypatch.setenv("SCREENER_SCHEDULE", cron)
    monkeypatch.setattr(dispatcher, "run", lambda *args: pytest.fail("expired or mismatched cron must not collect"))
    assert not dispatcher.gate("auto", at(hour, minute), tmp_path)
    assert dispatcher.dispatch("auto", at(hour, minute), tmp_path)["status"] == "outside_window"


@pytest.mark.parametrize("timestamp,date", [
    ("2026-10-09T01:17:00+00:00", "2026-10-08"),
    ("2026-12-09T02:31:00+00:00", "2026-12-08"),
])
def test_delayed_evening_collects_same_et_session_with_actual_time(tmp_path, monkeypatch, timestamp, date):
    now = datetime.fromisoformat(timestamp)
    freeze_clock(monkeypatch, now)
    monkeypatch.setenv("SCREENER_SCHEDULE", "30,40,50 21,22 * * 1-5")
    calls = []
    target = tmp_path / f"data/snapshots/evening/{date}_evening_full.csv"
    def fake_run(script, *args):
        calls.append((script, *args))
        if script == "run_evening.py":
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("Ticker,Snapshot Timestamp ET\nTEST," + now.astimezone(ET).isoformat() + "\n")
    monkeypatch.setattr(dispatcher, "run", fake_run)
    assert dispatcher.gate("auto", now, tmp_path)
    result = dispatcher.dispatch("auto", now, tmp_path)
    assert result["status"] == "collected"
    assert result["session_date"] == date
    assert result["started_at_et"] == now.astimezone(ET).isoformat()
    assert result["collection_timing"] == "delayed_evening_actual_capture"
    assert calls == [("score_due.py",), ("run_evening.py", "--force")]
    assert now.astimezone(ET).isoformat() in target.read_text()


def test_delayed_evening_existing_snapshot_stays_immutable(tmp_path, monkeypatch):
    now = at(21, 17)
    freeze_clock(monkeypatch, now)
    target = tmp_path / "data/snapshots/evening/2026-10-08_evening_full.csv"
    target.parent.mkdir(parents=True)
    content = "Ticker,Price\nTEST,1\n"
    target.write_text(content)
    calls = []
    monkeypatch.setattr(dispatcher, "run", lambda *args: calls.append(args))
    result = dispatcher.dispatch("auto", now, tmp_path)
    assert result["status"] == "existing"
    assert calls == [("score_due.py",), ("run_evening.py", "--force")]
    assert target.read_text() == content


@pytest.mark.parametrize("month,day", [(10,10), (12,25)])
def test_delayed_evening_weekend_or_holiday_never_uses_prior_session(tmp_path, monkeypatch, month, day):
    monkeypatch.setattr(dispatcher, "run", lambda *args: pytest.fail("non-session must not collect"))
    assert dispatcher.dispatch("auto", at(21,17,month=month,day=day), tmp_path)["status"] == "non_trading_day"


def test_evening_rejects_a_latest_completed_session_from_prior_day(tmp_path, monkeypatch):
    import pandas as pd
    from screener import calendar
    monkeypatch.setattr(calendar, "latest_completed_session", lambda *args: pd.Timestamp("2026-10-07"))
    monkeypatch.setattr(dispatcher, "run", lambda *args: pytest.fail("prior date must not collect"))
    assert dispatcher.dispatch("auto", at(21,17), tmp_path)["status"] == "outside_window"


def test_delayed_evening_expires_if_scoring_crosses_midnight(tmp_path, monkeypatch):
    freeze_clock(monkeypatch, at(0,0,day=9))
    calls = []
    monkeypatch.setattr(dispatcher, "run", lambda *args: calls.append(args))
    result = dispatcher.dispatch("auto", at(23,59), tmp_path)
    assert result["status"] == "outside_window"
    assert calls == [("score_due.py",)]


def test_on_time_evening_crossing_normal_window_uses_validated_delay(tmp_path, monkeypatch):
    freeze_clock(monkeypatch, at(18,16))
    calls = []
    target = tmp_path / "data/snapshots/evening/2026-10-08_evening_full.csv"
    target.parent.mkdir(parents=True)
    target.write_text("Ticker,Price\nTEST,1\n")
    monkeypatch.setattr(dispatcher, "run", lambda *args: calls.append(args))
    result = dispatcher.dispatch("auto", at(18,15), tmp_path)
    assert result["status"] == "existing"
    assert result["collection_timing"] == "delayed_evening_actual_capture"
    assert calls == [("score_due.py",), ("run_evening.py", "--force")]
