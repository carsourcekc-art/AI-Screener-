"""Offline fixtures only: no provider, model, workflow or live run is used."""
import csv
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from screener.chatgpt_supplement import apply_file
from screener.full_run import prepare, finalize, read_csv
from screener.news_digest import _headline_records, enrich_news_frame
from screener.reviewed_digest import (FILES, build_reviewed_digest_template,
                                      reviewed_digest_followup, news_signature)

CUTOFF = "2026-10-15T23:59:59-04:00"
BASELINES = {"extended.csv": "a" * 64, "screener.csv": "b" * 64}


def write_csv(path, rows, columns=None):
    columns = columns or list(dict.fromkeys(key for row in rows for key in row))
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def headline(symbol="AAA", **changes):
    row = {"Ticker": symbol, "Company": symbol + " company", "Price": "7.000000",
           "News Title": symbol + " (" + symbol + ") announces a contract", "News URL": "https://issuer.example/" + symbol,
           "News Published At": "2026-10-15T12:00:00Z", "Daily Digest": "",
           "Daily Digest AI Status": "GEMINI_ERROR_503", "Daily Digest Method": "pending",
           "News Time": "2026-10-15", "News Evidence JSON": "[]"}
    row.update(changes)
    return row


def approve(template, symbol=None):
    for entry in template["digests"]:
        if symbol and entry["ticker"] != symbol:
            continue
        entry.update(digest="A contract was announced [" + entry["ticker"] + "-1].",
                     reviewed=True, reviewed_by="offline fixture review",
                     reviewed_at_utc="2026-10-21T10:00:00Z")
    return template


class ReviewedDigestTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.stage = self.root / "stage"
        self.stage.mkdir()
        self.rows = [headline(), headline("BBB"),
                     headline("KEEP", **{"Daily Digest": "Keep existing digest"})]
        for name in FILES:
            write_csv(self.stage / name, self.rows)
        self.artifact_path = self.root / "review.json"

    def template(self, **kwargs):
        return build_reviewed_digest_template(self.stage, run_id="fixture-run", cutoff=CUTOFF,
                                              baseline_hashes=BASELINES, **kwargs)

    def apply(self, artifact, **kwargs):
        self.artifact_path.write_text(json.dumps(artifact))
        callback = reviewed_digest_followup(self.artifact_path, run_id="fixture-run",
                                             baseline_hashes=BASELINES, **kwargs)
        with patch("requests.get", side_effect=AssertionError("offline only")), patch(
                "requests.post", side_effect=AssertionError("offline only")):
            return callback(self.stage, CUTOFF, set())

    def test_accepts_all_original_missing_digests_and_preserves_existing_strings(self):
        artifact = approve(self.template())
        result = self.apply(artifact)
        self.assertEqual(result["status"], "CHATGPT_REVIEWED_OK")
        self.assertEqual(result["updated_tickers"], ["AAA", "BBB"])
        self.assertEqual(result["new_digests"], 2)
        for name in FILES:
            _, rows = read_csv(self.stage / name)
            self.assertEqual(rows[0]["Price"], "7.000000")
            self.assertEqual(rows[0]["News Title"], self.rows[0]["News Title"])
            self.assertEqual(rows[0]["Daily Digest Provider"], "chatgpt")
            self.assertEqual(rows[0]["Daily Digest Method"], "headline_only")
            self.assertEqual(rows[0]["Daily Digest AI Status"], "CHATGPT_REVIEWED_HEADLINE_ONLY")
            self.assertEqual(rows[2]["Daily Digest"], "Keep existing digest")
        self.assertFalse(result["article_verification_certified"])
        saved = json.loads((self.stage / "reviewed_digest_report.json").read_text())
        self.assertEqual(saved, result)
        self.assertEqual((self.stage / "reviewed_digest_artifact.json").read_bytes(), self.artifact_path.read_bytes())

    def test_partial_valid_rows_survive_unknown_cross_ticker_and_missing_citations(self):
        artifact = approve(self.template())
        artifact["digests"][1]["digest"] = "Wrong ticker [AAA-1]."
        artifact["digests"].append(dict(artifact["digests"][0], ticker="UNKNOWN"))
        result = self.apply(artifact)
        self.assertEqual(result["new_digests"], 1)
        self.assertEqual(result["updated_tickers"], ["AAA"])
        self.assertEqual(len(result["rejected"]), 2)
        self.assertEqual(read_csv(self.stage / FILES[0])[1][1]["Daily Digest"], "")

    def test_every_duplicate_occurrence_rejected_and_other_ticker_survives(self):
        artifact = approve(self.template())
        artifact["digests"].append(deepcopy(artifact["digests"][0]))
        result = self.apply(artifact)
        self.assertEqual(result["updated_tickers"], ["BBB"])
        self.assertEqual([item["reason"] for item in result["rejected"]], ["Duplicate ticker"] * 2)

    def test_existing_digest_explicit_submission_is_rejected(self):
        artifact = approve(self.template())
        artifact["digests"].append(dict(artifact["digests"][0], ticker="KEEP"))
        result = self.apply(artifact)
        self.assertEqual(result["new_digests"], 2)
        self.assertIn("Existing digest preserved", result["rejected"][0]["reason"])

    def test_all_global_bindings_are_required_and_rejected_without_csv_changes(self):
        original = {name: (self.stage / name).read_bytes() for name in FILES}
        for field, wrong in (("version", True), ("provider", "gemini"), ("run_id", "other"),
                             ("cutoff", "2026-10-16T00:00:00-04:00"),
                             ("baseline_hashes", dict(BASELINES, **{"extended.csv": "c" * 64})),
                             ("source_hashes", {}), ("lookback_days", 4)):
            with self.subTest(field=field):
                artifact = approve(self.template())
                artifact[field] = wrong
                result = self.apply(artifact)
                self.assertEqual(result["status"], "REVIEWED_DIGEST_REJECTED")
                self.assertEqual(result["new_digests"], 0)
                self.assertIn(field, result["rejected"][0]["reason"])
                for name in FILES:
                    self.assertEqual((self.stage / name).read_bytes(), original[name])

    def test_edited_source_bytes_in_either_csv_reject_artifact(self):
        artifact = approve(self.template())
        with (self.stage / FILES[1]).open("a") as handle:
            handle.write("\n")
        result = self.apply(artifact)
        self.assertIn("source_hashes", result["rejected"][0]["reason"])

    def test_changed_title_url_date_or_signature_rejects_only_that_row(self):
        for field in ("title", "url", "published_at_utc", "signature"):
            artifact = approve(self.template())
            if field == "signature":
                artifact["digests"][0][field] = "other"
            else:
                artifact["digests"][0]["evidence"][0][field] = "other"
            # Avoid carrying prior accepted BBB changes into the next fixture.
            for name in FILES:
                write_csv(self.stage / name, self.rows)
            result = self.apply(artifact)
            self.assertEqual(result["updated_tickers"], ["BBB"])
            for name in FILES:
                write_csv(self.stage / name, self.rows)

    def test_missing_review_scope_date_and_citations_reject_individually(self):
        changes = [("reviewed", False), ("reviewed_by", ""), ("reviewed_at_utc", "2026-10-21"),
                   ("evidence_scope", "article_verified"), ("digest", "No citation"),
                   ("digest", "Invalid [AAA-9]"), ("digest", "Invalid [BBB-1]"),
                   ("digest", "Invalid [AAA 1]"), ("digest", "x" * 801)]
        for field, value in changes:
            with self.subTest(field=field, value=value[:20] if isinstance(value, str) else value):
                artifact = approve(self.template())
                artifact["digests"][0][field] = value
                result = self.apply(artifact)
                self.assertEqual(result["updated_tickers"], ["BBB"])
                for name in FILES:
                    write_csv(self.stage / name, self.rows)

    def test_sparse_short_export_has_both_digests_and_explicit_provider(self):
        short = [{k: row[k] for k in ("Ticker", "News Title", "News Time", "Daily Digest", "Price")}
                 for row in self.rows]
        write_csv(self.stage / FILES[1], short)
        result = self.apply(approve(self.template()))
        self.assertEqual(result["new_digests"], 2)
        fields, rows = read_csv(self.stage / FILES[1])
        self.assertNotIn("News URL", fields)
        self.assertNotIn("News Published At", fields)
        self.assertEqual(rows[0]["Daily Digest Provider"], "chatgpt")
        self.assertEqual(rows[0]["Daily Digest Method"], "headline_only")

    def test_mismatched_short_headline_rejected_even_when_file_hash_is_bound(self):
        rows = deepcopy(self.rows)
        rows[0]["News Title"] = "Other headline"
        write_csv(self.stage / FILES[1], rows)
        result = self.apply(approve(self.template()))
        self.assertEqual(result["updated_tickers"], ["BBB"])
        self.assertIn("headline differs", result["rejected"][0]["reason"])

    def test_invalid_json_is_reported_as_chatgpt_and_csvs_preserved(self):
        self.artifact_path.write_text("not JSON")
        result = reviewed_digest_followup(self.artifact_path, run_id="fixture-run",
                    baseline_hashes=BASELINES)(self.stage, CUTOFF, set())
        self.assertEqual(result["provider"], "chatgpt")
        self.assertEqual(result["status"], "REVIEWED_DIGEST_REJECTED")
        self.assertEqual(read_csv(self.stage / FILES[0])[1][0]["Daily Digest"], "")

    def test_template_excludes_historical_buckets_old_undated_and_after_cutoff(self):
        rows = [headline("OLD", **{"News Published At": "2026-10-07T23:59:59-04:00"}),
                headline("LATE", **{"News Published At": "2026-10-16T00:00:00-04:00"}),
                headline("UNDATED", **{"News Published At": ""}),
                headline("HIST", **{"News Title": "", "News 2w": "Historical announcement",
                                      "News 2w Published At": "2026-10-06T12:00:00Z"})]
        for name in FILES:
            write_csv(self.stage / name, rows)
        self.assertEqual(self.template()["digests"], [])

    def test_calendar_seven_day_boundary_and_date_only_precision(self):
        rows = [headline("BOUND", **{"News Published At": "2026-10-08T00:00:00-04:00"}),
                headline("DATE", **{"News Published At": "2026-10-08"})]
        for name in FILES:
            write_csv(self.stage / name, rows)
        entries = self.template()["digests"]
        self.assertEqual([row["ticker"] for row in entries], ["BOUND", "DATE"])
        self.assertEqual(entries[1]["evidence"][0]["published_date"], "2026-10-08")
        self.assertNotIn("published_at_utc", entries[1]["evidence"][0])
        self.assertEqual(self.template(lookback_days=4)["digests"], [])

    def test_date_only_cutoff_day_requires_whole_day_and_never_invents_timestamp(self):
        row = headline(**{"News Published At": "2026-10-15"})
        evidence = _headline_records(row, "AAA", datetime.fromisoformat(CUTOFF), lookback_days=7, strict_cutoff=True)
        self.assertEqual(evidence[0]["publication_precision"], "date")
        self.assertNotIn("published_at_utc", evidence[0])
        self.assertEqual(_headline_records(row, "AAA", datetime.fromisoformat("2026-10-15T12:00:00-04:00"),
                                           lookback_days=7, strict_cutoff=True), [])

    def test_strict_cutoff_rejects_clockless_and_even_one_second_future(self):
        for publication in ("2026-10-16T00:00:00-04:00", "2026-10-15T12:00:00"):
            row = headline(**{"News Published At": publication})
            self.assertEqual(_headline_records(row, "AAA", datetime.fromisoformat(CUTOFF),
                              lookback_days=7, strict_cutoff=True), [])

    def test_per_slot_date_only_is_bound_and_can_be_cited_without_article_claim(self):
        for name in FILES:
            rows = deepcopy(self.rows)
            rows[0].update({"News Title 2": "Second source (AAA)", "News URL 2": "https://issuer.example/second",
                            "News Published At 2": "2026-10-14"})
            write_csv(self.stage / name, rows)
        artifact = approve(self.template())
        artifact["digests"][0]["digest"] = "Two dated announcements [AAA-1] [AAA-2]."
        self.assertEqual(self.apply(artifact)["new_digests"], 2)

    def test_signature_uses_exact_source_values(self):
        row = self.rows[0]
        signature = news_signature(row, CUTOFF)
        for key in ("News Title", "News URL", "News Published At"):
            self.assertNotEqual(signature, news_signature(dict(row, **{key: row[key] + " "}), CUTOFF))


