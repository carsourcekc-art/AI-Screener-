from datetime import datetime, timezone
import json

import pandas as pd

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


def test_missing_api_keys_are_graceful(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network should not be called")

    monkeypatch.setattr("screener.news_digest.requests.get", fail)
    result = enrich_news_frame(pd.DataFrame({"Ticker": ["ACME"]}))
    assert result.loc[0, "News Status"] == "ALPHA_VANTAGE_KEY_MISSING"
    assert result.loc[0, "Daily Digest AI Status"] == "SKIPPED"

