"""Regression cases for saved article associations and provider response handling."""
import json
from datetime import datetime, timezone

import pandas as pd
import pytest
import requests

from screener import news_digest as module
from screener.issuer_matching import direct_issuer_title
from screener.news_history import rebucket_news_frame
from screener.research import merge_useful


CUT = datetime(2026, 10, 30, 23, 59, 59, tzinfo=timezone.utc)


def response(entries):
    class Response:
        def raise_for_status(self): pass
        def json(self):
            return {"candidates": [{"finishReason": "STOP", "content": {"parts": [
                {"text": json.dumps({"digests": entries})}]}}],
                "usageMetadata": {"promptTokenCount": 80, "candidatesTokenCount": 30}}
    return Response()


def frame():
    return pd.DataFrame([{"Ticker": "ACRS", "Company": "Aclaris Therapeutics Inc.",
        "News Title": "Aclaris Therapeutics reports results",
        "News URL": "https://example.com/current", "News Published At": "2026-10-30T12:00:00Z",
        "News Title 2": "Aclaris Therapeutics announces trial update",
        "News URL 2": "https://example.com/trial", "News Published At 2": "2026-10-29T12:00:00Z"}])


def test_current_article_never_borrows_weekly_or_other_article_summary():
    row = frame().iloc[0].copy()
    row["News 2w Summary"] = "An old and unrelated dealership sale."
    row["News Summary 2"] = "A summary belonging only to the second article."
    row["News 2w Source"] = "old provider"
    rows = module._headline_records(row, "ACRS", CUT, lookback_days=7)
    assert rows[0]["source_summary"] == ""
    assert rows[0]["source"] == ""
    assert rows[1]["source_summary"] == row["News Summary 2"]


@pytest.mark.parametrize("digest,accepted,status", [
    ("Results and trial news [ACRS-1, ACRS-2].", True, "OK"),
    ("Results [ACRS-1, OTHER-2].", False, "INVALID_EVIDENCE_REFERENCE"),
    ("Results [ACRS-1] and unknown [OTHER-1].", False, "INVALID_EVIDENCE_REFERENCE"),
    ("Results without evidence.", False, "INVALID_EVIDENCE_REFERENCE"),
    ("x" * 591 + " [ACRS-1]", True, "OK"),
    ("x" * 592 + " [ACRS-1]", False, "DIGEST_TOO_LONG"),
    ("x" * 600 + " [OTHER-1]", False, "INVALID_EVIDENCE_REFERENCE_AND_TOO_LONG"),
])
def test_response_reference_groups_validate_every_id(monkeypatch, digest, accepted, status):
    monkeypatch.setattr(module.requests, "post", lambda *a, **k: response([
        {"ticker": "ACRS", "digest": digest}]))
    result = module.enrich_news_frame(frame(), gemini_key="test", now=CUT, lookback_days=7)
    assert result.iloc[0]["Daily Digest"] == digest
    assert result.iloc[0]["Daily Digest Method"] == "gemini_headline_digest"
    assert result.iloc[0]["Daily Digest AI Status"] == status
    assert result.attrs["gemini_ticker_outcomes"]["ACRS"] == status
    assert result.attrs["gemini_request_count"] == 1
    assert result.attrs["gemini_batch_reports"][0]["accepted"] == int(accepted)
    assert result.attrs["gemini_batch_reports"][0]["retained_with_warnings"] == int(not accepted)
    assert result.attrs["gemini_batch_reports"][0]["usage"]["promptTokenCount"] == 80


def test_generic_quantum_is_not_quantum_corporation():
    assert not direct_issuer_title("Quantum computing and crypto market outlook", "QMCO", "Quantum Corporation")
    assert direct_issuer_title("Quantum Corporation announces results", "QMCO", "Quantum Corporation")
    assert direct_issuer_title("Quantum Corp reports results", "QMCO", "Quantum Corporation")
    assert direct_issuer_title("Quantum (NASDAQ: QMCO) reports results", "QMCO", "Quantum Corporation")
    source = frame().rename(columns={"Ticker": "Old Ticker"})
    source["Ticker"], source["Company"] = "QMCO", "Quantum Corporation"
    source["News Title"] = "Quantum computing and crypto market outlook"
    source["News Title 2"] = "Quantum Corporation announces results"
    result = rebucket_news_frame(source, CUT)
    assert result.iloc[0]["News Title"] == "Quantum Corporation announces results"
    records = module._headline_records(result.iloc[0], "QMCO", CUT, lookback_days=7)
    assert len(records) == 1


def test_quota_failure_stops_remaining_batches(monkeypatch):
    calls = []
    monkeypatch.setattr(module, "MAX_GEMINI_TICKERS", 1)
    def post(*a, **k):
        calls.append(1)
        res = requests.Response()
        res.status_code = 429
        res.headers["Retry-After"] = "900"
        raise requests.HTTPError(response=res)
    monkeypatch.setattr(module.requests, "post", post)
    records = {s: [{"evidence_id": s + "-1", "title": "Current report", "published_date": "2026-10-30"}]
               for s in ("AAA", "BBB")}
    digests, statuses, _, used = module._gemini_digests(records, "test", max_requests=4)
    assert len(calls) == used == 1
    assert statuses["AAA"] == "GEMINI_ERROR_429"
    assert statuses["BBB"] == "GEMINI_PROVIDER_STOPPED_AFTER_429"
    assert digests.batch_reports[0]["retry_after"] == "900"


def test_gemini_uses_api_summary_as_evidence_but_leaves_failure_blank(monkeypatch):
    source = frame()
    source["News Summary"] = "The company supplied detailed quarterly results and an update on its clinical trial."
    captured = []
    def post(*a, **k):
        captured.append(k["json"]["contents"][0]["parts"][0]["text"])
        return response([])
    monkeypatch.setattr(module.requests, "post", post)
    result = module.enrich_news_frame(source, gemini_key="test", now=CUT, lookback_days=7)
    assert len(captured) == 1 and source.iloc[0]["News Summary"] in captured[0]
    assert result.iloc[0]["Daily Digest"] == ""
    assert result.iloc[0]["Daily Digest Method"] == ""
    assert result.attrs["gemini_ticker_outcomes"]["ACRS"] == "MODEL_OMITTED_TICKER"


def test_checkpoint_merge_keeps_news_article_metadata_together():
    original = frame()
    original["News Summary"] = "Old story summary that must not move to the new story."
    original["Daily Digest"] = "Old digest [ACRS-1]."
    original["Daily Digest Method"] = "gemini_headline_digest"
    changed = pd.DataFrame([{"Ticker": "ACRS", "News Title": "Aclaris Therapeutics new announcement",
                            "News URL": "https://example.com/new", "News Published At": "2026-10-30T15:00:00Z"}])
    result = merge_useful(original, changed).iloc[0]
    assert result["News Title"] == changed.iloc[0]["News Title"]
    assert pd.isna(result["News Summary"])
    assert pd.isna(result["Daily Digest"])
    assert result["News Title 2"] == original.iloc[0]["News Title 2"]
    same = changed.copy()
    same["News Title"], same["News URL"], same["News Published At"] = (
        original.iloc[0]["News Title"], original.iloc[0]["News URL"], original.iloc[0]["News Published At"])
    preserved = merge_useful(original, same).iloc[0]
    assert preserved["News Summary"] == original.iloc[0]["News Summary"]
    assert preserved["Daily Digest"] == original.iloc[0]["Daily Digest"]
