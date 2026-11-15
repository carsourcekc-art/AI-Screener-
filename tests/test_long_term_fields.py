from datetime import date, datetime, timezone
import json

import pandas as pd
import pytest

from screener.compact import export_frame
from screener.finviz_backup import enrich_retained_finviz, map_fundamentals
from screener.finviz_export import finviz_frame
from screener.share_supply import Filing, _financing_events, enrich_share_supply


def test_public_quote_fields_keep_periods_and_existing_fallback(tmp_path):
    payload = {
        "EPS past 3/5Y": "- 13.5%",
        "Sales past 3/5Y": "7.25% -",
        "Dividend Gr. 3/5Y": "4.10% 4.51%",
        "Dividend Est.": "-",
        "Dividend TTM": "1.07 (0.30%)",
        "EPS next Y": "10.48",
        "PEG": "4.19",
        "ROIC": "71.95%",
        "Perf 3Y": "91.23%",
    }
    source = pd.DataFrame([{"Ticker": "ABC", "EPS Growth Past 3 Years": 8.5, "Price": 3}])
    calls = []

    def fetch(ticker, **kwargs):
        calls.append(ticker)
        return map_fundamentals(payload), "OK"

    result, _ = enrich_retained_finviz(source, "2026-11-11", tmp_path,
                                      current_session="2026-11-11", fetcher=fetch)
    assert calls == ["ABC"]
    assert result.at[0, "Dividend Yield Snapshot Basis"] == "Dividend TTM"
    assert result.at[0, "EPS Growth Past 3 Years"] == 8.5
    for display in (finviz_frame(result), export_frame(result, {"columns": ["Ticker", "Price"], "percent_columns": []})):
        assert display.at[0, "PEG"] == "4.19"
        assert display.at[0, "ROIC"] == "71.95%"
        assert display.at[0, "EPS Growth Past 5 Years"] == "13.50%"
        assert display.at[0, "EPS Growth Next Year"] == ""
        assert display.at[0, "Sales Growth Past 5 Years"] == ""
        assert display.at[0, "Dividend Yield"] == "0.30%"


class Response:
    status_code = 200

    def __init__(self, body):
        self.body = (body if isinstance(body, str) else json.dumps(body)).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_content(self, **kwargs):
        yield self.body


class SecFixture:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(url)
        return Response(self.routes[url])


