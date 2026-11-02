import csv

from screener.run_metrics import build_run_summary


def test_delivery_receipt_reports_missing_artifacts_and_weekly_coverage(tmp_path):
    rows = [{"Ticker": "AAA", "News Title": "A story", "Daily Digest": "Summary",
             "News 2w": "Older story", "Digest 2w": "", "Digest 3w": "nan"}]
    for name in ("extended.csv", "finviz.csv"):
        with (tmp_path / name).open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (tmp_path / "market_report_daily.md").write_text("Observed evidence")
    report = build_run_summary(tmp_path)
    delivered = report["feature_delivery"]
    assert delivered["weekly_news_and_digests"]["1"]["digest_rows"] == 1
    assert delivered["weekly_news_and_digests"]["2"] == {"news_rows": 1, "digest_rows": 0, "rows": 1}
    assert delivered["weekly_news_and_digests"]["3"]["digest_rows"] == 0
    assert delivered["missing_market_reports"] == ["market_report_weekly.md", "market_report_monthly.md"]
    assert delivered["primary_display"]["populated_cells"] == 4