class ReviewedDigestFinalizationTests(unittest.TestCase):
    def test_original_and_imported_news_finalize_in_both_sparse_and_extended_exports(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "run-fixture"
            root.mkdir()
            populated = {"Earnings Date": "2026-11-01", "Revenue Surprise %": "0",
                         "EPS Growth This Year": "0", "LT Debt/Equity": "0"}
            rows = [headline(**populated), headline("BBB", **dict(populated, **{
                "News Title": "", "News URL": "", "News Published At": "", "News Time": ""}))]
            write_csv(root / "extended.csv", rows)
            short = [{k: v for k, v in row.items() if k not in ("News URL", "News Published At", "News Evidence JSON")}
                     for row in rows]
            write_csv(root / "screener.csv", short)
            contract = prepare(root, CUTOFF, coverage_policy_version=1)
            evidence = json.loads((root / "chatgpt_evidence_template.json").read_text())
            evidence["items"] = [{"ticker": "BBB", "kind": "news", "summary": "BBB (BBB) announces a contract",
                "url": "https://issuer.example/BBB", "source_kind": "issuer", "publication_precision": "timestamp",
                "published_at": "2026-10-15T12:00:00Z", "reviewed": True, "reviewed_by": "offline fixture",
                "checked_at_utc": "2026-10-21T10:00:00Z", "issuer_evidence": "BBB issuer",
                "publication_evidence": "Dated issuer release"}]
            ep, lp, ap = Path(td) / "evidence.json", Path(td) / "log.json", Path(td) / "digests.json"
            ep.write_text(json.dumps(evidence))
            lp.write_text(json.dumps({"run_id": root.name, "baseline_sha256": contract["baseline_hashes"]["extended.csv"],
                "attempts": [{"ticker": "BBB", "field": "News Title", "outcome": "verified",
                              "checked_at_utc": "2026-10-21T10:00:00Z", "sources_checked": ["https://issuer.example/BBB"]}],
                "plugin_checks": [{"name": "offline fixture", "calls": 1, "status": "used"}]}))
            stage = Path(td) / "template-stage"
            stage.mkdir()
            apply_file(root / "extended.csv", ep, stage / FILES[0])
            apply_file(root / "screener.csv", ep, stage / FILES[1], compatibility=True)
            artifact = approve(build_reviewed_digest_template(stage, run_id=root.name, cutoff=CUTOFF,
                                           baseline_hashes=contract["baseline_hashes"], lookback_days=4))
            ap.write_text(json.dumps(artifact))
            callback = reviewed_digest_followup(ap, run_id=root.name,
                                  baseline_hashes=contract["baseline_hashes"], lookback_days=4)
            destination = Path(td) / "final"
            with patch("requests.get", side_effect=AssertionError("offline")), patch(
                    "requests.post", side_effect=AssertionError("offline")):
                result = finalize(root, ep, lp, destination, digest_enricher=callback)
            self.assertEqual(result["digest_followup"]["new_digests"], 2)
            self.assertEqual(result["digest_followup"]["updated_tickers"], ["AAA", "BBB"])
            for name in FILES:
                fields, output = read_csv(destination / name)
                self.assertTrue(all(row["Daily Digest"] for row in output))
                self.assertEqual([row["Price"] for row in output], ["7.000000"] * 2)
                self.assertEqual(output[0]["Daily Digest Provider"], "chatgpt")
            manifest = json.loads((destination / "manifest.json").read_text())
            self.assertIn("reviewed_digest_report.json", manifest)
            self.assertIn("reviewed_digest_artifact.json", manifest)
            self.assertFalse(result["complete"])


if __name__ == "__main__":
    unittest.main()