def test_sec_cutoff_comparable_share_facts_and_dated_financing(tmp_path):
    submissions_url = "https://data.sec.gov/submissions/CIK0000000001.json"
    facts_url = "https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json"
    filing_root = "https://www.sec.gov/Archives/edgar/data/1/"
    day = "2026-11-11"
    after = "0000000001-26-000005"
    closed = "0000000001-26-000004"
    atm = "0000000001-26-000003"
    shelf = "0000000001-26-000002"
    current = "0000000001-26-000001"
    period_counts = [
        ("2026-10-31", day, 240, after),
        ("2026-09-30", "2026-11-03", 120, current),
        ("2026-06-30", "2026-08-02", 100, "0000000001-26-000010"),
        ("2026-03-31", "2026-05-02", 90, "0000000001-26-000020"),
        ("2025-09-30", "2025-11-03", 80, "0000000001-25-000001"),
        ("2025-09-30", "2026-11-03", 160, current),
    ]
    routes = {
        "https://www.sec.gov/files/company_tickers.json": {
            "0": {"ticker": "ABC", "cik_str": 1}, "1": {"ticker": "ABC-A", "cik_str": 1},
        },
        submissions_url: {"cik": "0000000001", "name": "ABC Inc.", "filings": {"recent": {
            "accessionNumber": [after, closed, atm, shelf, current],
            "form": ["8-K", "8-K", "424B5", "S-3", "10-Q"],
            "filingDate": [day, day, "2026-11-05", "2026-11-02", "2026-11-03"],
            "acceptanceDateTime": ["2026-11-11T23:00:00Z", "2026-11-11T20:00:00Z",
                                   "2026-11-05T20:00:00Z", "2026-11-02T20:00:00Z", "2026-11-03T20:00:00Z"],
            "primaryDocument": ["after.htm", "closed.htm", "atm.htm", "shelf.htm", "quarter.htm"],
            "items": ["8.01", "3.02,9.01", "", "", ""],
        }}},
        facts_url: {"cik": 1, "facts": {
            "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
                {"end": end, "filed": filed, "val": value, "accn": accession, "form": "10-Q"}
                for end, filed, value, accession in period_counts
            ]}}},
            "us-gaap": {"CommonStockDividendsPerShareDeclared": {"units": {"USD/shares": [
                {"start": "2025-01-01", "end": "2025-12-31", "filed": "2026-02-01",
                 "val": 1.2, "accn": "0000000001-26-000011", "form": "10-K"},
                {"start": "2024-01-01", "end": "2024-12-31", "filed": "2025-02-01",
                 "val": 1.0, "accn": "0000000001-25-000011", "form": "10-K"},
            ]}}},
        }},
        filing_root + closed.replace("-", "") + "/closed.htm":
            '<p>The Company closed its registered direct offering of shares of common stock.</p>'
            '<a href="ex99.htm">99.1</a>',
        filing_root + closed.replace("-", "") + "/ex99.htm":
            "<p>The Company issued and sold 1,250 shares of common stock. The Company issued warrants.</p>",
        filing_root + atm.replace("-", "") + "/atm.htm":
            "<p>Under the sales agreement, we may offer and sell up to $5 million of common stock in an "
            "at-the-market offering.</p>",
        filing_root + shelf.replace("-", "") + "/shelf.htm":
            "<p>This shelf registration statement permits offers under Rule 415 of up to $30 million.</p>",
    }
    sec = SecFixture(routes)
    rows = pd.DataFrame({"Ticker": ["ABC", "UNKNOWN", "ABC.A"]})
    fields, report = enrich_share_supply(rows, datetime(2026, 11, 11, 22, tzinfo=timezone.utc),
                                         tmp_path, sec=sec, contact="fixture@example.com")
    assert fields.at[0, "SEC Reported Shares Outstanding"] == 120
    assert fields.at[0, "Shares Outstanding Change (3 Months)"] == pytest.approx(20)
    assert fields.at[0, "Shares Outstanding Change (6 Months)"] == pytest.approx(100 / 3)
    assert fields.at[0, "Shares Outstanding Change (12 Months)"] == pytest.approx(50)
    assert fields.at[0, "Dividend Growth (1 Year)"] == pytest.approx(20)
    assert fields.at[0, "Shelf Registered Amount USD"] == 30_000_000
    assert fields.at[0, "ATM Program Amount USD"] == 5_000_000
    assert fields.at[0, "Actual Shares Issued"] == 1250
    assert fields.at[0, "Offering Completed Filing Date"] == day
    assert pd.isna(fields.at[0, "Offering Announced Filing Date"])
    assert fields.at[1, "SEC Share Facts Status"] == "CIK_UNRESOLVED"
    assert fields.at[2, "Actual Shares Issued"] == 1250
    assert sec.calls.count(submissions_url) == sec.calls.count(facts_url) == 1
    events = pd.read_csv(tmp_path / "sec_financing_events.csv")
    assert set(events["event_type"]) == {
        "OFFERING_COMPLETED", "WARRANT", "ACTUAL_ISSUANCE", "ATM_PROGRAM", "SHELF_REGISTRATION",
    }
    assert set(events["ticker"]) == {"ABC", "ABC.A"}
    assert report["status"] == "PARTIAL"
    assert report["rows"][0]["attempted_filings"] == 3
    assert report["rows"][0]["unvisited_filings"] == 0
    assert report["rows"][0]["filing_scan_reasons"] == []


def test_sec_filing_report_separates_issuer_cap_from_budget():
    cutoff = datetime(2026, 11, 11, 22, tzinfo=timezone.utc)
    filings = {str(index): Filing(f"0000000001-26-{index:06}", "S-3", date(2026, 11, 1),
                                   cutoff, f"filing{index}.htm", "") for index in range(9)}

    def read_success(url, **kwargs):
        return "<p>Nothing relevant to equity financing.</p>"

    _, capped = _financing_events(1, filings, read_success, cutoff, "ABC Inc.")
    assert capped == {"status": "PARTIAL", "candidates": 9, "attempted": 8,
                      "scanned": 8, "unvisited": 1, "reasons": ["PER_ISSUER_FILING_CAP"]}

    def read_budget(url, **kwargs):
        raise TimeoutError("SEC_BUDGET_EXHAUSTED")

    _, budgeted = _financing_events(1, filings, read_budget, cutoff, "ABC Inc.")
    assert budgeted["attempted"] == 1
    assert budgeted["scanned"] == 0
    assert budgeted["unvisited"] == 8
    assert budgeted["reasons"] == ["PER_ISSUER_FILING_CAP", "SEC_BUDGET_EXHAUSTED"]
