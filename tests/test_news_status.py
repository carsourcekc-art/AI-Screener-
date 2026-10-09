import unittest
import ast
import builtins
from datetime import datetime, time
import os
from pathlib import Path
import re
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from collectors.news_status import NewsAttempts, no_evidence_ai_status


class NewsStatusTests(unittest.TestCase):
    def test_all_sources_failed_does_not_emit_zero(self):
        attempts = NewsAttempts()
        for method in ["Ticker.get_news", "Ticker.news", "Yahoo Search ticker"]:
            attempts.failure(method)
        result = attempts.fields()
        self.assertEqual(result["News Status"], "NEWS_SOURCE_FAILED")
        self.assertIsNone(result["News Count Lookback"])
        self.assertIsNone(result["News Count 24H"])
        self.assertIn("FAILED:Ticker.news", result["News Source Method"])

    def test_successful_empty_feeds_are_observed_zero(self):
        attempts = NewsAttempts()
        attempts.success("Ticker.get_news", [])
        attempts.success("Yahoo Search ticker", [])
        result = attempts.fields()
        self.assertEqual(result["News Status"], "NO_QUALIFYING_NEWS")
        self.assertEqual(result["News Count Lookback"], 0)
        self.assertEqual(result["News Count 24H"], 0)

    def test_mixed_empty_success_and_failure_is_unknown(self):
        attempts = NewsAttempts()
        attempts.success("Ticker.get_news", [])
        attempts.failure("Yahoo Search ticker")
        self.assertEqual(attempts.fields()["News Status"], "NEWS_SOURCE_PARTIAL_NO_MATCH")
        self.assertIsNone(attempts.fields()["News Count Lookback"])

    def test_valid_partial_evidence_retains_observed_counts(self):
        attempts = NewsAttempts()
        attempts.success("Ticker.get_news", [{"title": "Issuer results"}])
        attempts.failure("Yahoo Search ticker")
        result = attempts.fields(2, 1)
        self.assertEqual(result["News Status"], "EXISTING_SOURCE_PARTIAL")
        self.assertEqual(result["News Count Lookback"], 2)
        self.assertEqual(result["News Count 24H"], 1)

    def test_complete_observation_retains_counts(self):
        attempts = NewsAttempts()
        attempts.success("Ticker.get_news", [{"title": "Issuer results"}])
        self.assertEqual(attempts.fields(3, 2)["News Status"], "EXISTING_SOURCE")

    def test_disabled_and_unattempted_are_unknown(self):
        self.assertEqual(NewsAttempts(False).fields()["News Status"], "NEWS_DISABLED")
        self.assertIsNone(NewsAttempts(False).fields()["News Count 24H"])
        self.assertEqual(NewsAttempts().fields()["News Status"], "NEWS_SOURCE_UNVERIFIED")

    def test_malformed_response_is_not_a_success(self):
        for payload in [None, {}, "", [None], ["title"]]:
            with self.subTest(payload=payload):
                attempts = NewsAttempts()
                with self.assertRaises(ValueError):
                    attempts.success("Ticker.get_news", payload)
                self.assertEqual(attempts.successes, [])

    def test_search_swallowed_malformed_response_is_not_empty_success(self):
        for response in [{}, None, {"news": None}, {"news": "invalid"}]:
            with self.subTest(response=response):
                attempts = NewsAttempts()
                with self.assertRaises(ValueError):
                    attempts.search_success("Yahoo Search ticker", SimpleNamespace(response=response, news=[]))
                self.assertEqual(attempts.successes, [])
        attempts = NewsAttempts()
        self.assertEqual(attempts.search_success("Yahoo Search ticker", SimpleNamespace(response={"news": []}, news=[])), [])

    def test_method_labels_are_deduplicated(self):
        attempts = NewsAttempts()
        attempts.success("Ticker.news", [])
        attempts.success("Ticker.news", [])
        attempts.failure("Yahoo Search ticker")
        attempts.failure("Yahoo Search ticker")
        self.assertEqual(attempts.fields()["News Source Method"], "Ticker.news, FAILED:Yahoo Search ticker")

    def test_invalid_counts_are_rejected(self):
        for count, day_count in [(-1, 0), (1, -1), (1, 2)]:
            with self.assertRaises(ValueError):
                NewsAttempts().fields(count, day_count)

    def test_ai_status_preserves_feed_unavailability(self):
        for status in ["NEWS_SOURCE_FAILED", "NEWS_SOURCE_PARTIAL_NO_MATCH", "NEWS_SOURCE_UNVERIFIED", "NEWS_DISABLED"]:
            self.assertEqual(no_evidence_ai_status(status), status)
        for status in [None, "", "NO_QUALIFYING_NEWS", "EXISTING_SOURCE", "EXISTING_SOURCE_PARTIAL"]:
            self.assertEqual(no_evidence_ai_status(status), "NO_QUALIFYING_NEWS")


