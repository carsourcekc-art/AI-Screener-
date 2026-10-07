from datetime import datetime, timezone
import json

import pandas as pd
import requests

from screener.news_digest import enrich_news_frame


class Response:
    def __init__(self, body, status=200):
        self.body = body
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("http error")

    def json(self):
        return self.body


def test_news_is_mapped_by_ticker_and_gemini_digest_is_evidence_only(monkeypatch):
    now = datetime(2026, 10, 6, 18, tzinfo=timezone.utc)
    feed = [{
        "title": "Acme reports quarterly results",
        "url": "https://news.example.com/acme-results",
        "time_published": "20261006T170000",
        "source": "Example News",
        "summary": "Acme reported quarterly results today.",
        "ticker_sentiment": [{
            "ticker": "ACME", "relevance_score": "0.91", "ticker_sentiment_label": "Neutral"
        }],
    }]
    monkeypatch.setattr("screener.news_digest.requests.get", lambda *a, **k: Response({"feed": feed}))
    captured = {}

    def post(*args, **kwargs):
        captured["prompt"] = kwargs["json"]["contents"][0]["parts"][0]["text"]
        return Response({"candidates": [{"content": {"parts": [{
            "text": json.dumps({"digests": [{"ticker": "ACME", "digest": "Results were reported [ACME-1]."}]})
        }]}}]})

    monkeypatch.setattr("screener.news_digest.requests.post", post)
    frame = pd.DataFrame({"Ticker": ["ACME", "OTHER"], "Daily Digest": ["", ""], "News Title": ["", ""]})
    result = enrich_news_frame(frame, alpha_key="av", gemini_key="gemini", now=now)

    assert result.loc[0, "News Title"] == "Acme reports quarterly results"
    assert result.loc[0, "News Status"] == "OK"
    assert result.loc[0, "Daily Digest"] == "Results were reported [ACME-1]."
    assert result.loc[0, "Daily Digest AI Status"] == "OK"
    assert "https://news.example.com/acme-results" in captured["prompt"]
    assert result.loc[1, "News Status"] == "NO_QUALIFYING_NEWS"
    assert result.loc[1, "Daily Digest AI Status"] == "NO_QUALIFYING_NEWS"


def test_existing_news_and_digest_are_not_overwritten(monkeypatch):
    now = datetime(2026, 10, 6, 18, tzinfo=timezone.utc)
    monkeypatch.setattr("screener.news_digest.requests.get", lambda *a, **k: Response({"feed": []}))
    frame = pd.DataFrame({"Ticker": ["ACME"], "News Title": ["Existing title"], "Daily Digest": ["Existing digest"]})
    result = enrich_news_frame(frame, alpha_key="av", gemini_key="gemini", now=now)
    assert result.loc[0, "News Title"] == "Existing title"
    assert result.loc[0, "Daily Digest"] == "Existing digest"
    assert result.loc[0, "News Status"] == "EXISTING_SOURCE"
    assert result.loc[0, "News AV Status"] == "NO_QUALIFYING_NEWS"


def test_counts_all_recent_articles_but_only_sends_three_sorted_evidence_items(monkeypatch):
    now = datetime(2026, 10, 6, 18, tzinfo=timezone.utc)
    feed = []
    for day, hour in ((6, 17), (6, 16), (5, 17), (4, 17), (3, 17)):
        feed.append({
            "title": f"Story {day}-{hour}",
            "url": f"https://news.example.com/{day}-{hour}",
            "time_published": f"202610{day:02d}T{hour:02d}0000",
            "ticker_sentiment": [{"ticker": "ACME", "relevance_score": "0.9"}],
        })
    feed.extend([None, {"time_published": "20261006T170000", "ticker_sentiment": [None]}])
    monkeypatch.setattr("screener.news_digest.requests.get", lambda *a, **k: Response({"feed": feed}))
    result = enrich_news_frame(pd.DataFrame({"Ticker": ["ACME"]}), alpha_key="av", now=now)

    evidence = json.loads(result.loc[0, "News Evidence JSON"])
    assert result.loc[0, "News Count Lookback"] == 5
    assert result.loc[0, "News Count 24H"] == 2
    assert [item["title"] for item in evidence] == ["Story 6-17", "Story 6-16", "Story 5-17"]
    assert [item["evidence_id"] for item in evidence] == ["ACME-1", "ACME-2", "ACME-3"]


def test_gemini_digest_with_invalid_evidence_id_is_rejected(monkeypatch):
    from screener.news_digest import _gemini_digests

    def post(*args, **kwargs):
        return Response({"candidates": [{"content": {"parts": [{
            "text": json.dumps({"digests": [{"ticker": "ACME", "digest": "Unsupported claim [OTHER-1]."}]})
        }]}}]})

    monkeypatch.setattr("screener.news_digest.requests.post", post)
    records = {"ACME": [{"evidence_id": "ACME-1", "published_at_utc": "2026-10-06T17:00:00+00:00", "url": "https://news.example.com/a"}]}
    digests, status = _gemini_digests(records, "gemini")
    assert digests == {}
    assert status == "NO_VALID_DIGESTS"



def test_alpha_vantage_information_response_is_classified_without_exposing_text(monkeypatch):
    monkeypatch.setattr(
        "screener.news_digest.requests.get",
        lambda *a, **k: Response({"Information": "Invalid API key: test-secret-marker"}),
    )
    result = enrich_news_frame(pd.DataFrame({"Ticker": ["ACME"]}), alpha_key="av")

    assert result.loc[0, "News AV Status"] == "ALPHA_VANTAGE_ERROR_KEY_REJECTED"
    assert "test-secret-marker" not in result.loc[0, "News AV Status"]



def test_alpha_vantage_premium_restriction_is_classified(monkeypatch):
    monkeypatch.setattr(
        "screener.news_digest.requests.get",
        lambda *a, **k: Response({"Information": "This premium endpoint requires an upgrade."}),
    )
    result = enrich_news_frame(pd.DataFrame({"Ticker": ["ACME"]}), alpha_key="av")

    assert result.loc[0, "News AV Status"] == "ALPHA_VANTAGE_ERROR_PLAN_ACCESS"


def test_alpha_vantage_timeout_has_a_distinct_status(monkeypatch):
    def timeout(*args, **kwargs):
        raise requests.Timeout("request timed out")

    monkeypatch.setattr("screener.news_digest.requests.get", timeout)
    result = enrich_news_frame(pd.DataFrame({"Ticker": ["ACME"]}), alpha_key="av")

    assert result.loc[0, "News AV Status"] == "ALPHA_VANTAGE_ERROR_TIMEOUT"


def test_missing_api_keys_are_graceful(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network should not be called")

    monkeypatch.setattr("screener.news_digest.requests.get", fail)
    result = enrich_news_frame(pd.DataFrame({"Ticker": ["ACME"]}))
    assert result.loc[0, "News AV Status"] == "ALPHA_VANTAGE_KEY_MISSING"
    assert result.loc[0, "Daily Digest AI Status"] == "SKIPPED"
