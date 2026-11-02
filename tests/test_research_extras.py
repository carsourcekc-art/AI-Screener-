"""Research additions must preserve useful rows and reject unverified enrichment."""
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
import requests

from screener.market_report import benchmark_changes, add_sector_strength, field_guide
from screener.research_runtime import runtime_settings
import screener.web_supplement as web

ROOT = Path(__file__).resolve().parents[1]
CUTOFF = datetime(2026, 10, 15, 23, 59, 59, tzinfo=timezone.utc)


def test_benchmarks_require_six_actual_sessions_and_ignore_future_prices():
    dates = pd.bdate_range("2026-10-08", "2026-10-15")
    complete = pd.DataFrame({"Close": [100, 101, 102, 103, 104, 110]}, index=dates)
    future = pd.DataFrame({"Close": [999]}, index=pd.to_datetime(["2026-10-16"]))
    changes = benchmark_changes({"SPY": pd.concat([complete, future]),
                                 "STALE": complete.iloc[:-1],
                                 "GAP": complete.drop(dates[2]),
                                 "DUPLICATE": pd.concat([complete, complete.iloc[-1:]]),
                                 "INFINITE": complete.assign(Close=float("inf"))}, "2026-10-15")
    assert set(changes) == {"SPY"}
    assert changes["SPY"]["day_pct"] == pytest.approx((110 / 104 - 1) * 100)
    assert changes["SPY"]["week_pct"] == pytest.approx(10)


def test_sector_comparison_and_guide_keep_unknowns_blank_and_zero_present():
    frame = pd.DataFrame({"Ticker": ["AAA", "BBB"], "Sector": ["Technology", None],
                          "Change": [2, -1], "Performance (Week)": [5, 0], "News Title": ["", None]})
    result = add_sector_strength(frame, {"XLK": {"day_pct": 1, "week_pct": 3}})
    assert result.loc[0, "Relative Strength vs Sector (Day)"] == 1
    assert result.loc[0, "Relative Strength vs Sector (Week)"] == 2
    assert pd.isna(result.loc[1, "Relative Strength vs Sector (Day)"])
    guide = field_guide(result).set_index("Exact field title")
    assert guide.loc["News Title", "Populated rows"] == 0
    assert guide.loc["Performance (Week)", "Populated rows"] == 2


def response_payload(articles, fields=(), search=True):
    output = [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(
        {"articles": articles, "field_candidates": list(fields)})}]}]
    if search:
        output.insert(0, {"type": "web_search_call", "action": {"sources": [
            {"url": "https://issuer.example/news"}, {"url": "https://www.bigdata.com/news"}]}})
    return {"output": output, "usage": {"input_tokens": 80, "output_tokens": 40}}


def test_web_search_requires_actual_search_citations_and_excludes_bigdata():
    article = {"ticker": "AAA", "url": "https://issuer.example/news"}
    response = SimpleNamespace(raise_for_status=lambda: None, json=lambda: response_payload(
        [article, {"url": "https://invented.example/news"}, {"url": "https://www.bigdata.com/news"}],
        [{"field": "LT Debt/Equity", "url": article["url"], "value": 1}]))
    calls = []
    http = SimpleNamespace(post=lambda *a, **kw: calls.append(kw) or response)
    found = web.discover("AAA", CUTOFF, api_key="fake", http=http)
    assert len(found["articles"]) == 1
    assert found["field_candidates"][0]["value"] == 1
    assert calls[0]["json"]["reasoning"] == {"effort": "low"}
    assert "bigdata.com" in calls[0]["json"]["tools"][0]["filters"]["blocked_domains"]
    assert not any("bigdata" in url for url in found["source_urls"])
    response.json = lambda: response_payload([article], search=False)
    with pytest.raises(ValueError, match="No web search"):
        web.discover("AAA", CUTOFF, api_key="fake", http=http)


class Publisher:
    def __init__(self, *, title="Alpha Holdings signs partnership", published="2026-10-14T12:00:00Z", url=None):
        self.title, self.published, self.url = title, published, url
        self.requests = 0

    def get(self, url, **_kwargs):
        self.requests += 1
        body = f'<html><h1>{self.title}</h1><meta property="article:published_time" content="{self.published}"></html>'
        return SimpleNamespace(content=body.encode(), url=self.url or url, raise_for_status=lambda: None)


def test_publisher_verification_rejects_wrong_issuer_future_and_redirects():
    row = {"Ticker": "AAA", "Company": "Alpha Holdings"}
    item = {"ticker": "AAA", "url": "https://issuer.example/news", "published_at": "2026-10-14T12:00:00Z"}
    assert web.verify_candidate(item, row, CUTOFF, Publisher())[0]
    assert web.verify_candidate(item, row, CUTOFF, Publisher(title="Other Company results"))[0] is None
    assert web.verify_candidate(item, row, CUTOFF, Publisher(published="2026-10-16T12:00:00Z"))[1] == "OUTSIDE_NEWS_WINDOW"
    assert web.verify_candidate(item, row, CUTOFF, Publisher(url="https://tipranks.com/news"))[1] == "UNREVIEWED_REDIRECT"
    assert web.verify_candidate({"url": "https://reuters.com/story"}, row, CUTOFF,
                                Publisher(url="https://unreviewed.example/story"), market=True)[1] == "UNREVIEWED_REDIRECT"


