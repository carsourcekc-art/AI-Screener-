"""Small offline fixtures for dated weekly imports and immutable ownership."""
from datetime import datetime, timedelta
import csv
import hashlib
import json

import pytest

from screener.chatgpt_supplement import (apply_file, apply_reviewed, news_contract_metadata,
                                         validate_news_contract)
from screener.full_run import prepare, finalize, verify_saved
from screener.parallel_research import make_plan, merge_shards
from test_chatgpt_supplement import evidence as historical_evidence

CUTOFF = "2026-10-21T12:00:00-04:00"


def weekly_evidence(*ages):
    data = historical_evidence()
    item = data["items"][0]
    data.update(cutoff=CUTOFF, **news_contract_metadata(CUTOFF))
    data["items"] = [dict(item, published_date=(datetime.fromisoformat(CUTOFF).date() - timedelta(days=age)).isoformat(),
                          summary=f"Publication age {age}", url=f"https://alpha.example/news/age-{age}",
                          evidence_id=f"age-{age}") for age in ages]
    return data


@pytest.mark.parametrize("age,field", [(0,"News Title"),(7,"News Title"),(8,"News 2w"),(14,"News 2w"),
                                        (15,"News 3w"),(21,"News 3w"),(22,"News 4w"),(28,"News 4w")])
def test_calendar_boundaries_are_assigned_by_original_date(age, field):
    out, report = apply_reviewed([{"Ticker":"AAA"}], weekly_evidence(age))
    assert report["applied"][0]["field"] == field
    prefix = "News" if field == "News Title" else field
    assert out[0][prefix + " Days Old"] == f"{age}d"
    assert out[0][prefix + " Date"] == (datetime.fromisoformat(CUTOFF) - timedelta(days=age)).strftime("%m/%d/%y")
    if field != "News Title":
        assert not out[0].get("News Title")


def test_newest_allowed_item_per_bucket_and_existing_current_are_preserved():
    data = weekly_evidence(14, 8, 21, 15, 28, 22, 1)
    out, report = apply_reviewed([{"Ticker":"AAA", "News Title":"Saved valid current headline"}], data)
    assert out[0]["News Title"] == "Saved valid current headline"
    assert [out[0][f"News {week}w"] for week in (2,3,4)] == ["Publication age 8", "Publication age 15", "Publication age 22"]
    assert report["news_added"] == 3


def test_same_story_cannot_fill_four_weeks_and_valid_other_stories_continue():
    data = weekly_evidence(1,8,15,22,9)
    for item, suffix in zip(data["items"][:4], ("", "/?utm_source=feed", "#section", "?fbclid=tracking")):
        item["url"] = "https://alpha.example/news/same-story" + suffix
    out, report = apply_reviewed([{"Ticker":"AAA"}], data)
    assert report["news_added"] == 2
    assert out[0]["News Title"] == "Publication age 1" and out[0]["News 2w"] == "Publication age 9"
    assert not out[0].get("News 3w") and not out[0].get("News 4w")
    assert {item["field"] for item in report["rejected"]} == {"News 2w", "News 3w", "News 4w"}
    assert all("Same source story" in item["reason"] for item in report["rejected"])
    baseline = {"Ticker":"AAA", "News Title":"Saved headline", "News URL":"https://alpha.example/news/same-story/?gclid=ad"}
    saved_out, saved_report = apply_reviewed([baseline], weekly_evidence(8))
    # A different URL is a distinct original source, even with a generic summary.
    assert saved_report["news_added"] == 1
    candidate = weekly_evidence(8)
    candidate["items"][0]["url"] = "https://alpha.example/news/same-story#heading"
    saved_out, saved_report = apply_reviewed([baseline], candidate)
    assert saved_out[0] == baseline and saved_report["news_added"] == 0
    assert saved_report["rejected"][0]["field"] == "News 2w"


@pytest.mark.parametrize("changes", [{"field":"News Title"}, {"published_date":"2026-09-22"},
    {"publication_precision":"timestamp", "published_at":"2026-10-21T17:00:00Z"}])
def test_old_current_label_outside_history_and_future_timestamp_are_rejected(changes):
    data = weekly_evidence(8)
    data["items"][0].update(changes)
    out, report = apply_reviewed([{"Ticker":"AAA"}], data)
    assert report["news_added"] == 0 and len(report["rejected"]) == 1
    assert not out[0].get("News Title")


def test_explicit_weekly_kind_and_field_match_validated_date():
    data = weekly_evidence(9)
    data["items"][0]["field"] = "News 2w"
    assert apply_reviewed([{"Ticker":"AAA"}], data)[1]["applied"][0]["field"] == "News 2w"
    data["items"][0]["kind"] = "field_value"
    assert apply_reviewed([{"Ticker":"AAA"}], data)[1]["rejected"]


