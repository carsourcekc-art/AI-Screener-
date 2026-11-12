"""Production weekly digest and export contracts, with fake HTTP only."""
from datetime import datetime, timedelta
import csv
import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

from screener import news_digest
from screener.compact import export_frame
from screener.finviz_export import details_frame, finviz_frame
from screener.news_history import NEWS_BUCKETS, WEEKLY_DISPLAY_COLUMNS, rebucket_news_frame
from screener.research import merge_useful

CUT = datetime.fromisoformat("2026-11-02T12:00:00-05:00")


def frame():
    rows = []
    for symbol in ("AAA", "BBB"):
        row = {"Ticker": symbol, "Price": 1.234567}
        for week, bucket in enumerate(NEWS_BUCKETS, 1):
            day = (CUT.date() - timedelta(days=(1, 8, 15, 22)[week - 1])).isoformat()
            row.update({bucket["title"]: f"{symbol} development week {week}", bucket["url"]: f"https://source.example/{symbol}/{week}",
                bucket["published"]: day, bucket["summary"]: f"Source summary {symbol} week {week}",
                bucket["source"]: f"provider{week}", bucket["provenance"]: "api_supplied_publisher_not_checked",
                bucket["date"]: datetime.fromisoformat(day).strftime("%m/%d/%y"), bucket["days"]: f"{(1, 8, 15, 22)[week - 1]}d"})
        rows.append(row)
    return pd.DataFrame(rows)


def fake_http(monkeypatch, omit=None, warn=None):
    calls = []
    def post(url, **kwargs):
        prompt = kwargs["json"]["contents"][0]["parts"][0]["text"]
        items = json.loads(prompt.split("Headline evidence JSON:\n", 1)[1])
        calls.append(items)
        class Response:
            def raise_for_status(self): pass
            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": json.dumps({"digests": [
                    {"ticker": item["ticker"], "digest": (
                        "Development without a citation" if item["ticker"] == warn
                        else f'Development [{item["headlines"][0]["evidence_id"]}]')}
                    for item in items if item["ticker"] != omit]})}]}}]}
        return Response()
    monkeypatch.setattr(news_digest.requests, "post", post)
    return calls


def test_all_buckets_share_one_batch_with_exact_provenance(monkeypatch):
    calls = fake_http(monkeypatch)
    source = frame()
    result = news_digest.enrich_news_frame(source, gemini_key="fixture", now=CUT, lookback_days=7)
    assert len(calls) == 1 and len(calls[0]) == 8
    assert result.attrs["gemini_request_count"] == 1
    for week in range(1, 5):
        assert result[f"Digest {week}w AI Status"].eq("OK").all()
        evidence = json.loads(result.at[0, f"Digest {week}w Evidence JSON"])[0]
        assert evidence["bucket"] == f"{week}w"
        assert evidence["source"] == f"provider{week}"
        assert evidence["source_summary"] == f"Source summary AAA week {week}"
        assert evidence["provenance"] == "api_supplied_publisher_not_checked"
        assert evidence["cutoff"] == CUT.isoformat()
        assert evidence["publication_precision"] == "date"
    assert result["Daily Digest"].equals(result["Digest 1w"])
    primary = finviz_frame(result)
    assert list(primary.columns[-16:]) == list(WEEKLY_DISPLAY_COLUMNS)
    assert len(primary.columns) == 137
    assert not {"News Time", "News Title", "Daily Digest"} & set(primary)
    pd.testing.assert_frame_equal(details_frame(source), source)
    legacy = export_frame(result, {"columns": ["Ticker", "News Title", "Daily Digest"], "percent_columns": []})
    assert legacy["News Title"].equals(result["News Title"])
    assert legacy["Daily Digest"].equals(result["Digest 1w"])
    assert "Digest 4w" in legacy


def test_partial_success_replay_preserves_each_completed_bucket(monkeypatch):
    calls = fake_http(monkeypatch, omit="AAA:3W")
    first = news_digest.enrich_news_frame(frame().iloc[:1], gemini_key="fixture", now=CUT, lookback_days=7)
    assert first.at[0, "Digest 3w AI Status"] == "MODEL_OMITTED_TICKER"
    assert first.at[0, "Digest 3w"] == ""
    assert first.at[0, "Digest 3w"] != first.at[0, "News 3w Summary"]
    calls = fake_http(monkeypatch)
    second = news_digest.enrich_news_frame(first, gemini_key="fixture", now=CUT, lookback_days=7)
    assert [item["ticker"] for item in calls[0]] == ["AAA:3W"]
    for week in (1, 2, 4):
        assert second.at[0, f"Digest {week}w"] == first.at[0, f"Digest {week}w"]
        assert second.at[0, f"Digest {week}w AI Status"] == "EXISTING_DIGEST"


