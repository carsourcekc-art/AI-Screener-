"""Regression checks for the GitHub-only scheduler and delivery recovery."""
import ast
import contextlib
import datetime
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

DAILY = Path(__file__).resolve().parent
WORKFLOW = DAILY.parents[1] / ".github/workflows/tradingview_weekly.yml"
CENTRAL = ZoneInfo("America/Chicago")
DT = datetime.datetime

def trading_date(t):
    local = t.astimezone(CENTRAL)
    return local.date() - datetime.timedelta(days=local.hour < 6)

def schedule_script():
    source = WORKFLOW.read_text().split("- name: Check scheduled collection window", 1)[1]
    return textwrap.dedent(source.split("python - <<'PY'\n", 1)[1].split("\n          PY", 1)[0])

class ScheduleTest(unittest.TestCase):
    def run_slot(self, now, cron, expected, receipt="", created=None):
        import monthly
        current = DT.fromisoformat(now)
        class Frozen(DT):
            @classmethod
            def now(cls, tz=None):
                return current.astimezone(tz) if tz else current
        def github(args, **kwargs):
            if "/actions/runs/" in args[2]:
                return json.dumps({"created_at": created or now, "run_started_at": now})
            return receipt
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"output"
            with patch.object(datetime, "datetime", Frozen), patch.object(subprocess, "check_output", side_effect=github), patch.dict(os.environ, {"CRON": cron, "GITHUB_REPOSITORY": "example/archive", "GITHUB_RUN_ID": "1", "GITHUB_OUTPUT": str(out)}), contextlib.redirect_stdout(io.StringIO()):
                exec(compile(schedule_script(), "schedule", "exec"), {})
            result = dict(line.split("=", 1) for line in out.read_text().splitlines())
            self.assertEqual(result["mode"], expected)
            self.assertEqual(result["date"], trading_date(current).isoformat())

    def test_winter_primary_and_backup(self):
        self.run_slot("2026-12-25T02:24:00Z", "23 2 * * 2-6", "primary")
        self.run_slot("2026-12-25T03:48:00Z", "47 3 * * 2-6", "backup")

    def test_summer_slots(self):
        self.run_slot("2026-07-07T01:24:00Z", "23 1 * * 2-6", "primary")
        self.run_slot("2026-07-07T02:48:00Z", "47 2 * * 2-6", "backup")

    def test_observed_late_alternate_event(self):
        self.run_slot("2026-12-25T07:44:47Z", "23 1 * * 2-6", "backup", created="2026-12-25T07:44:17Z")

    def test_early_alternate_and_stale_event(self):
        self.run_slot("2026-12-25T01:24:00Z", "23 1 * * 2-6", "skip")
        self.run_slot("2026-12-25T07:44:47Z", "23 1 * * 2-6", "skip", created="2026-12-24T07:44:17Z")
        self.run_slot("2026-12-25T12:05:00Z", "23 1 * * 2-6", "skip")

    def test_already_saved_and_incomplete_delivery(self):
        body = "Current revision " + "a"*24 + "\n| 2026-12-24 | 1 |\nDrive verified revision " + "a"*64
        self.run_slot("2026-12-25T07:44:47Z", "23 1 * * 2-6", "skip", body)
        self.run_slot("2026-12-25T07:44:47Z", "23 1 * * 2-6", "backup", body.replace("Drive verified revision", "Pending"))
        self.run_slot("2026-12-25T07:44:47Z", "23 1 * * 2-6", "backup", body.replace("2026-12-24", "2026-12-23"))

class DeliveryTest(unittest.TestCase):
    def test_retry_same_bundle_and_only_mark_verified(self):
        import github_native as native
        generation = "a"*64
        with patch.object(native, "read_json", return_value={}), patch.object(native, "read_release", return_value={"body":"Google Drive publication not yet verified"}), patch.object(native, "file_hash", return_value=generation), patch("drive_oidc.publish", side_effect=[RuntimeError("temporary"), generation]) as send, patch.object(native, "gh") as gh, patch.object(native.time, "sleep"), contextlib.redirect_stdout(io.StringIO()):
            native.deliver("example/archive", DT(2026,12,1), Path("bundle"), "https://script.google.com/macros/s/test/exec", None)
            self.assertEqual(send.call_count, 2)
            self.assertEqual(send.call_args_list[0], send.call_args_list[1])
            self.assertIn("Drive verified revision "+generation, gh.call_args.args[-1])

    def test_no_receipt_after_failed_upload(self):
        import github_native as native
        with patch.object(native, "read_json", return_value={}), patch.object(native, "read_release", return_value={"body":"pending"}), patch.object(native, "file_hash", return_value="a"*64), patch("drive_oidc.publish", side_effect=RuntimeError("temporary")) as send, patch.object(native, "gh") as gh, patch.object(native.time, "sleep"), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError):
                native.deliver("example/archive", DT(2026,12,1), Path("bundle"), "https://script.google.com/macros/s/test/exec", None)
            self.assertEqual(send.call_count, 3)
            gh.assert_not_called()

    def test_manual_mode_uses_daily_snapshot(self):
        import github_native as native
        import sys
        now = DT.fromisoformat("2026-12-24T03:00:00Z")
        class Frozen(DT):
            @classmethod
            def now(cls, tz=None):
                return now.astimezone(tz) if tz else now
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys, "argv", ["runner","--mode","manual_snapshot","--root",tmp,"--expected-date","2026-12-23"]), patch.dict(os.environ, {"GITHUB_REPOSITORY":"example/archive","GITHUB_RUN_ID":"123"}), patch.object(native,"datetime",Frozen), patch.object(native,"check_archive"), patch.object(native.calendars,"get_calendar") as calendar, patch.object(native,"restore",return_value=Path(tmp)), patch.object(native,"read_json",return_value={"2026-12-23":{}}), patch.object(native,"deliver") as deliver, patch.object(native,"begin") as collect, contextlib.redirect_stdout(io.StringIO()):
            calendar.return_value.schedule.return_value.empty = False
            native.main()
            deliver.assert_called_once()
            collect.assert_not_called()
