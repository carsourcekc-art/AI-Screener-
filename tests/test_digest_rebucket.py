"""Saved extras digests survive the final news revalidation and export."""
from datetime import datetime, timedelta
import json

import pandas as pd

from screener.digest_runtime import bucket_signature, overlay_digest_fields
from screener.finviz_export import finviz_frame
from screener.news_digest import _weekly_records
from screener.news_history import bucket_fields, rebucket_news_frame
from screener.research import merge_useful


def test_csv_checkpoint_preserves_four_week_digests_and_warnings(tmp_path):
    cutoff = datetime.fromisoformat("2026-11-13T23:59:59-05:00")
    stories = [{"title": f"AAA result week {week}",
                "url": f"https://example.org/aaa/{week}",
                "source": "Finviz (public quote page)",
                "published_at": (cutoff - timedelta(days=age)).isoformat()}
               for week, age in enumerate((1, 9, 16, 23), 1)]
    base = pd.DataFrame([{"Ticker": "AAA", **bucket_fields(stories, cutoff, require_verified=False)}])
    enhanced = base.copy()
    methods = (("gemini_headline_digest", "gemini"),
               ("evidence_model_digest", "groq"),
               ("article_extract_digest", "github"),
               ("saved_source_digest", "source"))
    statuses = ("OK", "FALLBACK_SOURCE_SNIPPET", "INVALID_EVIDENCE_REFERENCE", "DIGEST_TOO_LONG")
    for week in range(1, 5):
        prefix = f"Digest {week}w"
        enhanced[prefix] = f"Week {week} result [AAA-1]"
        enhanced[prefix + " Method"] = methods[week - 1][0]
        enhanced[prefix + " Provider"] = methods[week - 1][1]
        enhanced[prefix + " AI Status"] = statuses[week - 1]
        enhanced[prefix + " Evidence JSON"] = json.dumps(
            _weekly_records(enhanced.iloc[0], "AAA", cutoff, week))
        enhanced[prefix + " Cutoff"] = cutoff.isoformat()
    enhanced["Daily Digest"] = enhanced["Digest 1w"]
    enhanced["Daily Digest Method"] = methods[0][0]
    enhanced["Daily Digest Provider"] = methods[0][1]
    enhanced["Daily Digest AI Status"] = statuses[0]

    # The production extras boundary uses CSV; empty summaries become pandas NaN.
    base.to_csv(tmp_path / "base.csv", index=False)
    enhanced.to_csv(tmp_path / "enhanced.csv", index=False)
    base = pd.read_csv(tmp_path / "base.csv")
    enhanced = pd.read_csv(tmp_path / "enhanced.csv")
    assert pd.isna(enhanced.at[0, "News Summary"])
    rebucketed = rebucket_news_frame(merge_useful(base, enhanced), cutoff)
    restored = overlay_digest_fields(rebucketed, enhanced, cutoff)
    delivery = finviz_frame(restored)

    for week in range(1, 5):
        prefix = f"Digest {week}w"
        assert bucket_signature(restored.iloc[0], cutoff, week) == bucket_signature(
            enhanced.iloc[0], cutoff, week)
        for suffix in ("", " Method", " Provider", " AI Status", " Evidence JSON", " Cutoff"):
            assert restored.at[0, prefix + suffix] == enhanced.at[0, prefix + suffix]
        assert delivery.at[0, prefix].endswith(f"Week {week} result [AAA-1]")
    assert restored.at[0, "Daily Digest"] == enhanced.at[0, "Daily Digest"]
    assert restored.at[0, "Daily Digest AI Status"] == "OK"
    assert delivery.at[0, "Digest 2w"].startswith("[Source snippet only] ")
    assert delivery.at[0, "Digest 3w"].startswith("[Unverified: missing or invalid evidence references] ")
    assert delivery.at[0, "Digest 4w"].startswith("[Over 600 characters] ")

    altered = restored.copy()
    altered.at[0, "News 3w"] = "Different dated story"
    altered.at[0, "Digest 3w"] = None
    guarded = overlay_digest_fields(altered, enhanced, cutoff)
    assert pd.isna(guarded.at[0, "Digest 3w"])
    assert guarded.at[0, "Digest 2w"] == enhanced.at[0, "Digest 2w"]