def test_shared_atomic_ledger_blocks_new_week_calls(monkeypatch, tmp_path):
    calls = fake_http(monkeypatch)
    monkeypatch.setenv("SCREENER_GEMINI_USAGE_PATH", str(tmp_path / "usage.json"))
    monkeypatch.setenv("SCREENER_GEMINI_REQUEST_BUDGET", "1")
    monkeypatch.setenv("SCREENER_GEMINI_RUN_ID", "weekly-fixture")
    monkeypatch.setenv("SCREENER_SOURCE_CUTOFF", CUT.isoformat())
    source = frame()
    news_digest.enrich_news_frame(source, gemini_key="fixture", now=CUT, lookback_days=7)
    ledger = (tmp_path / "usage.json").read_bytes()
    replay = news_digest.enrich_news_frame(source, gemini_key="fixture", now=CUT, lookback_days=7)
    assert len(calls) == 1
    assert replay["Digest 4w AI Status"].eq("GEMINI_REQUEST_BUDGET_EXHAUSTED").all()
    assert (tmp_path / "usage.json").read_bytes() == ledger


def test_bucket_dates_reject_cross_bucket_future_naive_and_partial_day(monkeypatch):
    calls = fake_http(monkeypatch)
    source = frame().iloc[:1].copy()
    for field, value in (("News Published At", "2026-11-02"),
                         ("News 2w Published At", "2026-11-02T12:00:01-05:00"),
                         ("News 3w Published At", "2026-10-18T12:00:00"),
                         ("News 4w Published At", "2026-11-01")):
        source[field] = value
    result = news_digest.enrich_news_frame(source, gemini_key="fixture", now=CUT, lookback_days=7)
    assert calls == []
    for week in range(1, 5):
        assert result.at[0, f"Digest {week}w AI Status"] == "NO_QUALIFYING_NEWS"


def test_merge_and_rebucket_invalidate_only_changed_bucket_digest(monkeypatch):
    fake_http(monkeypatch)
    old = news_digest.enrich_news_frame(frame().iloc[:1], gemini_key="fixture", now=CUT, lookback_days=7)
    changed = pd.DataFrame([{"Ticker": "AAA", "News 3w": "AAA changed week 3", "News 3w URL": "https://source.example/new",
                             "News 3w Published At": "2026-10-15"}])
    merged = merge_useful(old, changed)
    assert pd.isna(merged.at[0, "Digest 3w"])
    assert merged.at[0, "Digest 4w"] == old.at[0, "Digest 4w"]
    shifted = rebucket_news_frame(old, CUT + timedelta(days=8))
    assert pd.isna(shifted.at[0, "Digest 1w"])
    assert pd.isna(shifted.at[0, "Daily Digest"])


