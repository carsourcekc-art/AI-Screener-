from datetime import datetime, timedelta, timezone

import pandas as pd

from screener.finviz_backup import enrich_retained_finviz, map_fundamentals
from screener.finviz_export import finviz_frame
from screener.news_digest import _weekly_records
from screener.news_history import bucket_fields, rebucket_news_frame


def test_financial_source_and_four_articles_each_week(tmp_path):
    cutoff = datetime(2026, 11, 11, 23, tzinfo=timezone.utc)
    articles = [{"title": f"AAA news {i}", "url": f"https://example.com/{i}",
                 "published_at": (cutoff - timedelta(days=(i // 4) * 7 + 1,
                                                      hours=i % 4)).isoformat()}
                for i in range(16)]
    financials = map_fundamentals({"EPS Q/Q": "-45.22%", "52W High": "$99.00 -3.60%",
                                   "Insider Trans": "-1.22%"})
    assert financials["EPS Growth Quarter Over Quarter"] == -45.22
    assert financials["52-Week High"] == -3.6
    assert financials["Insider Transactions"] == -1.22
    source = pd.DataFrame([{"Ticker": "AAA", "EPS Growth Quarter Over Quarter": 5,
                            "Revenue Surprise": 8}])
    def fetch(*args, **kwargs):
        return {**financials, "__news__": articles}, "OK"
    output, report = enrich_retained_finviz(source, "2026-11-11", tmp_path,
                                             current_session="2026-11-11", cutoff=cutoff,
                                             fetcher=fetch)
    assert output.at[0, "EPS Growth Quarter Over Quarter"] == -45.22
    assert output.at[0, "Revenue Surprise"] == 8
    output = rebucket_news_frame(output, cutoff)
    for week in range(1, 5):
        assert len(_weekly_records(output.iloc[0], "AAA", cutoff, week)) == 4
    delivery = finviz_frame(output)
    assert delivery.at[0, "News 4w 4"] == "AAA news 15"
    assert delivery.at[0, "News 4w 4 URL"] == "https://example.com/15"
    assert report["attempted"] == 1


def test_bucket_selection_retains_four_distinct_stories():
    cutoff = datetime(2026, 11, 11, 23, tzinfo=timezone.utc)
    stories = [{"title": f"Company news {i}", "url": f"https://example.org/{i}",
                "published_at": (cutoff - timedelta(hours=i+1)).isoformat()} for i in range(5)]
    fields = bucket_fields(stories, cutoff, require_verified=False)
    assert fields["News Title 4"] == "Company news 3"
    assert "News Title 5" not in fields
