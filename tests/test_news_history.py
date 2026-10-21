"""Small, deterministic weekly source tests. All HTTP is a local fake."""
from datetime import datetime, timedelta, timezone
import json
import importlib.util
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from collectors.keyless_fields import merge_verified_news_fields
from collectors.news_ledger import RollingFeedResult, RollingNewsSources, verify_article
from screener.compact import export_frame
from screener.news_history import (NEWS_USER_COLUMNS, bucket_fields, bucket_for_publication,
                                   calendar_age, history_start, rebucket_news_frame)
from screener.research import atomic_frame, save_checkpoint

CUT = datetime.fromisoformat("2026-10-21T01:00:00-04:00")


def story(day, title=None, url=None):
    return {"publication_verified": True, "content": {"title": title or "Example Holdings news " + str(day),
        "pubDate": day, "canonicalUrl": {"url": url or "https://issuer.example/" + str(day)}}}


class WeeklyNewsTests(unittest.TestCase):
    def test_calendar_boundaries_and_future_actual_time(self):
        for age, expected in [(0, "News Title"), (7, "News Title"), (8, "News 2w"), (14, "News 2w"),
                              (15, "News 3w"), (21, "News 3w"), (22, "News 4w"), (28, "News 4w"), (29, None)]:
            day = (CUT.date() - timedelta(days=age)).isoformat()
            self.assertEqual(calendar_age(day, CUT), age)
            self.assertEqual(bucket_for_publication(day, CUT), expected)
        self.assertIsNone(calendar_age("2026-10-21T01:00:01-04:00", CUT))
        self.assertIsNone(calendar_age("2026-10-22", CUT))
        self.assertIsNone(calendar_age("2026-10-20T01:00:00", CUT))
        self.assertIsNone(calendar_age("unknown", CUT))
        self.assertEqual(calendar_age("2026-10-21T02:00:00Z", CUT), 1)  # Oct20 in New York.
        dst_cut = datetime.fromisoformat("2026-11-10T00:30:00-05:00")
        self.assertEqual(calendar_age("2026-11-02T23:00:00-05:00", dst_cut), 8)
        self.assertEqual(history_start(dst_cut).isoformat(), "2026-10-13T00:00:00-04:00")

    def test_latest_distinct_per_bucket_preserves_date_precision(self):
        records = [story("2026-10-20"), story("2026-10-19"), story("2026-10-13"),
                   story("2026-10-06"), story("2026-09-29"), story("2026-10-21T01:00:01-04:00")]
        records.append(story("2026-10-05", title=records[0]["content"]["title"]))
        fields = bucket_fields(records, CUT)
        self.assertEqual(fields["News Date"], "10/20/26")
        self.assertEqual(fields["News Days Old"], "1d")
        self.assertEqual(fields["News Published At"], "2026-10-20")
        self.assertEqual(fields["News 2w Days Old"], "8d")
        self.assertEqual(fields["News 3w Days Old"], "15d")
        self.assertEqual(fields["News 4w Days Old"], "22d")
        self.assertEqual(len({fields[key] for key in ("News Title", "News 2w", "News 3w", "News 4w")}), 4)
        self.assertIsNone(bucket_fields([{"content": records[0]["content"]}], CUT)["News Title"])
        partial_day = bucket_fields([story("2026-10-21")], CUT)
        self.assertIsNone(partial_day["News Title"])
        close = CUT.replace(hour=23, minute=59, second=59)
        self.assertEqual(bucket_fields([story("2026-10-21")], close)["News Date"], "10/21/26")
        unresolved = rebucket_news_frame(pd.DataFrame([{"News Title": "Day only", "News URL": "https://issuer.example/day",
                                                       "News Published At": "2026-10-21"}]), CUT).iloc[0]
        self.assertIsNone(unresolved["News Title"])
        self.assertEqual(json.loads(unresolved["News Unresolved Candidates"])[0]["reason"], "date_only_after_cutoff")
        observed = RollingFeedResult(items=(story("2026-10-21"),), successes=("verified",), status="checked")
        fields = merge_verified_news_fields({}, observed, CUT, {})
        self.assertIsNone(fields["News Title"])
        self.assertEqual(fields["News Status"], "NEWS_SOURCE_UNVERIFIED")
        self.assertEqual(fields["News Keyless Pending"], 1)
        self.assertEqual(json.loads(fields["News Unresolved Candidates"])[0]["reason"], "date_only_after_cutoff")

    def test_old_primary_migrates_and_ancillary_stays_current(self):
        existing = {"News Title": "Old offering", "News URL": "https://issuer.example/old",
                    "News Published At": "2026-10-13", "Offering/Dilution Flag": True}
        observed = RollingFeedResult(items=(story("2026-10-20", "Latest"), story("2026-10-19", "Other current")),
                                     successes=("verified",), status="checked")
        fields = merge_verified_news_fields(existing, observed, CUT, {"Offering/Dilution Flag": (["offering"], "Offering")})
        self.assertEqual(fields["News Title"], "Latest")
        self.assertEqual(fields["News Title 2"], "Other current")
        self.assertEqual(fields["News 2w"], "Old offering")
        self.assertFalse(fields["Offering/Dilution Flag"])
        shifted = rebucket_news_frame(pd.DataFrame([existing]), CUT).iloc[0]
        self.assertIsNone(shifted["News Title"])
        self.assertEqual(shifted["News 2w"], "Old offering")
        self.assertEqual(shifted["News 2w Status"], "DATED_SOURCE_HEADLINE")
        self.assertNotEqual(shifted["News Status"], "EXISTING_SOURCE")
        undated = rebucket_news_frame(pd.DataFrame([{"News Title": "Unknown time"}]), CUT).iloc[0]
        self.assertIsNone(undated["News Title"])
        self.assertEqual(json.loads(undated["News Unresolved Candidates"])[0]["reason"], "unknown_publication")

    def test_exports_blank_columns_and_checkpoint_cannot_resurrect_expired_primary(self):
        frame = pd.DataFrame([{"Ticker": "AAA"}])
        exported = export_frame(frame, {"columns": ["Ticker"], "percent_columns": []})
        self.assertTrue(set(NEWS_USER_COLUMNS) <= set(exported.columns))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "checkpoint.csv"
            old = pd.DataFrame([{"Ticker": "AAA", "News Title": "Old", "News URL": "https://issuer.example/old",
                                 "News Published At": "2026-10-13"}])
            save_checkpoint(path, old, cutoff=CUT)
            save_checkpoint(path, frame, cutoff=CUT)
            result = pd.read_csv(path, keep_default_na=False).iloc[0]
            self.assertEqual(result["News Title"], "")
            self.assertEqual(result["News 2w"], "Old")
            self.assertTrue(set(NEWS_USER_COLUMNS) <= set(result.index))
            atomic_frame(Path(temp) / "blank.csv", frame)
            self.assertTrue(set(NEWS_USER_COLUMNS) <= set(pd.read_csv(Path(temp) / "blank.csv").columns))

    def test_actual_legacy_fetch_uses_one_response_for_all_weeks(self):
        fixtures_path = Path(__file__).with_name("test_news_status.py")
        spec = importlib.util.spec_from_file_location("weekly_collector_fixtures", fixtures_path)
        fixtures = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fixtures)
        namespace = fixtures.collector_news_functions()
        namespace["TARGET_DATE"] = pd.Timestamp("2026-10-21")
        namespace["NOW_ET"] = CUT
        records = [story(day + "T12:00:00Z") for day in
                   ("2026-10-20", "2026-10-19", "2026-10-18", "2026-10-13", "2026-10-06", "2026-09-29")]
        namespace["yf"] = fixtures.news_api(records, [])
        result = namespace["fetch_recent_news"]("EX", "Example Holdings")
        self.assertEqual(result["News Date"], "10/20/26")
        self.assertEqual(result["News Title 2"], records[1]["content"]["title"])
        self.assertEqual(result["News 2w Date"], "10/13/26")
        self.assertEqual(result["News 3w Date"], "10/06/26")
        self.assertEqual(result["News 4w Date"], "09/29/26")
        self.assertEqual(result["News 2w Status"], "DATED_SOURCE_HEADLINE")

    def test_one_history_scan_cached_articles_and_35day_retention(self):
        with tempfile.TemporaryDirectory() as temp:
            rss = "https://wire.example/rss"
            days = ["2026-10-20", "2026-10-19", "2026-10-18", "2026-10-13", "2026-10-06", "2026-09-29"]
            rows = [story(day) for day in days]
            calls = []
            class Response:
                def __init__(self, content, url): self.content, self.url = content, url
                def raise_for_status(self): pass
            def getter(url, **kwargs):
                calls.append(url)
                if url == rss:
                    body = "<rss><channel>" + "".join("<item><title>" + row["content"]["title"] +
                        "</title><link>" + row["content"]["canonicalUrl"]["url"] + "</link><pubDate>" +
                        row["content"]["pubDate"] + "T12:00:00Z</pubDate></item>" for row in rows) + "</channel></rss>"
                else:
                    row = next(row for row in rows if row["content"]["canonicalUrl"]["url"] == url)
                    body = '<h1>' + row["content"]["title"] + '</h1><script type="application/ld+json">' + json.dumps({
                        "@type": "NewsArticle", "url": url, "headline": row["content"]["title"], "datePublished": row["content"]["pubDate"]}) + '</script>'
                return Response(body.encode(), url)
            source = RollingNewsSources(cache_dir=temp, cutoff=CUT, getter=getter, feeds=[("wire", rss)])
            result = source.items_for("EX", "Example Holdings")
            self.assertEqual(len(result.items), 6)  # Older buckets survive more than3 recent stories.
            self.assertEqual(len(calls), 7)
            self.assertEqual(source.items_for("EX", "Example Holdings"), result)
            self.assertEqual(len(calls), 7)
            fields = bucket_fields(result.items, CUT)
            self.assertEqual(fields["News 4w Date"], "09/29/26")
            source.state["stories"]["margin"] = story("2026-09-17")  # age34
            source.state["stories"]["expired"] = story("2026-09-15")  # age36
            source._save()
            self.assertIn("margin", source.state["stories"])
            self.assertNotIn("expired", source.state["stories"])
            calls.clear()
            next_source = RollingNewsSources(cache_dir=temp, cutoff=CUT, getter=getter, feeds=[("wire", rss)])
            self.assertEqual(len(next_source.items_for("EX", "Example Holdings").items), 6)
            self.assertEqual(calls, [rss])


if __name__ == "__main__":
    unittest.main()