@pytest.mark.parametrize("warn", [None, "AAA:4W"])
def test_real_completion_persists_later_buckets_and_restores_checkpoint(monkeypatch, tmp_path, warn):
    calls = fake_http(monkeypatch, warn=warn)
    path = Path(__file__).parents[1] / "scripts/finish_full_screener_run.py"
    spec = importlib.util.spec_from_file_location("weekly_finish", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    stage = tmp_path / "stage"; stage.mkdir()
    source = frame().iloc[:1].copy()
    source["Daily Digest"] = "Previously complete [AAA-1]"
    source["Daily Digest Method"] = "gemini_headline_digest"
    source["Daily Digest Provider"] = "gemini"
    for name in ("extended_chatgpt_reviewed.csv", "screener_chatgpt_reviewed.csv"):
        source.to_csv(stage / name, index=False)
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    checkpoint = tmp_path / "chatgpt" / "digest.json"
    result = module.gemini_followup(stage, CUT.isoformat(), set(), checkpoint_path=checkpoint, lookback_days=7)
    assert len(calls) == 1 and len(calls[0]) == 3
    saved = pd.read_csv(stage / "extended_chatgpt_reviewed.csv", keep_default_na=False)
    assert saved.at[0, "Daily Digest"] == "Previously complete [AAA-1]"
    assert saved.at[0, "Digest 4w"]
    expected_status = "INVALID_EVIDENCE_REFERENCE" if warn else "OK"
    assert saved.at[0, "Digest 4w AI Status"] == expected_status
    assert result["retained_with_warnings"] == int(bool(warn))
    assert result["digests_by_bucket"] == {"1w": 1, "2w": 1, "3w": 1, "4w": 1}
    source.to_csv(stage / "extended_chatgpt_reviewed.csv", index=False)
    module.gemini_followup(stage, CUT.isoformat(), set(), checkpoint_path=checkpoint, lookback_days=7)
    assert len(calls) == 1  # Saved later buckets restored even when Daily Digest exists.
    restored = pd.read_csv(stage / "extended_chatgpt_reviewed.csv", keep_default_na=False)
    assert restored.at[0, "Digest 4w"] == saved.at[0, "Digest 4w"]
    assert restored.at[0, "Digest 4w AI Status"] == (expected_status if warn else "EXISTING_DIGEST")


def test_cross_bucket_digest_is_retained_and_warned_in_primary_export(monkeypatch):
    digest = "Wrong bucket [AAA-3w-1]\n\nSecond paragraph with original spacing."

    def post(*args, **kwargs):
        class Response:
            def raise_for_status(self): pass
            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": json.dumps({"digests": [
                    {"ticker": "AAA:2W", "digest": digest}]})}]}}]}
        return Response()
    monkeypatch.setattr(news_digest.requests, "post", post)
    result = news_digest.enrich_news_frame(frame().iloc[:1], gemini_key="fixture", now=CUT, lookback_days=7)
    assert result.at[0, "Digest 2w"] == digest
    assert result.at[0, "Digest 2w AI Status"] == "INVALID_EVIDENCE_REFERENCE"
    assert finviz_frame(result).at[0, "Digest 2w"] == (
        "[Unverified: missing or invalid evidence references] " + digest)
    assert details_frame(result).at[0, "Digest 2w"] == digest

    replay = news_digest.enrich_news_frame(result, now=CUT, lookback_days=7)
    assert replay.at[0, "Digest 2w"] == digest
    assert replay.at[0, "Digest 2w AI Status"] == "INVALID_EVIDENCE_REFERENCE"


