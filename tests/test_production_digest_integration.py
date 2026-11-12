"""Offline checks for source delivery and resuming mixed digest providers."""
from datetime import datetime, timedelta
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pandas as pd

from screener.digest_runtime import CHECKPOINT, RECEIPT, overlay_digest_fields
from screener.finviz_export import finviz_frame
from screener.full_run import _preserved, read_csv
from screener.news_digest import _weekly_records
from screener.news_history import NEWS_BUCKETS, rebucket_news_frame

ROOT = Path(__file__).resolve().parents[1]
CUTOFF = datetime.fromisoformat("2026-11-02T23:59:59-05:00")
FILES = ("extended_chatgpt_reviewed.csv", "screener_chatgpt_reviewed.csv")
PROVIDERS = (
    ("groq", "evidence_model_digest", "INVALID_EVIDENCE_REFERENCE"),
    ("openrouter", "evidence_model_digest", "OK"),
    ("sumy", "local_sumy_digest", "FALLBACK_ARTICLE_TEXT"),
    ("source", "saved_source_digest", "FALLBACK_HEADLINE_ONLY"),
)


def load_script(name):
    path = ROOT / "scripts" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def saved_source():
    row = {"Ticker": "AAA", "Price": "7.000000", "Daily Digest": "legacy summary",
           "Daily Digest Method": "gemini_headline_digest", "Daily Digest Provider": "gemini"}
    for week, bucket in enumerate(NEWS_BUCKETS, 1):
        age = (1, 8, 15, 22)[week - 1]
        row.update({bucket["title"]: f"AAA reports development {week}",
                    bucket["url"]: f"https://example.com/article/{week}",
                    bucket["published"]: (CUTOFF.date() - timedelta(days=age)).isoformat(),
                    bucket["summary"]: f"Source detail {week}"})
    return pd.DataFrame([row])


def mixed_result(frame):
    out = frame.copy()
    for week, (provider, method, status) in enumerate(PROVIDERS, 1):
        prefix = f"Digest {week}w"
        out[prefix] = f"Returned {week} [{provider}]"
        out[prefix + " Method"] = method
        out[prefix + " Provider"] = provider
        out[prefix + " AI Status"] = status
        out[prefix + " Evidence JSON"] = json.dumps(_weekly_records(frame.iloc[0], "AAA", CUTOFF, week))
        out[prefix + " Cutoff"] = CUTOFF.isoformat()
    out["Daily Digest"] = out["Digest 1w"]
    out["Daily Digest Method"] = out["Digest 1w Method"]
    out["Daily Digest Provider"] = out["Digest 1w Provider"]
    out["Daily Digest AI Status"] = out["Digest 1w AI Status"]
    out["News Evidence JSON"] = out["Digest 1w Evidence JSON"]
    out.attrs["production_digest_receipt"] = {
        "providers": {"groq": {"requests": 1}, "openrouter": {"requests": 1}}}
    return out


def write_stage(stage, frame):
    stage.mkdir()
    frame.to_csv(stage / FILES[0], index=False)
    frame[["Ticker", "Price", "Daily Digest"]].to_csv(stage / FILES[1], index=False)


def test_mixed_provider_checkpoint_survives_adapter_failure_and_replays_exact_buckets(tmp_path, monkeypatch):
    finish = load_script("finish_full_screener_run")
    original = saved_source()
    first = tmp_path / "first"
    write_stage(first, original)
    checkpoint = tmp_path / CHECKPOINT
    monkeypatch.setattr(finish, "quota_directory", lambda root: tmp_path / "quotas")

    def stopped_after_checkpoint(frame, *, on_checkpoint, **kwargs):
        assert kwargs["run_id"] == "123"
        on_checkpoint(mixed_result(frame))
        raise RuntimeError("later optional work failed")

    monkeypatch.setitem(sys.modules, "screener.digest_dispatch", SimpleNamespace(
        enrich_production_digests=stopped_after_checkpoint))
    result = finish.production_digest_followup(first, CUTOFF.isoformat(), {"AAA"}, checkpoint,
                                               run_id="123", run_root=tmp_path)
    assert result["status"] == "PARTIAL"
    assert result["remaining_digests"] == 0
    assert result["provider_counts"] == {provider: 1 for provider, _, _ in PROVIDERS}
    assert result["retained_with_warnings"] == 3
    assert (first / RECEIPT).is_file()
    _, updated = read_csv(first / FILES[0])
    assert updated[0]["Price"] == "7.000000"
    assert updated[0]["Digest 1w AI Status"] == "INVALID_EVIDENCE_REFERENCE"

    retry = tmp_path / "retry"
    changed = original.copy()
    changed["News 2w Summary"] = "Different evidence for that week"
    write_stage(retry, changed)
    restored, warning = finish.restore_production_digests(retry, CUTOFF.isoformat(), checkpoint)
    assert warning is None
    assert "Digest 2w" not in restored["AAA"]
    assert restored["AAA"]["Digest 1w Provider"] == "groq"
    assert restored["AAA"]["Digest 3w Provider"] == "sumy"
    assert restored["AAA"]["Digest 4w Provider"] == "source"
    assert restored["AAA"]["Digest 1w AI Status"] == "INVALID_EVIDENCE_REFERENCE"
    assert finish.restore_production_digests(retry, (CUTOFF + timedelta(days=1)).isoformat(), checkpoint)[0] == {}


