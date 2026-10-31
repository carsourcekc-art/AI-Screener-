"""Check installed imports and delivery helpers before any source requests."""
from datetime import datetime, timezone

import pandas as pd

from screener.issuer_matching import direct_issuer_title
from screener.news_history import rebucket_news_frame
from preserve_research_outputs import preserve
from publish_research_outputs import publish


def main():
    if not callable(preserve) or not callable(publish):
        raise RuntimeError("Source delivery helpers unavailable")
    if not direct_issuer_title("Intuitive Machines announces results", "LUNR", "Intuitive Machines Inc."):
        raise RuntimeError("Issuer matcher rejected a clear company headline")
    frame = pd.DataFrame([{"Ticker": "ACRE", "Company": "Ares Commercial Real Estate",
        "News Title": "Franklin BSP (FBRT) reports earnings",
        "News URL": "https://example.com/story", "News Published At": "2026-10-29T12:00:00Z"}])
    checked = rebucket_news_frame(frame, datetime(2026, 10, 30, tzinfo=timezone.utc))
    if pd.notna(checked.iloc[0]["News Title"]):
        raise RuntimeError("Issuer check kept unrelated company news")
    print("Installed news checks and source delivery helpers are available; no provider calls made")


if __name__ == "__main__":
    main()
