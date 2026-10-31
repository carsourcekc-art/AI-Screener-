from datetime import datetime, timezone
import gzip
import json

import pandas as pd

from screener.research import discovery_values, retain_research_rows, merge_useful
from screener.bulk_prices import recheck_saved_bars
from screener.news_history import rebucket_news_frame
from collectors.news_sources import direct_issuer_title


def test_newer_discovery_quote_does_not_erase_completed_session_prices():
    record = {"status": "COMPLETE", "session": "2026-10-29", "reported_total": 1, "quotes": [{"symbol": "ABG", "shortName": "Asbury Automotive Group",
        "exchange": "NMS", "regularMarketPrice": 300, "regularMarketVolume": 500,
        "regularMarketTime": int(pd.Timestamp("2026-10-30T16:00:00Z").timestamp())}],
        "source": "Yahoo", "collected_utc": "2026-10-30T18:00:00Z"}
    base = discovery_values(record, "2026-10-29")
    assert base.iloc[0]["Source Quote Price"] == 300
    assert base.iloc[0]["Data Date"] == ""
    collected = pd.DataFrame([dict(Ticker="ABG", Price=290, Volume=1000,
        Open=280, High=295, Low=275, **{"Prev Close": 285, "Change": 1.75, "Data Date": "2026-10-29"})])
    result = retain_research_rows(base, collected, "2026-10-29").iloc[0]
    assert result["Price"] == 290 and result["Volume"] == 1000
    assert result["Data Date"] == "2026-10-29"


def test_old_history_still_cannot_replace_a_valid_newer_price():
    result = merge_useful(pd.DataFrame([{"Ticker":"ABG", "Price":300, "Data Date":"2026-10-30"}]),
        pd.DataFrame([{"Ticker":"ABG", "Price":290, "Data Date":"2026-10-29"}]))
    assert result.iloc[0]["Price"] == 300


def test_saved_alpaca_bar_rechecked_without_fetch_or_wrong_day_acceptance(tmp_path):
    path = tmp_path / "bars.json.gz"
    with gzip.open(path, "wt") as handle:
        json.dump({"session":"2026-10-29", "bars":{"ABG":{"bar":
            {"t":"2026-10-29T04:00:00Z", "c":290, "v":1000, "vw":289}}}}, handle)
    report = {"accepted":[], "requested_symbols":1, "rejected":{"ABG":"NO_FRESH_COMPARISON_QUOTE"}}
    frame = pd.DataFrame([{"Ticker":"ABG", "Yahoo Ticker":"ABG", "Price":290,
                           "Volume":1000,"Data Date":"2026-10-29"}])
    result = recheck_saved_bars(frame, path, report, "2026-10-29")
    assert result["accepted_symbols"] == 1 and result["status"] == "COMPLETE"
    assert report["accepted"] == []
    frame["Data Date"] = "2026-10-30"
    assert recheck_saved_bars(frame, path, report, "2026-10-29")["accepted_symbols"] == 0


def test_misleading_company_names_and_related_company_articles_are_rejected():
    assert not direct_issuer_title("Noida plan to allot plots for farmers", "ALLT", "Allot Ltd.")
    assert not direct_issuer_title("Orioles introduce Jared Banner", "BANR", "Banner Corporation")
    assert not direct_issuer_title("Franklin BSP (FBRT) reports earnings", "ACRE", "Ares Commercial Real Estate")
    assert direct_issuer_title("Allot (NASDAQ: ALLT) reports earnings", "ALLT", "Allot Ltd.")
    assert direct_issuer_title("Intuitive Machines announces financial results", "LUNR", "Intuitive Machines Inc.")


def test_final_revalidation_clears_wrong_news_and_its_digest():
    frame = pd.DataFrame([{"Ticker":"ACRE", "Company":"Ares Commercial Real Estate", 
        "News Title":"Franklin BSP (FBRT) reports earnings", "News URL":"https://example.com/story",
        "News Published At":"2026-10-28T12:00:00Z", "Daily Digest":"Wrong company summary"}])
    result = rebucket_news_frame(frame, datetime(2026,10,30,tzinfo=timezone.utc)).iloc[0]
    assert pd.isna(result["News Title"]) and pd.isna(result["Daily Digest"])
    assert "Franklin" in result["News Rejected Associations"]
