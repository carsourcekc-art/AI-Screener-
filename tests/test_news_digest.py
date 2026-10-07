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


def test_gemini_summarizes_only_collector_headlines_with_individual_dates(monkeypatch):
    now = datetime(2026, 10, 6, 18, tzinfo=timezone.utc)
    frame = pd.DataFrame({
        "Ticker": ["ACME"],
        "News Title": ["Acme reports quarterly results"],
        "News Title 2": ["Acme announces a new contract"],
        "News Title 3": ["Analysts update Acme estimates"],
        "News URL": ["https://news.example.com/results"],
        "News URL 2": ["https://news.example.com/contract"],
        "News URL 3": ["https://news.example.com/analysts"],
        "News Published At": ["2026-10-06T17:00:00+00:00"],
        "News Published At 2": ["2026-10-06T16:00:00+00:00"],
        "News Published At 3": ["2026-10-05T17:00:00+00:00"],
        "News Source Method": ["Ticker.get_news, Yahoo Search ticker"],
        "Daily Digest": [""],
    })
    captured = {}

    def post(*args, **kwargs):
        captured["prompt"] = kwargs["json"]["contents"][0]["parts"][0]["text"]
        return Response({"candidates": [{"content": {"parts": [{
            "text": json.dumps({"digests": [{
                "ticker": "ACME",
                "digest": "Headlines report quarterly results, a contract, and estimate changes [ACME-1] [ACME-2] [ACME-3].",
            }]})
        }]}}]})

    def no_news_fetch(*args, **kwargs):
        raise AssertionError("Gemini should use the collector headlines; no news API fetch")

    monkeypatch.setattr("screener.news_digest.requests.post", post)
    monkeypatch.setattr("screener.news_digest.requests.get", no_news_fetch)
    result = enrich_news_frame(frame, gemini_key="gemini-test", now=now)

    assert result.loc[0, "Daily Digest AI Status"] == "OK"
    assert "[ACME-3]" in result.loc[0, "Daily Digest"]
    assert result.loc[0, "News Status"] == "EXISTING_SOURCE"
    assert "https://news.example.com/results" in captured["prompt"]
    assert "https://news.example.com/contract" in captured["prompt"]
    assert "https://news.example.com/analysts" in captured["prompt"]
    assert "2026-10-05T17:00:00+00:00" in captured["prompt"]
    assert "not article text" in captured["prompt"]


def test_existing_digest_and_news_are_not_overwritten(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("existing digest should not trigger a Gemini call")

    monkeypatch.setattr("screener.news_digest.requests.post", fail)
    frame = pd.DataFrame({
        "Ticker": ["ACME"],
        "News Title": ["Existing headline"],
        "News URL": ["https://news.example.com/a"],
        "News Published At": ["2026-10-06T17:00:00+00:00"],
        "Daily Digest": ["Existing digest"],
    })
    result = enrich_news_frame(
        frame,
        gemini_key="gemini-test",
        now=datetime(2026, 10, 6, 18, tzinfo=timezone.utc),
    )
    assert result.loc[0, "News Title"] == "Existing headline"
    assert result.loc[0, "Daily Digest"] == "Existing digest"
    assert result.loc[0, "Daily Digest AI Status"] == "EXISTING_DIGEST"


def test_headlines_without_own_current_date_are_excluded(monkeypatch):
    captured = {}

    def post(*args, **kwargs):
        captured["prompt"] = kwargs["json"]["contents"][0]["parts"][0]["text"]
        return Response({"candidates": [{"content": {"parts": [{
            "text": json.dumps({"digests": [{
                "ticker": "ACME",
                "digest": "The current headline reports results [ACME-1].",
            }]})
        }]}}]})

    monkeypatch.setattr("screener.news_digest.requests.post", post)
    frame = pd.DataFrame({
        "Ticker": ["ACME"],
        "News Title": ["Current headline"],
        "News URL": ["https://news.example.com/current"],
        "News Published At": ["2026-10-06T17:00:00+00:00"],
        "News Title 2": ["Headline with no date"],
        "News URL 2": ["https://news.example.com/undated"],
        "News Published At 2": [""],
        "News Title 3": ["Old headline"],
        "News URL 3": ["https://news.example.com/old"],
        "News Published At 3": ["2026-10-01T17:00:00+00:00"],
    })
    result = enrich_news_frame(
        frame,
        gemini_key="gemini-test",
        now=datetime(2026, 10, 6, 18, tzinfo=timezone.utc),
    )
    evidence = json.loads(result.loc[0, "News Evidence JSON"])
    assert [item["title"] for item in evidence] == ["Current headline"]
    assert "Headline with no date" not in captured["prompt"]
    assert "Old headline" not in captured["prompt"]
    assert result.loc[0, "Daily Digest AI Status"] == "OK"


def test_gemini_digest_with_invalid_evidence_id_is_rejected(monkeypatch):
    def post(*args, **kwargs):
        return Response({"candidates": [{"content": {"parts": [{
            "text": json.dumps({"digests": [{
                "ticker": "ACME",
                "digest": "Unsupported claim [OTHER-1].",
            }]})
        }]}}]})

    monkeypatch.setattr("screener.news_digest.requests.post", post)
    frame = pd.DataFrame({
        "Ticker": ["ACME"],
        "News Title": ["Acme announces results"],
        "News URL": ["https://news.example.com/a"],
        "News Published At": ["2026-10-06T17:00:00+00:00"],
    })
    result = enrich_news_frame(
        frame,
        gemini_key="gemini-test",
        now=datetime(2026, 10, 6, 18, tzinfo=timezone.utc),
    )
    assert result.loc[0, "Daily Digest"] == ""
    assert result.loc[0, "Daily Digest AI Status"] == "NO_VALID_DIGESTS"


def test_missing_gemini_key_is_graceful_and_never_makes_request(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network should not be called")

    monkeypatch.setattr("screener.news_digest.requests.post", fail)
    frame = pd.DataFrame({
        "Ticker": ["ACME"],
        "News Title": ["Acme announces results"],
        "News URL": ["https://news.example.com/a"],
        "News Published At": ["2026-10-06T17:00:00+00:00"],
    })
    result = enrich_news_frame(
        frame,
        now=datetime(2026, 10, 6, 18, tzinfo=timezone.utc),
    )
    assert result.loc[0, "Daily Digest AI Status"] == "GEMINI_API_KEY_MISSING"