def test_legacy_import_still_uses_its_exact_saved_window():
    data = historical_evidence()
    assert validate_news_contract(data) == 1
    data["items"][0]["published_date"] = "2026-10-10"
    assert apply_reviewed([{"Ticker":"AAA"}], data)[1]["rejected"]


def test_both_export_formats_include_weekly_dates_ages_and_keep_source_bytes(tmp_path):
    source = tmp_path / "source.csv"
    source.write_text("Ticker,News Title,Price\nAAA,,1.00\n")
    original = source.read_bytes()
    data = weekly_evidence(1,8,15,22)
    digest = hashlib.sha256(original).hexdigest()
    data.update(baseline_sha256=digest, compatibility_baseline_sha256=digest)
    evidence_path = tmp_path / "evidence.json"
    evidence_path.write_text(json.dumps(data))
    for compatibility in (False, True):
        output = tmp_path / f"output-{compatibility}.csv"
        apply_file(source, evidence_path, output, compatibility=compatibility)
        row = list(csv.DictReader(output.open()))[0]
        assert [row[name] for name in ("News Days Old", "News 2w Days Old", "News 3w Days Old", "News 4w Days Old")] == ["1d","8d","15d","22d"]
        assert row["Price"] == "1.00"
    assert source.read_bytes() == original


def test_new_queue_contract_and_partial_work_stay_pending(tmp_path):
    root = tmp_path / "run"
    root.mkdir()
    for name in ("extended.csv", "screener.csv"):
        (root / name).write_text("Ticker,News Title,Earnings Date,Revenue Surprise %,EPS Growth This Year,LT Debt/Equity\nAAA,,2026-11-01,1,1,1\n")
    contract = prepare(root, CUTOFF, coverage_policy_version=1)
    assert contract["news_contract_version"] == 2 and contract["queued_fields"] == 4
    data = json.loads((root / "chatgpt_evidence_template.json").read_text())
    data["items"] = weekly_evidence(8)["items"]
    evidence_path, log_path = tmp_path / "evidence.json", tmp_path / "log.json"
    evidence_path.write_text(json.dumps(data))
    log_path.write_text(json.dumps({"run_id": "run", "baseline_sha256": data["baseline_sha256"],
        "attempts": [{"ticker":"AAA", "field":"News 2w", "outcome":"verified", "reason":"Reviewed source",
                      "checked_at_utc":"2026-10-22T00:00:00Z"}],
        "plugin_checks": [{"name":"offline fixture", "calls":1, "status":"used"}]}))
    output = tmp_path / "reviewed"
    result = finalize(root, evidence_path, log_path, output)
    assert not result["research_complete"]
    assert result["pending_fields"] == [("AAA","News 3w"),("AAA","News 4w"),("AAA","News Title")]
    assert verify_saved(output, "a" * 40)["news_contract_version"] == 2
    # Even a rehashed saved artifact cannot silently downgrade calendar contracts.
    approved = json.loads((output / "approved_evidence.json").read_text())
    approved["primary_news_window_days"] = 4
    (output / "approved_evidence.json").write_text(json.dumps(approved))
    manifest = json.loads((output / "manifest.json").read_text())
    manifest["approved_evidence.json"] = hashlib.sha256((output / "approved_evidence.json").read_bytes()).hexdigest()
    (output / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="explicit 28-day"):
        verify_saved(output, "a" * 40)


def test_multiweek_merge_owns_each_bucket_and_preserves_one_real_receipt():
    data = weekly_evidence(14,8,15)
    data.update(baseline_sha256="a" * 64, compatibility_baseline_sha256="b" * 64)
    queue = {"cutoff":CUTOFF, **news_contract_metadata(CUTOFF),
             "baseline_hashes":{"extended.csv":"a" * 64, "screener.csv":"b" * 64},
             "rows":[{"ticker":"AAA", "missing_fields":["News 2w","News 3w"]}]}
    plan = make_plan(queue, data, "run", workers=1)
    checkpoint = {"run_id":"run", "plan_digest":plan["plan_digest"], "shard_id":"batch-01", "revision":1,
                  "items":data["items"], "attempts":[], "source_checks":[{
                      "ticker":"AAA", "field":"News 2w", "fields":["News 2w","News 3w"]}]}
    result = merge_shards(plan, data, [checkpoint])
    assert len(result["evidence"]["items"]) == 2
    assert result["evidence"]["items"][0]["summary"] == "Publication age 8"
    assert len(result["research_log"]["source_checks"]) == 1
    assert result["research_log"]["cutoff"] == CUTOFF
    assert not result["report"]["ready_for_import"]
    checkpoint["source_checks"][0]["fields"].append("News 4w")
    with pytest.raises(ValueError, match="receipt fields scope"):
        merge_shards(plan, data, [checkpoint])
