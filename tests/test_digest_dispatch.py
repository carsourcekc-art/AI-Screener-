"""Offline integration checks for production digest dispatch."""
from datetime import datetime, timedelta, timezone
import json
from threading import Event

import pandas as pd

from screener import digest_dispatch as dispatch
from screener.news_history import NEWS_BUCKETS

CUTOFF = datetime(2026, 11, 2, 23, 59, tzinfo=timezone.utc)


def cohort(count=1):
    rows = []
    for n in range(count):
        row = {"Ticker": f"T{n:03d}"}
        for week, bucket in enumerate(NEWS_BUCKETS, 1):
            day = (CUTOFF.date() - timedelta(days=(1, 8, 15, 22)[week - 1])).isoformat()
            row.update({bucket["title"]: f"T{n:03d} development {week}",
                        bucket["url"]: f"https://example.test/{n}/{week}",
                        bucket["published"]: day,
                        bucket["summary"]: f"Evidence summary {n} {week}"})
        rows.append(row)
    return pd.DataFrame(rows)


class FakeProvider:
    instances = []

    def __init__(self, name, settings, cache_dir, **kwargs):
        self.name = name
        self.calls = []
        type(self).instances.append(self)

    def call(self, prompt, label, **kwargs):
        obj = json.loads(prompt.split("\n\nEvidence JSON:\n", 1)[1])
        windows = obj["windows"]
        self.calls.append((label, windows))
        return {"status": "OK", "text": json.dumps({"digests": [
            {"ticker": item["ticker"], "field": item["field"],
             "digest": f"Supported [{item['evidence'][0]['evidence_id']}]"}
            for item in windows]})}


def install_fakes(monkeypatch, names=("groq", "openrouter", "gemini")):
    FakeProvider.instances = []
    for name in names:
        monkeypatch.setenv({"groq": "GROQ_API_KEY", "openrouter": "OPENROUTER_API_KEY",
                            "gemini": "GEMINI_API_KEY"}[name], "fixture")
    monkeypatch.setattr(dispatch, "Provider", FakeProvider)
    monkeypatch.setattr(dispatch, "MODEL_LIMITS", {
        name: dispatch.Limit(5000, 50_000_000, 0, 2000, 2_000_000, 4096)
        for name in names})
    monkeypatch.setattr(dispatch, "MAX_MODEL_PASSES", 3)
    monkeypatch.setattr(dispatch.time, "sleep", lambda _: None)
    # Keep local fallback routes available but inert if model coverage succeeds.
    monkeypatch.setattr(dispatch, "SummarizeFreeProvider", lambda *a, **k: FakeProvider("summarize", *a, **k))
    monkeypatch.setattr(dispatch, "LocalSummaryProvider", lambda *a, **k: FakeProvider("github", *a, **k))
    monkeypatch.setattr(dispatch, "SumySummaryProvider", lambda *a, **k: FakeProvider("sumy", *a, **k))


def run(frame, root, *, providers=None, run_id="offline", **kwargs):
    return dispatch.enrich_production_digests(frame, now=CUTOFF, ledger_root=root,
        run_id=run_id, provider_names=providers, deadline_seconds=30, **kwargs)


def test_500_tickers_four_windows_dispatches_actual_async_batches(tmp_path, monkeypatch):
    providers = {"gemini", "groq", "openrouter"}
    install_fakes(monkeypatch)
    result = run(cohort(500), tmp_path, providers=providers)
    assert result.attrs["production_digest_receipt"]["totals"] == {
        "eligible": 2000, "retained": 2000, "cache_hits": 0, "pending": 0}
    assert result["Digest 4w"].str.startswith("Supported [").all()
    assigned = [(item["ticker"], item["field"])
                for provider in FakeProvider.instances for _, batch in provider.calls for item in batch]
    assert len(assigned) == len(set(assigned)) == 2000
    assert {provider.name for provider in FakeProvider.instances if provider.calls} == providers


def test_model_failover_keeps_unverified_response_and_does_not_overwrite(tmp_path, monkeypatch):
    install_fakes(monkeypatch, ("groq", "openrouter"))
    class Failing(FakeProvider):
        def call(self, prompt, label, **kwargs):
            if self.name == "groq":
                self.calls.append((label, []))
                return {"status": "HTTP_503", "http_status": 503}
            return super().call(prompt, label, **kwargs)
    monkeypatch.setattr(dispatch, "Provider", Failing)
    result = run(cohort(), tmp_path, providers={"groq", "openrouter"})
    assert result.at[0, "Digest 1w Provider"] == "openrouter"
    assert result.at[0, "Digest 1w AI Status"] == "OK"

    # Invalid references are retained with an explicit warning and survive replay.
    monkeypatch.setattr(dispatch, "Provider", FakeProvider)
    FakeProvider.instances = []
    class Unverified(FakeProvider):
        def call(self, prompt, label, **kwargs):
            obj = json.loads(prompt.split("\n\nEvidence JSON:\n", 1)[1])
            return {"status": "OK", "text": json.dumps({"digests": [
                {"ticker": w["ticker"], "field": w["field"], "digest": "Unsupported [OTHER-9]"}
                for w in obj["windows"]]})}
    monkeypatch.setattr(dispatch, "Provider", Unverified)
    bad = run(cohort(), tmp_path / "bad", providers={"groq"})
    assert bad.at[0, "Digest 1w"] == "Unsupported [OTHER-9]"
    assert bad.at[0, "Digest 1w AI Status"] == "INVALID_EVIDENCE_REFERENCE"
    again = run(cohort(), tmp_path / "bad", providers={"groq"})
    assert again.at[0, "Digest 1w"] == bad.at[0, "Digest 1w"]
    assert again.attrs["production_digest_receipt"]["totals"]["cache_hits"] == 0