def collector_news_functions():
    root = Path(__file__).resolve().parents[1]
    source = Path(os.getenv("NEWS_TEST_ROOT_PATH", str(root / "collectors/smcolab_extended.py")))
    tree = ast.parse(source.read_text())
    names = {"normalize_timestamp", "news_company_alias", "parse_news_items", "fetch_recent_news", "contains_any"}
    word_names = {"OFFERING_WORDS", "FDA_WORDS", "EARNINGS_WORDS", "MA_WORDS", "CONTRACT_WORDS", "ANALYST_WORDS"}
    selected = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    selected += [node for node in tree.body if isinstance(node, ast.Assign)
                 and any(isinstance(target, ast.Name) and target.id in word_names for target in node.targets)]
    zone = ZoneInfo("America/New_York")
    ns = dict(pd=pd, np=np, re=re, datetime=datetime, dtime=time, ET=zone,
              ADD_NEWS_AND_CATALYSTS=True, NEWS_LOOKBACK_DAYS=4,
              MAX_NEWS_HEADLINES=3, TARGET_DATE=pd.Timestamp("2026-10-08"),
              NOW_ET=datetime(2026, 10, 8, 16, tzinfo=zone))
    exec(compile(ast.Module(body=selected, type_ignores=[]), "actual collector news", "exec"), ns)
    return ns


def news_api(primary, search):
    def resolve(value):
        if isinstance(value, Exception):
            raise value
        return value

    class Ticker:
        def __init__(self, symbol):
            pass

        def get_news(self, **kwargs):
            return resolve(primary)

        @property
        def news(self):
            return resolve(primary)

    def Search(*args, **kwargs):
        assert kwargs["raise_errors"] is True
        return SimpleNamespace(news=resolve(search))

    return SimpleNamespace(Ticker=Ticker, Search=Search)


def test_actual_collector_recovers_dated_issuer_feed_without_ai_or_new_info_calls():
    from unittest.mock import Mock
    from collectors.news_sources import FeedResult
    ns = collector_news_functions()
    ns['yf'] = news_api([], [])
    item = {'content': {'title': 'Acme (ACME) announces contract',
                       'canonicalUrl': {'url': 'https://issuer.example/news'},
                       'pubDate': '2026-10-08T19:00:00Z'}}
    source = SimpleNamespace(
        items_for=Mock(return_value=FeedResult((), ('Shared public RSS',))),
        issuer_items_for=Mock(return_value=FeedResult((item,), ('Issuer advertised RSS',))))
    ns['_shared_news_feeds'] = source
    ns['fundamental_cache'] = {'ACME': {'data': {'Company Website': 'https://issuer.example'}}}
    result = ns['fetch_recent_news']('ACME', 'Acme Inc.')
    assert result['News Title'] == 'Acme (ACME) announces contract'
    assert result['News URL'] == 'https://issuer.example/news'
    assert result['News Count Lookback'] == 1
    assert result['News Count 24H'] == 1
    assert 'Issuer advertised RSS' in result['News Source Method']
    source.issuer_items_for.assert_called_once_with('ACME', 'Acme Inc.', 'https://issuer.example')


