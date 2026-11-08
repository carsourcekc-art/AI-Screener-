"""No network: use a temporary Git remote and synthetic quota reservations."""
import importlib.util
import json
from pathlib import Path
import subprocess
import time

import pytest

from screener.digest_dispatch import Limit, _Quota
from screener.digest_budget import GeminiRequestBudget
from screener.digest_runtime import QUOTA_DIRECTORY, QUOTA_MANIFEST, quota_directory
from screener import news_digest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("digest_quota_publisher", ROOT / "scripts/publish_research_outputs.py")
PUBLISHER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PUBLISHER)


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True,
                          text=True, capture_output=True).stdout.strip()


@pytest.fixture
def repository(tmp_path):
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "--bare", "--initial-branch=work", str(remote))
    first = tmp_path / "first"
    git(tmp_path, "clone", str(remote), str(first))
    git(first, "config", "user.name", "Quota test")
    git(first, "config", "user.email", "quota-test@example.invalid")
    directory = first / QUOTA_DIRECTORY
    directory.mkdir(parents=True)
    (directory / QUOTA_MANIFEST).write_text((ROOT / QUOTA_DIRECTORY / QUOTA_MANIFEST).read_text())
    git(first, "add", ".")
    git(first, "commit", "-m", "initial quota state")
    git(first, "push", "origin", "work")
    return first, remote


def test_failed_job_usage_survives_fresh_cache_and_missing_ledger_is_blocked(repository, tmp_path, monkeypatch):
    first, remote = repository
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_RUN_ID", "10")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    PUBLISHER.publish_digest_quota(first, "10", "1", "work", begin=True)
    quota = quota_directory(first)
    limit = Limit(2, 100, 0, 1, 1, 1)
    deadline = time.time() + 5
    assert _Quota("groq", quota, limit, deadline).reserve(80, deadline)[0] is None
    (quota / "groq.lock").touch()
    # No source receipt is present, as with a failed collection after a call.
    PUBLISHER.publish_digest_quota(first, "10", "1", "work", begin=False)
    assert set(git(first, "ls-tree", "--name-only", "HEAD:" + str(QUOTA_DIRECTORY)).splitlines()) == {
        QUOTA_MANIFEST, "groq.json"}

    second = tmp_path / "second"
    git(tmp_path, "clone", str(remote), str(second))
    monkeypatch.setenv("GITHUB_RUN_ID", "11")
    monkeypatch.setenv("SCREENER_FRESH_SOURCES", "1")
    monkeypatch.setenv("SCREENER_DIGEST_STATE_DIR", str(tmp_path / "evicted"))
    monkeypatch.setenv("SCREENER_DIGEST_QUOTA_DIR", str(tmp_path / "wrong"))
    PUBLISHER.publish_digest_quota(second, "11", "1", "work", begin=True)
    quota = quota_directory(second)
    assert quota == second / QUOTA_DIRECTORY
    assert _Quota("groq", quota, limit, deadline).reserve(21, deadline) == ("DAILY_LOCAL_TOKEN_LIMIT", None)
    (quota / "groq.json").unlink()
    with pytest.raises(ValueError, match="disappeared"):
        PUBLISHER.publish_digest_quota(second, "11", "1", "work", begin=False)


def test_interrupted_runner_blocks_next_runner_even_on_stale_checkout(repository, tmp_path, monkeypatch):
    first, remote = repository
    stale = tmp_path / "stale"
    git(tmp_path, "clone", str(remote), str(stale))
    PUBLISHER.publish_digest_quota(first, "10", "1", "work", begin=True)
    with pytest.raises(ValueError, match="still held by GitHub run 10 attempt 1"):
        PUBLISHER.publish_digest_quota(stale, "11", "1", "work", begin=True)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_RUN_ID", "10")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    with pytest.raises(ValueError, match="does not own"):
        quota_directory(first)
    saved = git(first, "show", "origin/work:" + str(QUOTA_DIRECTORY / QUOTA_MANIFEST))
    assert json.loads(saved)["active_run"] == {"run_id": "10", "attempt": "1"}


def test_legacy_gemini_cannot_call_provider_when_durable_quota_is_exhausted(tmp_path, monkeypatch):
    usage = tmp_path / "run_budget.json"
    cutoff = "2026-11-02T23:59:59-05:00"
    monkeypatch.setenv("SCREENER_GEMINI_USAGE_PATH", str(usage))
    monkeypatch.setenv("SCREENER_GEMINI_RUN_ID", "123")
    monkeypatch.setenv("SCREENER_SOURCE_CUTOFF", cutoff)
    monkeypatch.setenv("SCREENER_GEMINI_REQUEST_BUDGET", "2")
    invoked = []
    monkeypatch.setattr(news_digest, "_gemini_digest_batch", lambda *args: invoked.append(args))
    deadline = time.time() + 5
    account = _Quota("gemini", tmp_path / "shared", Limit(1, 50_000, 0, 1, 1, 1), deadline)
    assert account.reserve(30, deadline)[0] is None
    _, statuses, _, calls = news_digest._gemini_digests(
        {"AAA": [{"evidence_id": "AAA-1"}]}, "fixture", account_quota=account)
    assert statuses == {"AAA": "DAILY_LOCAL_REQUEST_LIMIT"}
    assert calls == 0 and not invoked
    assert GeminiRequestBudget(usage, 2, "123", cutoff).used() == 0