def test_real_source_optional_stage_runs_all_four_buckets(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace

    calls = fake_http(monkeypatch)

    def production_fixture(frame, *, now, on_checkpoint, **kwargs):
        assert kwargs["max_gemini_requests"] == 16
        assert kwargs["run_id"] == tmp_path.name
        result = news_digest.enrich_news_frame(frame, now=now, lookback_days=7, gemini_key="fixture")
        result.attrs["production_digest_receipt"] = {"fixture": True}
        on_checkpoint(result)
        return result

    monkeypatch.setitem(sys.modules, "screener.digest_dispatch",
                        SimpleNamespace(enrich_production_digests=production_fixture))
    path = Path(__file__).parents[1] / "scripts/enrich_research.py"
    spec = importlib.util.spec_from_file_location("weekly_enrich_source", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    result, report = module.enrich(frame().iloc[:1], session="2026-11-02", cutoff=CUT,
        destination=tmp_path, cache_dir=tmp_path / "cache",
        settings={"gpt_research_enabled": False, "gemini_enabled": True},
        benchmark_fetcher=lambda *args: ({}, {"status": "FIXTURE"}),
        market_news_collector=lambda *args, **kwargs: ([], {"status": "FIXTURE"}))
    assert len(calls) == 1 and len(calls[0]) == 4
    assert result.at[0, "Digest 4w"]
    assert report["stages"]["gemini_by_bucket"]["4w"] == {"OK": 1}
    assert report["gemini_accounting"]["requests"] == 1


@pytest.mark.parametrize("week", [1, 2, 3, 4])
@pytest.mark.parametrize("kind", ["summary", "source", "provenance"])
def test_metadata_only_merge_invalidates_affected_digest(monkeypatch, week, kind):
    fake_http(monkeypatch)
    old = news_digest.enrich_news_frame(frame().iloc[:1], gemini_key="fixture", now=CUT, lookback_days=7)
    bucket = NEWS_BUCKETS[week - 1]
    changed = pd.DataFrame([{"Ticker": "AAA", bucket[kind]: "Changed exact evidence metadata"}])
    merged = merge_useful(old, changed)
    assert pd.isna(merged.at[0, f"Digest {week}w"])
    assert pd.isna(merged.at[0, f"Digest {week}w Evidence JSON"])
    assert merged.at[0, bucket["title"]] == old.at[0, bucket["title"]]
    assert merged.at[0, bucket[kind]] == "Changed exact evidence metadata"
    for other in range(1, 5):
        if other != week:
            assert merged.at[0, f"Digest {other}w"] == old.at[0, f"Digest {other}w"]
    if week == 1:
        assert pd.isna(merged.at[0, "Daily Digest"])


@pytest.mark.parametrize("slot", [2, 3])
@pytest.mark.parametrize("base", ["News Summary", "News Article Summary", "News Source", "News Provenance"])
def test_extra_current_slot_metadata_invalidates_first_digest(monkeypatch, slot, base):
    fake_http(monkeypatch)
    old = news_digest.enrich_news_frame(frame().iloc[:1], gemini_key="fixture", now=CUT, lookback_days=7)
    merged = merge_useful(old, pd.DataFrame([{"Ticker": "AAA", f"{base} {slot}": "Changed slot evidence"}]))
    assert pd.isna(merged.at[0, "Digest 1w"])
    assert pd.isna(merged.at[0, "Daily Digest"])
    assert merged.at[0, "News Title"] == old.at[0, "News Title"]
    assert merged.at[0, "Digest 4w"] == old.at[0, "Digest 4w"]


@pytest.mark.parametrize("week", [1, 2, 3, 4])
def test_rebucket_metadata_normalization_invalidates_digest(monkeypatch, week):
    fake_http(monkeypatch)
    source = frame().iloc[:1].copy()
    source[NEWS_BUCKETS[week - 1]["provenance"]] = ""
    old = news_digest.enrich_news_frame(source, gemini_key="fixture", now=CUT, lookback_days=7)
    rebucketed = rebucket_news_frame(old, CUT)
    assert rebucketed.at[0, NEWS_BUCKETS[week - 1]["title"]] == old.at[0, NEWS_BUCKETS[week - 1]["title"]]
    assert pd.isna(rebucketed.at[0, f"Digest {week}w"])
    assert pd.isna(rebucketed.at[0, f"Digest {week}w Evidence JSON"])


@pytest.mark.parametrize("pair", [("AAA", " aaa "), ("BRK-B", "BRK.B")])
def test_duplicate_normalized_tickers_fail_before_provider(monkeypatch, pair):
    calls = fake_http(monkeypatch)
    source = frame()
    source["Ticker"] = list(pair)
    with pytest.raises(ValueError, match="Duplicate normalized digest tickers"):
        news_digest.enrich_news_frame(source, gemini_key="fixture", now=CUT, lookback_days=7)
    assert calls == []


@pytest.mark.parametrize("week", range(1, 5))
def test_explicit_primary_digest_requires_gemini_provenance(week):
    prefix = f"Digest {week}w"
    source = pd.DataFrame([{"Ticker": "AAA", prefix: "Original source text"}])
    assert finviz_frame(source).at[0, prefix] == ""
    source[prefix + " Method"] = "gemini_headline_digest"
    source[prefix + " Provider"] = "gemini"
    assert finviz_frame(source).at[0, prefix] == "Original source text"


@pytest.mark.parametrize("method,provider,expected", [
    ("", "", ""), ("source_summary", "news_api", ""),
    ("gemini_headline_digest", "news_api", ""),
    ("gemini_headline_digest", "gemini", ""),
    ("gemini_headline_digest", "", "")])
def test_primary_first_digest_does_not_promote_legacy_text(method, provider, expected):
    source = pd.DataFrame([{"Ticker": "AAA", "Daily Digest": "Legacy text", "Digest 1w": "",
                           "Daily Digest Method": method, "Daily Digest Provider": provider,
                           "News Summary": "Original API summary"}])
    assert finviz_frame(source).at[0, "Digest 1w"] == expected
    pd.testing.assert_frame_equal(details_frame(source), source)
    assert source.at[0, "News Summary"] == "Original API summary"


def test_metadata_edit_cannot_carry_old_digest_from_full_frame(monkeypatch):
    fake_http(monkeypatch)
    old = news_digest.enrich_news_frame(frame().iloc[:1], gemini_key="fixture", now=CUT, lookback_days=7)
    edited = old.copy()
    edited["News 3w Summary"] = "Changed evidence with old saved digest carried along"
    edited["News Summary"] = "Changed first bucket evidence with old saved digest"
    merged = merge_useful(old, edited)
    for week in (1, 3):
        for suffix in ("", " Method", " Provider", " AI Status", " Evidence JSON", " Cutoff"):
            assert pd.isna(merged.at[0, f"Digest {week}w" + suffix])
    assert pd.isna(merged.at[0, "Daily Digest"])
    assert merged.at[0, "Digest 4w"] == old.at[0, "Digest 4w"]
