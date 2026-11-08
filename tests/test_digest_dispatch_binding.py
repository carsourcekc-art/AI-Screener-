from datetime import datetime, timedelta, timezone
import json

import pandas as pd

from screener.digest_dispatch import _prepare
from screener.news_digest import _weekly_records


def test_saved_digest_keeps_original_text_and_remaps_changed_article_slot():
    cutoff = datetime(2026, 11, 2, 23, 59, 59, tzinfo=timezone.utc)
    source = {"Ticker": "AAA", "News Title": "AAA announces a new product",
              "News URL": "https://example.com/aaa-product",
              "News Published At": (cutoff - timedelta(days=2)).isoformat()}
    evidence = _weekly_records(pd.Series(source), "AAA", cutoff, 1)
    saved = {**source, "Digest 1w": "New product [AAA-1]; unverified [OTHER-1].",
             "Digest 1w Method": "gemini_headline_digest", "Digest 1w Provider": "gemini",
             "Digest 1w AI Status": "INVALID_EVIDENCE_REFERENCE",
             "Digest 1w Evidence JSON": json.dumps(evidence), "Digest 1w Cutoff": cutoff.isoformat()}

    unchanged, pending = _prepare(pd.DataFrame([saved]), cutoff)
    assert pending == {}
    assert unchanged.at[0, "Digest 1w"] == saved["Digest 1w"]
    assert unchanged.at[0, "Digest 1w Evidence JSON"] == saved["Digest 1w Evidence JSON"]

    shifted = {**saved, **{key + " 2": value for key, value in source.items() if key.startswith("News ")},
               "News Published At": (cutoff + timedelta(days=1)).isoformat()}
    rebound, pending = _prepare(pd.DataFrame([shifted]), cutoff)
    assert pending == {}
    assert rebound.at[0, "Digest 1w"] == "New product [AAA-2]; unverified [OTHER-1]."
    assert rebound.at[0, "Digest 1w Provider"] == "gemini"
    assert rebound.at[0, "Digest 1w AI Status"] == "INVALID_EVIDENCE_REFERENCE"
    assert rebound.at[0, "Daily Digest"] == rebound.at[0, "Digest 1w"]
    assert json.loads(rebound.at[0, "Digest 1w Evidence JSON"]) == _weekly_records(
        pd.Series(shifted), "AAA", cutoff, 1)
