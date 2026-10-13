from datetime import datetime, timezone
from types import SimpleNamespace
import ast
from pathlib import Path
import os
import subprocess
import sys

import pandas as pd

from collectors.keyless_fields import enrich_keyless_news, merge_verified_news_fields
from collectors.news_ledger import RollingFeedResult
from collectors.news_ledger import verify_article
from collectors.news_sources import direct_issuer_title

CUTOFF = datetime(2026, 10, 13, 6, tzinfo=timezone.utc)
GROUPS = {"Offering/Dilution Flag": (["offering"], "Offering/Dilution")}


def story(title, day, url):
    return {"publication_verified": True, "content": {"title": title,
        "pubDate": f"2026-10-{day}T01:00:00Z", "canonicalUrl": {"url": url}}}


def test_new_adverse_story_pushes_valid_old_story_to_slot_two():
    existing = {"News Title": "Example Holdings earnings", "News URL": "https://publisher.example/old",
                "News Published At": "2026-10-12T00:00:00Z", "Offering/Dilution Flag": False}
    observed = RollingFeedResult(items=(story("Example Holdings offering", "13", "https://issuer.example/new"),),
                                 successes=("Verified original article",), status="checked")
    fields = merge_verified_news_fields(existing, observed, CUTOFF, GROUPS)
    assert fields["News Title"] == "Example Holdings offering"
    assert fields["News Title 2"] == "Example Holdings earnings"
    assert fields["Offering/Dilution Flag"] is True
    assert fields["News Count Lookback"] == 2


def test_no_match_in_observed_feed_is_not_a_complete_checked_zero():
    fields = merge_verified_news_fields({}, RollingFeedResult(successes=("wire",), status="no_match"), CUTOFF, GROUPS)
    assert fields["News Status"] == "NEWS_SOURCE_PARTIAL_NO_MATCH"
    assert fields["News Count Lookback"] is None


def test_expired_and_future_articles_and_unverified_items_not_inserted():
    observed = RollingFeedResult(items=(story("old", "01", "https://x.example/1"),
        story("future", "14", "https://x.example/2"), {"content": story("bad", "12", "https://x.example/3")["content"]}), status="partial")
    fields = merge_verified_news_fields({}, observed, CUTOFF, GROUPS)
    assert fields["News Title"] is None


def test_canonical_url_dedup_and_retained_adverse_alert():
    existing = {"News Title": "Existing", "News URL": "https://x.example/a?utm_source=old",
                "News Published At": "2026-10-12T01:00:00Z", "Offering/Dilution Flag": True}
    observed = RollingFeedResult(items=(story("Existing", "12", "https://x.example/a"),), status="partial")
    fields = merge_verified_news_fields(existing, observed, CUTOFF, GROUPS)
    assert fields["News Title 2"] is None
    assert fields["Offering/Dilution Flag"] is True


def test_every_current_candidate_gets_result_without_enriching_research(tmp_path):
    calls = []
    class Source:
        def items_for(self, symbol, company, website):
            calls.append(symbol)
            return RollingFeedResult(status="partial", pending=1)
    class Client:
        def report(self):
            return {"requests": 0}
    frame = pd.DataFrame([{"Yahoo Ticker": symbol, "Company": "Example Holdings", "Current Filter Match": match}
                          for symbol, match in [("ONE", True), ("TWO", True), ("RESEARCH", False)]])
    result, report = enrich_keyless_news(frame, cache_dir=tmp_path, cutoff=CUTOFF,
                                       keyword_groups=GROUPS, source=Source(), client=Client(), progress=None)
    assert calls == ["ONE", "TWO"]
    assert report["limited_or_failed"] == 2
    assert result.loc[0, "News Keyless Status"] == "partial"
    assert pd.isna(result.loc[2, "News Keyless Status"])


def test_generic_company_suffix_repair():
    assert direct_issuer_title("The St. Joe Company provides an update", "JOE", "ST JOE Co")


def test_publisher_schemeless_identity_is_bound_to_exact_fetched_host():
    payload = b'''<h1>Example Holdings reports results</h1><script type="application/ld+json">
    {"@type":"NewsArticle","headline":"Example Holdings reports results",
     "mainEntityOfPage":{"url":"publisher.example/release"},
     "datePublished":"2026-10-12T01:00:00Z"}</script>'''
    story, reason = verify_article(payload, "https://publisher.example/release", "TEST", "Example Holdings")
    assert story and not reason
    assert story["content"]["pubDate"] == "2026-10-12T01:00:00+00:00"
    wrong = payload.replace(b'publisher.example/release', b'other.example/release')
    assert verify_article(wrong, "https://publisher.example/release", "TEST", "Example Holdings")[0] is None


def test_actual_collector_connections_and_same_cutoff_guard():
    text = Path("collectors/smcolab_extended.py").read_text()
    ast.parse(text)
    assert "result_df, _news_stage_report = enrich_keyless_news(" in text
    assert "_catchup_report = run_insider_catchup(" in text
    assert "submission_filings_at_cutoff(submission_filings, SOURCE_SNAPSHOT_CUTOFF)" in text
    assert 'record.get("snapshot_cutoff") == globals().get("SOURCE_SNAPSHOT_CUTOFF_ISO")' in text


def test_expired_cached_headline_does_not_keep_a_stale_adverse_flag():
    existing = {"News Title": "Old offering", "News URL": "https://x.example/old",
                "News Published At": "2026-10-01T00:00:00Z", "Offering/Dilution Flag": True}
    fields = merge_verified_news_fields(existing, RollingFeedResult(status="partial"), CUTOFF, GROUPS)
    assert fields["Offering/Dilution Flag"] is False
    assert fields["News Title"] is None


def test_visible_slots_do_not_reduce_larger_existing_observed_counts():
    existing = {"News Title": "Existing", "News URL": "https://x.example/existing",
                "News Published At": "2026-10-13T01:00:00Z", "News Count Lookback": 12, "News Count 24H": 8}
    fields = merge_verified_news_fields(existing, RollingFeedResult(status="partial"), CUTOFF, GROUPS)
    assert fields["News Count Lookback"] == 12
    assert fields["News Count 24H"] == 8
    assert "Minimum" in fields["News Count Basis"]


def test_co_in_the_brand_is_not_removed_as_a_legal_suffix():
    assert direct_issuer_title("Co-Diagnostics announces results", "CODX", "Co-Diagnostics Inc")
    assert not direct_issuer_title("Acme Diagnostics announces results", "CODX", "Co-Diagnostics Inc")


def test_actual_collector_launches_sources_from_separate_work_directory(tmp_path):
    env = os.environ.copy()
    env["SCREENER_VERIFY_SOURCE_WIRING"] = "1"
    env["PYTHONPATH"] = os.pathsep.join(p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p and Path(p).is_absolute())
    collector = Path("collectors/smcolab_extended.py").resolve()
    result = subprocess.run([sys.executable, str(collector)], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=45)
    assert result.returncode == 0, result.stderr
    assert "Verified source connections" in result.stdout