def test_actual_collector_feed_recovery_failure_preserves_existing_headlines():
    from unittest.mock import Mock
    ns = collector_news_functions()
    item = {'title': 'Acme (ACME) announces contract', 'link': 'https://issuer.example/news',
            'pubDate': '2026-10-08T19:00:00Z'}
    ns['yf'] = news_api([item], [])
    ns['_shared_news_feeds'] = SimpleNamespace(items_for=Mock(side_effect=ValueError('bad feed')))
    result = ns['fetch_recent_news']('ACME', 'Acme Inc.')
    assert result['News Title'] == item['title']
    assert result['News Count Lookback'] == 1
    assert result['News Status'] == 'EXISTING_SOURCE_PARTIAL'


def test_initial_news_stage_reserves_issuer_budget_for_selected_names():
    from unittest.mock import Mock
    from collectors.news_sources import FeedResult
    ns = collector_news_functions()
    ns['yf'] = news_api([], [])
    source = SimpleNamespace(items_for=Mock(return_value=FeedResult()), issuer_items_for=Mock())
    ns['_shared_news_feeds'] = source
    ns['_issuer_news_recovery_enabled'] = False
    ns['fetch_recent_news']('ACME', 'Acme Inc.')
    source.items_for.assert_called_once()
    source.issuer_items_for.assert_not_called()


def test_news_recovery_reuses_website_from_existing_selected_enrichment_cache():
    from unittest.mock import Mock
    from collectors.news_sources import FeedResult
    ns = collector_news_functions()
    ns['yf'] = news_api([], [])
    source = SimpleNamespace(items_for=Mock(return_value=FeedResult()),
                             issuer_items_for=Mock(return_value=FeedResult()))
    ns['_shared_news_feeds'] = source
    ns['fundamental_cache'] = {'ACME': {'data': {'Company Website': None}}}
    ns['selected_cache'] = {'ACME': {'data': {'Company Website Enriched': 'https://issuer.example'}}}
    ns['fetch_recent_news']('ACME', 'Acme Inc.')
    source.issuer_items_for.assert_called_once_with('ACME', 'Acme Inc.', 'https://issuer.example')


def test_selected_enrichment_retains_website_without_an_additional_info_request():
    from unittest.mock import Mock
    tree = ast.parse((Path(__file__).resolve().parents[1] / 'collectors/smcolab_extended.py').read_text())
    names = {'fetch_selected_enrichment', 'safe_number', 'safe_percent'}
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    ticker = SimpleNamespace(get_info=Mock(return_value={'website': 'https://issuer.example'}))
    ns = {'pd': pd, 'np': np, 'math': __import__('math'), 'FMP_API_KEY': None,
          'yf': SimpleNamespace(Ticker=Mock(return_value=ticker)),
          'yahoo_earnings_retry': lambda obj: {}}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), '<actual selected enrichment>', 'exec'), ns)
    result = ns['fetch_selected_enrichment']('ACME')
    assert result['Company Website Enriched'] == 'https://issuer.example'
    ticker.get_info.assert_called_once_with()


def test_actual_collector_all_failures_leave_counts_missing():
    ns = collector_news_functions()
    ns["yf"] = news_api(RuntimeError("feed failed"), RuntimeError("search failed"))
    result = ns["fetch_recent_news"]("ACME", "Acme Inc.")
    assert result["News Status"] == "NEWS_SOURCE_FAILED"
    assert result["News Count Lookback"] is None
    assert result["News Count 24H"] is None
    assert pd.isna(result["News Title"])


def test_actual_collector_mixed_empty_and_failure_is_not_zero():
    ns = collector_news_functions()
    ns["yf"] = news_api([], RuntimeError("search failed"))
    result = ns["fetch_recent_news"]("ACME", "Acme Inc.")
    assert result["News Status"] == "NEWS_SOURCE_PARTIAL_NO_MATCH"
    assert result["News Count Lookback"] is None