def test_web_pilot_saves_verified_news_never_applies_numeric_candidates_and_rotates(tmp_path):
    frame = pd.DataFrame({"Ticker": ["AAA", "BBB"], "Company": ["Alpha Holdings", "Beta Holdings"],
                          "News Title": [None, None], "LT Debt/Equity": [None, None]})
    calls = []
    def find(query, *_args, **_kwargs):
        calls.append(query)
        if "(AAA)" in query:
            return {"articles": [{"ticker": "AAA", "url": "https://issuer.example/news"}],
                    "field_candidates": [{"field": "LT Debt/Equity", "value": 123}], "web_search_calls": 1}
        return {"articles": [], "field_candidates": [], "web_search_calls": 1}
    checkpoints = []
    out, report = web.supplement(frame, CUTOFF, tmp_path / "out1", tmp_path / "cache",
        max_tickers=1, api_key="fake", discoverer=find, client=Publisher(), on_checkpoint=lambda f: checkpoints.append(f.copy()))
    assert out.loc[0, "News Title"] == "Alpha Holdings signs partnership"
    assert out["LT Debt/Equity"].isna().all()
    assert len(out) == len(frame) and checkpoints
    assert report["field_candidates_applied"] == 0
    calls.clear()
    out2, report2 = web.supplement(frame, CUTOFF, tmp_path / "out2", tmp_path / "cache",
        max_tickers=1, api_key="fake", discoverer=find, client=Publisher())
    assert out2.loc[0, "News Title"] == out.loc[0, "News Title"]
    assert any("(BBB)" in query for query in calls)
    assert not any("(AAA)" in query for query in calls)
    assert report2["requests"] == 1  # MARKET response was cached.


def test_web_quota_failure_stops_additional_paid_requests(tmp_path):
    frame = pd.DataFrame({"Ticker": ["AAA", "BBB"], "Company": ["Alpha", "Beta"]})
    calls = []
    def fail(*_args, **_kwargs):
        calls.append(True)
        response = requests.Response()
        response.status_code = 429
        raise requests.HTTPError(response=response)
    out, report = web.supplement(frame, CUTOFF, tmp_path / "out", tmp_path / "cache",
                                 api_key="fake", discoverer=fail)
    assert len(calls) == 1 and report["requests"] == 1
    assert out["Ticker"].tolist() == ["AAA", "BBB"]


def test_missing_openai_key_makes_no_paid_requests(tmp_path):
    def forbidden(*_a, **_k):
        raise AssertionError("No API request allowed")
    out, report = web.supplement(pd.DataFrame({"Ticker": ["AAA"]}), CUTOFF,
        tmp_path / "out", tmp_path / "cache", api_key="", discoverer=forbidden)
    assert report["status"] == "CHATGPT_HANDOFF_REQUIRED" and report["requests"] == 0
    assert len(out) == 1


def test_environment_key_cannot_enable_gpt_api_and_missing_fields_are_saved(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "present-but-never-used")
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Production must not use GPT API")
    frame = pd.DataFrame({"Ticker": ["AAA"], "Company": ["Alpha"], "News Title": [None]})
    out, report = web.supplement(frame, CUTOFF, tmp_path / "out", tmp_path / "cache", discoverer=forbidden)
    handoff = json.loads((tmp_path / "out/chatgpt_missing_fields.json").read_text())
    assert report["requests"] == 0 and report["status"] == "CHATGPT_HANDOFF_REQUIRED"
    assert handoff["automatic_gpt_api_enabled"] is False
    assert handoff["rows"][0]["ticker"] == "AAA" and "News Title" in handoff["rows"][0]["missing_fields"]
    assert out["Ticker"].tolist() == ["AAA"]


def test_gemini_still_runs_if_market_and_web_fail_and_checkpoints_rows(tmp_path):
    spec = importlib.util.spec_from_file_location("enrich_research_test", ROOT / "scripts/enrich_research.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    def fail(*_a, **_k):
        raise RuntimeError("offline")
    calls = []
    def digest(frame, **kwargs):
        calls.append(kwargs)
        return frame.assign(**{"Daily Digest": ["Evidence summary [AAA-1]"], "Daily Digest AI Status": ["OK"]})
    checkpoints = []
    out, report = module.enrich(pd.DataFrame({"Ticker": ["AAA"]}), session="2026-10-15", cutoff=CUTOFF,
        destination=tmp_path, cache_dir=tmp_path / "cache", settings=runtime_settings({}),
        benchmark_fetcher=fail, web_enricher=fail, digest_enricher=digest, market_news_collector=fail,
        on_checkpoint=lambda f: checkpoints.append(f.copy()))
    assert calls and checkpoints and out["Ticker"].tolist() == ["AAA"]
    assert report["stages"]["gemini"] == {"OK": 1}
    assert (tmp_path / "market_report.md").exists() and (tmp_path / "field_guide.csv").exists()


def test_five_year_bootstrap_is_enabled_for_research_compact_mode():
    source = (ROOT / "collectors/smcolab_extended.py").read_text()
    block = source[source.index("missing_all_time = ["):source.index("def _extract_symbol_frame(")]
    for research, expected in ((True, ["AAA"]), (False, [])):
        env = {"COMPACT_MODE": True, "RESEARCH_MODE": research, "selected_symbols": ["AAA"], "all_time_cache": {}}
        exec(compile(block, "actual_collector_range_gate", "exec"), env)
        assert env["missing_all_time"] == expected


def test_local_budgets_distinguish_public_requests_from_keyed_provider_limits():
    settings = runtime_settings({})
    assert settings["news_seconds"] == 2700
    assert settings["newsdata_request_cap"] == 200
    assert settings["news_request_limit"] == 3000
    # A lower per-run cap remains independent of the public HTTP budget.
    limited = runtime_settings({"research_runtime": {"newsdata_request_cap": 20}})
    assert limited["newsdata_request_cap"] == 20
    assert limited["news_request_limit"] == settings["news_request_limit"]
    with pytest.raises(ValueError):
        runtime_settings({"research_runtime": {"newsdata_request_cap": 201}})
    with pytest.raises(ValueError):
        runtime_settings({"research_runtime": {"news_min_interval_seconds": 0}})
