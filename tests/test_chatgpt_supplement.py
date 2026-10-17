from copy import deepcopy
import csv
import hashlib
import json

import pytest

from screener.chatgpt_supplement import apply_file, apply_reviewed


def evidence():
    item = {"ticker": "AAA", "kind": "news", "summary": "Alpha announces a new contract",
            "url": "https://alpha.example/news/contract", "source_kind": "issuer",
            "publication_precision": "date", "published_date": "2026-10-14", "reviewed": True,
            "reviewed_by": "independent reviewer", "checked_at_utc": "2026-10-17T08:00:00Z",
            "issuer_evidence": "Alpha, ticker AAA", "publication_evidence": "October 14, 2026"}
    return {"cutoff": "2026-10-15T23:59:59-04:00", "news_window_start": "2026-10-12T00:00:00-04:00", "items": [item]}


def test_date_only_news_preserves_all_rows_and_never_fabricates_clock():
    rows = [{"Ticker": "AAA", "News Title": "", "Price": "0"}, {"Ticker": "BBB", "News Title": "Existing"}]
    out, report = apply_reviewed(rows, evidence())
    assert len(out) == 2 and out[0]["Price"] == "0" and out[1] == rows[1]
    assert out[0]["News Published At"] == "" and "time unavailable" in out[0]["News Time"]
    assert out[0]["News Publication Precision"] == "date" and out[0]["News Age (Hours)"] == ""
    assert report["news_added"] == 1 and not report["rejected"]
    assert rows[0]["News Title"] == ""  # Original in-memory rows also preserved.


@pytest.mark.parametrize("changes", [
    {"published_date": "2026-10-16"}, {"published_date": "2026-10-11"}, {"reviewed": False},
    {"url": "https://tipranks.com/news/example"}, {"url": "https://127.0.0.1/news"},
    {"publication_precision": "timestamp", "published_at": "2026-10-14T12:00:00"},
    {"issuer_evidence": ""}, {"source_kind": "calendar_estimate"},
])
def test_invalid_or_unverified_candidates_cannot_fill_stock_fields(changes):
    data = evidence()
    data["items"][0].update(changes)
    out, report = apply_reviewed([{"Ticker": "AAA", "News Title": ""}], data)
    assert out[0]["News Title"] == "" and len(report["rejected"]) == 1


def test_earnings_call_basis_is_preserved_instead_of_claiming_results_release():
    data = evidence()
    data["items"][0].update(kind="earnings_date", value="2026-10-29", confirmation="issuer_confirmed", event_basis="earnings_call")
    out, report = apply_reviewed([{"Ticker": "AAA", "Earnings Date": ""}], data)
    assert out[0]["Earnings Date"] == "2026-10-29"
    assert out[0]["Earnings Date Event Basis"] == "earnings_call"
    assert report["earnings_dates_added"] == 1
    data["items"][0]["confirmation"] = "estimated"
    assert apply_reviewed([{"Ticker": "AAA"}], data)[1]["earnings_dates_added"] == 0


def test_existing_fields_are_not_replaced():
    out, report = apply_reviewed([{"Ticker": "AAA", "News Title": "Already saved"}], evidence())
    assert out[0]["News Title"] == "Already saved" and report["news_added"] == 0


def test_updated_rows_recount_fields_and_keep_all_evidence_ids():
    data = evidence()
    news = data["items"][0]
    news["evidence_id"] = "news-1"
    data["items"].append(dict(news, kind="earnings_date", evidence_id="earnings-1", value="2026-11-01",
                              confirmation="issuer_confirmed", event_basis="results_release"))
    rows = [{"Ticker": "AAA", "News Title": "", "Earnings Date": "", "Price": 0, "Populated Field Count": 2}]
    out, _ = apply_reviewed(rows, data)
    assert out[0]["ChatGPT Supplement Evidence ID"] == "news-1 | earnings-1"
    assert out[0]["Populated Field Count"] == sum(v != "" for k, v in out[0].items() if k != "Populated Field Count")


def test_original_date_on_full_cutoff_day_is_eligible():
    data = evidence()
    data["items"][0]["published_date"] = "2026-10-15"
    out, report = apply_reviewed([{"Ticker": "AAA"}], data)
    assert report["news_added"] == 1 and out[0]["News Count 24H"] == 1


def test_original_file_hash_and_new_output_are_required(tmp_path):
    source = tmp_path / "baseline.csv"
    source.write_text("Ticker,News Title,Price\nAAA,,0\nBBB,Existing,5\n")
    original = source.read_bytes()
    data = evidence()
    data["baseline_sha256"] = hashlib.sha256(original).hexdigest()
    manifest = tmp_path / "reviewed.json"
    manifest.write_text(json.dumps(data))
    output = tmp_path / "updated.csv"
    report = apply_file(source, manifest, output)
    assert source.read_bytes() == original and report["rows_after"] == 2
    assert list(csv.DictReader(output.open()))[0]["Price"] == "0"
    with pytest.raises(ValueError, match="new output"):
        apply_file(source, manifest, output)
    data["baseline_sha256"] = "incorrect"
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="hash"):
        apply_file(source, manifest, tmp_path / "other.csv")


def test_compatibility_export_keeps_original_units_formatting_and_columns(tmp_path):
    source = tmp_path / "short.csv"
    source.write_text("Ticker,News Title,Market Cap,Change\nAAA,,8473.214976,1.25%\nBBB,Existing,50.000000,0.00%\n")
    data = evidence()
    data["baseline_sha256"] = "different-full-export-hash"
    data["compatibility_baseline_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest = tmp_path / "reviewed.json"
    manifest.write_text(json.dumps(data))
    output = tmp_path / "updated.csv"
    report = apply_file(source, manifest, output, compatibility=True)
    with output.open() as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == ["Ticker", "News Title", "Market Cap", "Change"]
        rows = list(reader)
    assert rows[0]["Market Cap"] == "8473.214976" and rows[0]["Change"] == "1.25%"
    assert rows[1] == {"Ticker": "BBB", "News Title": "Existing", "Market Cap": "50.000000", "Change": "0.00%"}
    assert report["output_columns"] == 4 and report["news_added"] == 1