def test_actual_collector_successful_empty_feed_is_observed_zero():
    ns = collector_news_functions()
    ns["yf"] = news_api([], [])
    result = ns["fetch_recent_news"]("ACME", "Acme Inc.")
    assert result["News Status"] == "NO_QUALIFYING_NEWS"
    assert result["News Count Lookback"] == 0
    assert result["News Count 24H"] == 0


def test_actual_collector_partial_success_keeps_aligned_evidence():
    ns = collector_news_functions()
    item = {"title": "Acme (ACME) announces a contract", "link": "https://issuer.example/contract",
            "pubDate": "2026-10-08T15:00:00-04:00"}
    ns["yf"] = news_api([item], RuntimeError("search failed"))
    result = ns["fetch_recent_news"]("ACME", "Acme Inc.")
    assert result["News Status"] == "EXISTING_SOURCE_PARTIAL"
    assert result["News Count Lookback"] == 1
    assert result["News Count 24H"] == 1
    assert result["News Title"] == item["title"]
    assert result["News URL"] == item["link"]
    assert result["News Published At"] == item["pubDate"]
    assert result["Contract/Partnership Flag"]


def test_digest_does_not_relabel_upstream_failure_as_no_news(monkeypatch):
    from screener.news_digest import enrich_news_frame
    monkeypatch.setattr("screener.news_digest.requests.post", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("No AI call expected")))
    statuses = ["NEWS_SOURCE_FAILED", "NEWS_SOURCE_PARTIAL_NO_MATCH", "NEWS_DISABLED", "NEWS_SOURCE_UNVERIFIED"]
    frame = pd.DataFrame({"Ticker": ["A", "B", "C", "D"], "News Status": statuses})
    result = enrich_news_frame(frame, gemini_key="unused")
    assert list(result["News Status"]) == statuses
    assert list(result["Daily Digest AI Status"]) == statuses
    assert (result["News Evidence JSON"] == "[]").all()


def test_digest_preserves_outer_collector_error_without_status():
    from screener.news_digest import enrich_news_frame
    frame = pd.DataFrame({"Ticker": ["ACME"], "News Error": ["collector failed"]})
    result = enrich_news_frame(frame)
    assert result.loc[0, "News Status"] == "NEWS_SOURCE_FAILED"
    assert result.loc[0, "Daily Digest AI Status"] == "NEWS_SOURCE_FAILED"


def test_standalone_colab_without_repo_modules_still_collects_news(monkeypatch):
    ns = collector_news_functions()
    item = {"title": "Acme (ACME) announces a contract", "link": "https://issuer.example/contract",
            "pubDate": "2026-10-08T15:00:00-04:00"}
    ns["yf"] = news_api([item], [])
    original = builtins.__import__

    def standalone_import(name, *args, **kwargs):
        if name in {"news_status", "collectors.news_status"}:
            raise ModuleNotFoundError(name)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", standalone_import)
    result = ns["fetch_recent_news"]("ACME", "Acme Inc.")
    assert result["News Title"] == item["title"]
    assert result["News Status"] == "EXISTING_SOURCE"
    assert result["News Count Lookback"] == 1


def test_standalone_helper_matches_canonical_module():
    root = Path(__file__).resolve().parents[1]
    source = Path(os.getenv("NEWS_TEST_ROOT_PATH", str(root / "collectors/smcolab_extended.py")))
    canonical = ast.parse((root / "collectors/news_status.py").read_text())
    embedded = ast.parse(source.read_text())
    canonical_class = next(n for n in ast.walk(canonical) if isinstance(n, ast.ClassDef) and n.name == "NewsAttempts")
    embedded_class = next(n for n in ast.walk(embedded) if isinstance(n, ast.ClassDef) and n.name == "NewsAttempts")
    assert ast.dump(canonical_class) == ast.dump(embedded_class)


if __name__ == "__main__":
    unittest.main()