def test_export_keeps_mixed_digests_and_marks_warnings_without_changing_details():
    enhanced = mixed_result(saved_source())
    export = finviz_frame(enhanced)
    assert len(export.columns) == 137
    assert export.at[0, "Digest 1w"].startswith("[Unverified:")
    assert export.at[0, "Digest 2w"] == "Returned 2 [openrouter]"
    assert export.at[0, "Digest 3w"] == "[Article extract] Returned 3 [sumy]"
    assert export.at[0, "Digest 4w"] == "[Headline only] Returned 4 [source]"
    assert enhanced.at[0, "Digest 1w"] == "Returned 1 [groq]"
    assert finviz_frame(saved_source()).at[0, "Digest 1w"] == ""


def test_source_overlay_after_rebucket_cannot_restore_wrong_evidence():
    source = rebucket_news_frame(saved_source(), CUTOFF)
    enhanced = mixed_result(source)
    changed = source.copy()
    changed["News 2w Summary"] = "Different evidence for that week"
    merged = overlay_digest_fields(rebucket_news_frame(changed, CUTOFF), enhanced, CUTOFF)
    assert merged.at[0, "Digest 1w"] == enhanced.at[0, "Digest 1w"]
    assert not merged.at[0, "Digest 2w"]
    assert merged.at[0, "Digest 3w"] == enhanced.at[0, "Digest 3w"]


def test_production_completion_preserves_unchanged_digests_and_non_digest_fields(tmp_path):
    import pytest

    before = tmp_path / "source.csv"
    after = tmp_path / "reviewed.csv"
    source = mixed_result(saved_source())
    source.to_csv(before, index=False)
    updated = source.copy()
    updated["Digest 1w"] = "Unexpected replacement"
    updated.to_csv(after, index=False)
    with pytest.raises(ValueError, match="unchanged evidence"):
        _preserved(before, after, {"applied": []}, {"AAA"}, production_digests=True)
    updated = source.copy()
    updated["Price"] = "8.000000"
    updated.to_csv(after, index=False)
    with pytest.raises(ValueError, match="Price"):
        _preserved(before, after, {"applied": []}, {"AAA"}, production_digests=True)


def test_explicit_skip_never_enters_production(tmp_path, monkeypatch):
    finish = load_script("finish_full_screener_run")
    def forbidden(*args, **kwargs):
        raise AssertionError("Provider should not run")
    monkeypatch.setattr(finish, "production_digest_followup", forbidden)
    contract = {"run_id": "123", "news_contract_version": 2}
    followup = finish.choose_digest_followup("skip", None, contract, tmp_path / "gemini.json")
    assert followup(tmp_path, CUTOFF.isoformat(), set())["status"] == "SKIPPED_BY_REQUEST"
    monkeypatch.setenv("SCREENER_SKIP_GEMINI", "1")
    followup = finish.choose_digest_followup("auto", None, contract, tmp_path / "gemini.json")
    assert followup(tmp_path, CUTOFF.isoformat(), set())["status"] == "SKIPPED_BY_REQUEST"


def test_explicit_modern_gemini_uses_guarded_dispatch_without_other_routes(tmp_path, monkeypatch):
    finish = load_script("finish_full_screener_run")
    monkeypatch.delenv("SCREENER_SKIP_GEMINI", raising=False)
    observed = {}
    monkeypatch.setattr(finish, "production_digest_followup", lambda *args, **kwargs: observed.update(kwargs))
    contract = {"run_id": "123", "news_contract_version": 2}
    followup = finish.choose_digest_followup("gemini", None, contract, tmp_path / "gemini.json")
    followup(tmp_path, CUTOFF.isoformat(), set())
    assert observed["provider_names"] == {"gemini"}
