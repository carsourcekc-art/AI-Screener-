"""Exercise the Actions refresh with real Git history and the evening reuse path."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import textwrap

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/daily-screener.yml"
REFRESH_STEP = "      - name: Refresh latest saved code and immutable outputs\n"


def refresh_shell() -> str:
    text = WORKFLOW.read_text()
    step_start = text.index(REFRESH_STEP)
    gate_start = text.index("      - name: Check actual collection window\n")
    assert step_start < gate_start
    step = text[step_start:gate_start]
    return textwrap.dedent(step.split("        run: |\n", 1)[1])


def git(directory: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=directory, check=True, text=True, capture_output=True
    )
    return result.stdout.strip()


def configure(directory: Path) -> None:
    git(directory, "config", "user.name", "workflow-refresh-test")
    git(directory, "config", "user.email", "workflow-refresh@example.invalid")


def histories(tmp_path: Path) -> tuple[Path, Path, str]:
    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    runner = tmp_path / "runner"
    git(tmp_path, "init", "--bare", str(remote))
    git(tmp_path, "clone", str(remote), str(seed))
    configure(seed)
    git(seed, "checkout", "-b", "main")
    (seed / "implementation.txt").write_text("queued implementation\n")
    git(seed, "add", ".")
    git(seed, "commit", "-m", "queued trigger")
    old_sha = git(seed, "rev-parse", "HEAD")
    git(seed, "push", "origin", "main")
    git(tmp_path, "--git-dir", str(remote), "symbolic-ref", "HEAD", "refs/heads/main")
    git(tmp_path, "clone", str(remote), str(runner))
    configure(runner)
    git(runner, "checkout", "--detach", old_sha)
    return seed, runner, old_sha


def refresh(runner: Path, tmp_path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", refresh_shell()], cwd=runner, text=True, capture_output=True,
        env={**os.environ, "GITHUB_OUTPUT": str(tmp_path / "action-output"),
             "GITHUB_STEP_SUMMARY": str(tmp_path / "action-summary"),
             "SCREENER_BRANCH": "main"},
    )


def test_queued_checkout_refresh_reuses_original_snapshot_and_saves_cleanly(tmp_path, monkeypatch):
    seed, runner, old_sha = histories(tmp_path)
    relative = Path("data/snapshots/evening/2026-10-08_evening_full.csv")
    saved = b"Ticker,Price\nTEST,12.34\n"
    snapshot = seed / relative
    snapshot.parent.mkdir(parents=True)
    snapshot.write_bytes(saved)
    manifest = seed / "data/archives/evening/2026-10-08/manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"session_date":"2026-10-08"}\n')
    ledger = seed / "state/frozen_picks.json"
    ledger.parent.mkdir(parents=True)
    ledger.write_text('{"immutable":"original picks"}\n')
    (seed / "implementation.txt").write_text("latest implementation\n")
    git(seed, "add", ".")
    git(seed, "commit", "-m", "preceding run saves immutable outputs and latest code")
    git(seed, "push", "origin", "main")
    actual_sha = git(seed, "rev-parse", "HEAD")
    assert git(runner, "rev-parse", "HEAD") == old_sha
    assert not (runner / relative).exists()

    result = refresh(runner, tmp_path)
    assert result.returncode == 0, result.stderr
    assert git(runner, "rev-parse", "HEAD") == actual_sha
    assert (runner / "implementation.txt").read_text() == "latest implementation\n"
    assert (runner / relative).read_bytes() == saved
    assert (tmp_path / "action-output").read_text() == f"collection_sha={actual_sha}\n"
    assert actual_sha in (tmp_path / "action-summary").read_text()

    # Run the actual evening script's existing-output branch. It must recover
    # frozen processing without starting a provider collection subprocess.
    spec = importlib.util.spec_from_file_location("evening_refresh_test", ROOT / "scripts/run_evening.py")
    evening = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evening)
    recovered = []
    with monkeypatch.context() as patch:
        patch.setattr(evening, "ROOT", runner)
        patch.setattr(evening, "latest_completed_session", lambda: pd.Timestamp("2026-10-08"))
        patch.setattr(evening, "run_snapshot", lambda *args: recovered.append(args))
        patch.setattr(evening.subprocess, "run", lambda *args, **kwargs: pytest.fail("duplicate provider collection"))
        patch.setattr("sys.argv", ["run_evening.py", "--force"])
        evening.main()
    assert recovered == [(runner / relative, runner, "EVENING")]
    assert (runner / relative).read_bytes() == saved
    assert (runner / manifest.relative_to(seed)).read_bytes() == manifest.read_bytes()
    assert (runner / ledger.relative_to(seed)).read_bytes() == ledger.read_bytes()

    health = runner / "outputs/run_health/reused.json"
    health.parent.mkdir(parents=True)
    health.write_text('{"status":"existing"}\n')
    git(runner, "add", "outputs")
    git(runner, "commit", "-m", "record existing output")
    git(runner, "fetch", "origin", "main")
    git(runner, "rebase", "origin/main")
    git(runner, "push", "origin", "HEAD:main")
    git(seed, "pull", "--ff-only", "origin", "main")
    assert snapshot.read_bytes() == saved
    assert (seed / health.relative_to(runner)).exists()


def test_refresh_refuses_divergent_history_without_touching_saved_snapshot(tmp_path):
    seed, runner, old_sha = histories(tmp_path)
    remote_snapshot = seed / "data/immutable.csv"
    remote_snapshot.parent.mkdir()
    remote_snapshot.write_text("original immutable output\n")
    git(seed, "add", ".")
    git(seed, "commit", "-m", "save immutable output")
    git(seed, "push", "origin", "main")
    remote_sha = git(seed, "rev-parse", "HEAD")
    (runner / "implementation.txt").write_text("divergent local implementation\n")
    git(runner, "add", ".")
    git(runner, "commit", "-m", "divergent runner")
    local_sha = git(runner, "rev-parse", "HEAD")
    assert local_sha != old_sha

    result = refresh(runner, tmp_path)
    assert result.returncode != 0
    assert git(runner, "rev-parse", "HEAD") == local_sha
    assert git(seed, "rev-parse", "HEAD") == remote_sha
    assert remote_snapshot.read_text() == "original immutable output\n"
    assert not (tmp_path / "action-output").exists()
    assert not (tmp_path / "action-summary").exists()
