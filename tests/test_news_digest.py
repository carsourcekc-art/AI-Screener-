from datetime import datetime, timezone
import json

import pandas as pd

from screener.news_digest import enrich_news_frame


def test_date_only_source_can_feed_digest_without_inventing_a_timestamp():
    from screener.news_digest import _headline_records
    row = pd.Series({"News Title": "Alpha announces results date", "News URL": "https://alpha.example/news",
                     "News Published Date": "2026-10-14", "News Publication Precision": "date"})
    cutoff = datetime.fromisoformat("2026-10-15T23:59:59-04:00")
    records = _headline_records(row, "AAA", cutoff)
    assert records[0]["published_date"] == "2026-10-14"
    assert records[0]["publication_precision"] == "date" and "published_at_utc" not in records[0]
    row["News Published Date"] = "2026-10-15"
    assert _headline_records(row, "AAA", cutoff)
    assert not _headline_records(row, "AAA", datetime.fromisoformat("2026-10-15T15:00:00-04:00"))
    row["News Published Date"] = "2026-10-10"
    assert not _headline_records(row, "AAA", cutoff)
    row["News Published Date"] = ""
    assert not _headline_records(row, "AAA", cutoff)


def test_date_only_records_can_be_batched_with_timestamped_records(monkeypatch):
    from screener import news_digest
    monkeypatch.setattr(news_digest, "_gemini_digest_batch", lambda group, key: ({s: "Summary" for s, _ in group}, "OK"))
    digests, statuses, _ = news_digest._gemini_digests({"AAA": [{"published_date": "2026-10-14"}],
        "BBB": [{"published_at_utc": "2026-10-15T12:00:00+00:00"}]}, "fake")
    assert set(digests) == {"AAA", "BBB"} and set(statuses.values()) == {"OK"}


def test_transient_server_failure_retries_once_within_four_call_budget(monkeypatch):
    from types import SimpleNamespace
    import requests
    from screener import news_digest
    calls = []
    sleeps = []
    records = {f'T{i}': [{'evidence_id': f'T{i}-1', 'published_at_utc': '2026-10-09T17:00:00Z'}]
               for i in range(4)}
    monkeypatch.setattr(news_digest, 'MAX_GEMINI_TICKERS', 1)
    monkeypatch.setattr(news_digest.time, 'sleep', sleeps.append)

    def batch(grouped, key):
        calls.append(grouped[0][0])
        if len(calls) == 1:
            raise requests.HTTPError(response=SimpleNamespace(status_code=503))
        return {grouped[0][0]: 'Supported summary'}, 'OK'

    monkeypatch.setattr(news_digest, '_gemini_digest_batch', batch)
    digests, statuses, overall = news_digest._gemini_digests(records, 'test')
    assert calls == ['T0', 'T0', 'T1', 'T2']
    assert sleeps == [2]
    assert statuses == {'T0': 'OK', 'T1': 'OK', 'T2': 'OK', 'T3': 'AI_INPUT_LIMIT'}
    assert len(digests) == 3 and overall == 'PARTIAL'


def test_persistent_server_failure_stops_after_one_retry_per_batch(monkeypatch):
    from types import SimpleNamespace
    import requests
    from screener import news_digest
    calls = []
    monkeypatch.setattr(news_digest.time, 'sleep', lambda seconds: None)

    def fail(*args):
        calls.append(1)
        raise requests.HTTPError(response=SimpleNamespace(status_code=503))

    monkeypatch.setattr(news_digest, '_gemini_digest_batch', fail)
    result, statuses, overall = news_digest._gemini_digests(
        {'TEST': [{'published_at_utc': '2026-10-09T17:00:00Z'}]}, 'test')
    assert len(calls) == 2
    assert result == {} and statuses == {'TEST': 'GEMINI_ERROR_503'}
    assert overall == 'GEMINI_ERROR_503'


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


def _bulk_news_frame(count, oversized_ticker=None):
    rows = []
    for index in range(count):
        ticker = f"T{index:03d}"
        suffix = "x" * 61_000 if ticker == oversized_ticker else "headline"
        rows.append({
            "Ticker": ticker,
            "News Title": f"Current {suffix}",
            "News URL": f"https://news.example.com/{suffix}",
            "News Published At": "2026-10-06T17:00:00+00:00",
        })
    return pd.DataFrame(rows)


def _response_for_prompt(kwargs):
    prompt = kwargs["json"]["contents"][0]["parts"][0]["text"]
    evidence = json.loads(prompt.split("Headline evidence JSON:\n", 1)[1])
    digests = [{
        "ticker": item["ticker"],
        "digest": f"A dated headline is available [{item['headlines'][0]['evidence_id']}].",
    } for item in evidence]
    return Response({"candidates": [{"content": {"parts": [{
        "text": json.dumps({"digests": digests})
    }]}}]})


def test_118_tickers_are_summarized_in_three_bounded_requests(monkeypatch):
    captured_sizes = []

    def post(*args, **kwargs):
        prompt = kwargs["json"]["contents"][0]["parts"][0]["text"]
        evidence = json.loads(prompt.split("Headline evidence JSON:\n", 1)[1])
        captured_sizes.append(len(evidence))
        return _response_for_prompt(kwargs)

    monkeypatch.setattr("screener.news_digest.requests.post", post)
    result = enrich_news_frame(
        _bulk_news_frame(118), gemini_key="gemini-test",
        now=datetime(2026, 10, 6, 18, tzinfo=timezone.utc),
    )
    assert captured_sizes == [40, 40, 38]
    assert (result["Daily Digest AI Status"] == "OK").all()
    assert result["Daily Digest"].str.len().gt(0).all()