def test_healthy_lane_can_complete_a_handoff_while_another_is_still_active(tmp_path, monkeypatch):
    install_fakes(monkeypatch, ("gemini", "groq", "openrouter"))
    handoff = Event()
    reached_while_gemini_active = []

    class Concurrent(FakeProvider):
        def call(self, prompt, label, **kwargs):
            windows = json.loads(prompt.split("\n\nEvidence JSON:\n", 1)[1])["windows"]
            if self.name == "gemini":
                reached_while_gemini_active.append(handoff.wait(1))
            if self.name == "groq":
                self.calls.append((label, windows))
                return {"status": "EMPTY_RESPONSE", "attempts": 1}
            result = super().call(prompt, label, **kwargs)
            if self.name == "openrouter" and any(window["ticker"] == "T001" for window in windows):
                handoff.set()
            return result

    monkeypatch.setattr(dispatch, "Provider", Concurrent)
    result = run(cohort(3), tmp_path, providers={"gemini", "groq", "openrouter"})
    assert reached_while_gemini_active == [True]
    assert list(result["Digest 1w Provider"]) == ["gemini", "openrouter", "openrouter"]
    assert result.attrs["production_digest_receipt"]["totals"]["pending"] == 0
    providers = {provider.name: provider for provider in FakeProvider.instances}
    for name in providers:
        keys = [(window["ticker"], window["field"]) for _, batch in providers[name].calls for window in batch]
        assert len(keys) == len(set(keys))
    assert {window["ticker"] for _, batch in providers["openrouter"].calls for window in batch} == {"T001", "T002"}


def test_resume_prefers_original_run_over_cross_run_cache(tmp_path, monkeypatch):
    install_fakes(monkeypatch, ("groq", "openrouter"))

    class Named(FakeProvider):
        def call(self, prompt, label, **kwargs):
            result = super().call(prompt, label, **kwargs)
            result["text"] = result["text"].replace("Supported", self.name + " retained")
            return result

    monkeypatch.setattr(dispatch, "Provider", Named)
    source = cohort()
    original = run(source, tmp_path, providers={"groq"})
    assert original.at[0, "Digest 1w"] == "groq retained [T000-1]"
    newer = run(source, tmp_path, run_id="other", providers={"openrouter"})
    assert newer.at[0, "Digest 1w"] == "openrouter retained [T000-1]"

    FakeProvider.instances = []
    shifted = source.copy()
    for column in ("News Title", "News URL", "News Published At", "News Summary"):
        shifted[column + " 2"] = shifted[column]
    shifted["News Published At"] = (CUTOFF + timedelta(days=1)).isoformat()
    replay = run(shifted, tmp_path, providers={"groq", "openrouter"})
    assert replay.at[0, "Digest 1w"] == "groq retained [T000-2]"
    assert replay.at[0, "Digest 1w Provider"] == "groq"
    assert replay.at[0, "Digest 2w"] == original.at[0, "Digest 2w"]
    assert not any(provider.calls for provider in FakeProvider.instances)


def test_cache_reuse_and_quota_denial_make_no_adapter_calls(tmp_path, monkeypatch):
    install_fakes(monkeypatch, ("groq",))
    first = run(cohort(), tmp_path, providers={"groq"})
    assert first.attrs["production_digest_receipt"]["totals"]["cache_hits"] == 0
    FakeProvider.instances = []
    second = run(cohort(), tmp_path, run_id="other", providers={"groq"})
    assert second.attrs["production_digest_receipt"]["totals"]["cache_hits"] == 4
    assert not any(provider.calls for provider in FakeProvider.instances)

    # Exhausted provider ledger blocks the adapter before any request.
    install_fakes(monkeypatch, ("groq",))
    monkeypatch.setattr(dispatch, "MODEL_LIMITS", {"groq": dispatch.Limit(0, 1, 0, 1, 10000, 100)})
    denied = run(cohort(), tmp_path / "quota", providers={"groq"})
    assert denied.attrs["production_digest_receipt"]["providers"]["groq"]["paused"] == "REQUEST_BUDGET_EXHAUSTED"
    assert not any(provider.calls for provider in FakeProvider.instances)