def test_later_batch_failure_preserves_other_batch_successes(monkeypatch):
    calls = 0

    def post(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("mocked later-batch failure")
        return _response_for_prompt(kwargs)

    monkeypatch.setattr("screener.news_digest.requests.post", post)
    result = enrich_news_frame(
        _bulk_news_frame(118), gemini_key="gemini-test",
        now=datetime(2026, 10, 6, 18, tzinfo=timezone.utc),
    )
    assert calls == 3
    assert (result.iloc[:40]["Daily Digest AI Status"] == "OK").all()
    assert (result.iloc[40:80]["Daily Digest AI Status"] == "GEMINI_ERROR_RUNTIMEERROR").all()
    assert result.iloc[40:80]["Daily Digest"].eq("").all()
    assert (result.iloc[80:]["Daily Digest AI Status"] == "OK").all()
    assert result.iloc[80:]["Daily Digest"].str.len().gt(0).all()


def test_character_limit_splits_before_ticker_limit(monkeypatch):
    input_lengths = []

    def post(*args, **kwargs):
        prompt = kwargs["json"]["contents"][0]["parts"][0]["text"]
        data = prompt.split("Headline evidence JSON:\n", 1)[1]
        input_lengths.append(len(data))
        return _response_for_prompt(kwargs)

    monkeypatch.setattr("screener.news_digest.requests.post", post)
    monkeypatch.setattr("screener.news_digest.MAX_GEMINI_INPUT_CHARS", 400)
    result = enrich_news_frame(
        _bulk_news_frame(3), gemini_key="gemini-test",
        now=datetime(2026, 10, 6, 18, tzinfo=timezone.utc),
    )
    assert 2 <= len(input_lengths) <= 3
    assert all(length <= 400 for length in input_lengths)
    assert (result["Daily Digest AI Status"] == "OK").all()


def test_oversized_ticker_is_skipped_with_explicit_status(monkeypatch):
    captured = []

    def post(*args, **kwargs):
        prompt = kwargs["json"]["contents"][0]["parts"][0]["text"]
        captured.append(json.loads(prompt.split("Headline evidence JSON:\n", 1)[1]))
        return _response_for_prompt(kwargs)

    monkeypatch.setattr("screener.news_digest.requests.post", post)
    frame = _bulk_news_frame(2, oversized_ticker="T000")
    result = enrich_news_frame(
        frame, gemini_key="gemini-test",
        now=datetime(2026, 10, 6, 18, tzinfo=timezone.utc),
    )
    assert len(captured) == 1
    assert [item["ticker"] for item in captured[0]] == ["T001"]
    assert result.loc[0, "Daily Digest AI Status"] == "AI_INPUT_LIMIT"
    assert result.loc[0, "Daily Digest"] == ""
    assert result.loc[1, "Daily Digest AI Status"] == "OK"


def test_ticker_limit_stops_after_four_batches_with_explicit_status(monkeypatch):
    calls = 0

    def post(*args, **kwargs):
        nonlocal calls
        calls += 1
        return _response_for_prompt(kwargs)

    monkeypatch.setattr("screener.news_digest.requests.post", post)
    monkeypatch.setattr("screener.news_digest.MAX_GEMINI_TICKERS", 1)
    monkeypatch.setattr("screener.news_digest.MAX_GEMINI_BATCHES", 4)
    result = enrich_news_frame(
        _bulk_news_frame(6), gemini_key="gemini-test",
        now=datetime(2026, 10, 6, 18, tzinfo=timezone.utc),
    )
    assert calls == 4
    assert (result.iloc[:4]["Daily Digest AI Status"] == "OK").all()
    assert (result.iloc[4:]["Daily Digest AI Status"] == "AI_INPUT_LIMIT").all()


def test_current_candidates_keep_digest_budget_in_broad_archive(monkeypatch):
    import screener.news_digest as module
    observed = []
    monkeypatch.setattr(module, 'MAX_GEMINI_TICKERS', 2)
    monkeypatch.setattr(module, 'MAX_GEMINI_BATCHES', 1)
    def batch(grouped, key):
        observed.append([symbol for symbol, _ in grouped])
        return {symbol: 'Dated evidence [' + articles[0]['evidence_id'] + ']'
                for symbol, articles in grouped}, 'OK'
    monkeypatch.setattr(module, '_gemini_digest_batch', batch)
    records = {
        'RESEARCH1': [{'published_at_utc': '2026-10-07T22:00:00Z', 'evidence_id': 'RESEARCH1-1'}],
        'RESEARCH2': [{'published_at_utc': '2026-10-07T21:00:00Z', 'evidence_id': 'RESEARCH2-1'}],
        'CURRENT1': [{'published_at_utc': '2026-10-07T18:00:00Z', 'evidence_id': 'CURRENT1-1'}],
        'CURRENT2': [{'published_at_utc': '2026-10-07T17:00:00Z', 'evidence_id': 'CURRENT2-1'}],
    }
    digests, statuses, _ = module._gemini_digests(records, 'test-only', {'CURRENT1', 'CURRENT2'})
    assert observed == [['CURRENT1', 'CURRENT2']]
    assert set(digests) == {'CURRENT1', 'CURRENT2'}
    assert statuses['RESEARCH1'] == statuses['RESEARCH2'] == 'AI_INPUT_LIMIT'
