"""Offline tests; no model, provider API or GitHub job is called."""
import csv
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
import importlib.util
import os
import sys
import types
from unittest.mock import patch

from screener.chatgpt_supplement import apply_reviewed
from screener.full_run import FIELDS, prepare, finalize, verify_saved, digest, read_csv

CUTOFF = "2026-10-15T23:59:59-04:00"


def write_csv(path, rows):
    columns = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def story(kind="news"):
    result = {"ticker": "AAA", "kind": kind, "summary": "Alpha announces a contract",
              "url": "https://alpha.example/news/contract", "source_kind": "issuer",
              "publication_precision": "timestamp", "published_at": "2026-10-15T12:00:00Z",
              "reviewed": True, "reviewed_by": "source verification pass",
              "checked_at_utc": "2026-10-20T07:00:00Z",
              "issuer_evidence": "Alpha; ticker AAA",
              "publication_evidence": "Original dated issuer release"}
    if kind == "earnings_date":
        result.update(value="2026-11-01", confirmation="issuer_confirmed", event_basis="results_release")
    return result


class FullRunTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "source-run"
        self.root.mkdir()
        self.rows = [
            {"Ticker": "AAA", "Company": "Alpha", "News Title": "", "Earnings Date": "",
             "Revenue Surprise %": "0", "EPS Growth This Year": "2", "LT Debt/Equity": "0",
             "Price": "0", "News Status": "PARTIAL", "Populated Field Count": "7",
             "Daily Digest": ""},
            {"Ticker": "BBB", "Company": "Beta", "News Title": "Existing",
             "Earnings Date": "2026-11-02", "Revenue Surprise %": "3",
             "EPS Growth This Year": "4", "LT Debt/Equity": "0.4", "Price": "7.00",
             "News Status": "EXISTING", "Populated Field Count": "10", "Daily Digest": "Saved digest"},
        ]
        write_csv(self.root / "extended.csv", self.rows)
        short = [dict(row, **{"Revenue Surprise": row["Revenue Surprise %"] + "%"}) for row in self.rows]
        write_csv(self.root / "screener.csv", short)
        self.contract = prepare(self.root, CUTOFF, coverage_policy_version=1, news_contract_version=1)
        self.evidence = json.loads((self.root / "chatgpt_evidence_template.json").read_text())
        self.evidence["items"] = [story(), story("earnings_date")]
        self.log = {"run_id": self.root.name,
                    "baseline_sha256": self.contract["baseline_hashes"]["extended.csv"],
                    "model": "offline fixture",
                    "attempts": [{"ticker": "AAA", "field": field, "outcome": "verified",
                                  "checked_at_utc": "2026-10-20T07:00:00Z",
                                  "sources_checked": ["https://alpha.example/news/contract"]}
                                 for field in ("News Title", "Earnings Date")],
                    "plugin_checks": [{"name": "Zacks", "status": "used", "calls": 1}]}
        self.evidence_path = Path(self.temp.name) / "evidence.json"
        self.log_path = Path(self.temp.name) / "log.json"
        self.output = Path(self.temp.name) / "reviewed-001"

    def finish(self, **kwargs):
        self.evidence_path.write_text(json.dumps(self.evidence))
        self.log_path.write_text(json.dumps(self.log))
        return finalize(self.root, self.evidence_path, self.log_path, self.output, **kwargs)

    def test_source_stage_cannot_be_complete(self):
        self.assertFalse(self.contract["complete"])
        self.assertEqual(self.contract["status"], "AWAITING_CHATGPT_RESEARCH")
        self.assertEqual(self.contract["queued_fields"], 2)
        self.assertIsNone(json.loads((self.root / "chatgpt_work_queue.json").read_text())["pilot_limit"])

    def test_queue_includes_all_500_not_a_five_or_twenty_ticker_pilot(self):
        other = Path(self.temp.name) / "five-hundred"
        other.mkdir()
        rows = [dict(self.rows[1], Ticker="T" + str(i), **{"News Title": ""}) for i in range(500)]
        write_csv(other / "extended.csv", rows)
        write_csv(other / "screener.csv", rows)
        result = prepare(other, CUTOFF)
        self.assertEqual(result["queued_tickers"], 500)

    def test_prepare_is_idempotent_but_rejects_a_different_baseline(self):
        self.assertEqual(prepare(self.root, CUTOFF), self.contract)
        with (self.root / "extended.csv").open("a") as handle:
            handle.write("\n")
        with self.assertRaisesRegex(ValueError, "baseline"):
            prepare(self.root, CUTOFF)

    def test_complete_research_still_requires_github_save_and_readback(self):
        baseline = (self.root / "extended.csv").read_bytes()
        result = self.finish()
        self.assertTrue(result["research_complete"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["status"], "READY_TO_SAVE")
        self.assertEqual(result["news_added"], 1)
        self.assertEqual(result["earnings_dates_added"], 1)
        self.assertEqual(baseline, (self.root / "extended.csv").read_bytes())
        rows = read_csv(self.output / "extended_chatgpt_reviewed.csv")[1]
        self.assertEqual([row["Ticker"] for row in rows], ["AAA", "BBB"])
        self.assertEqual(rows[0]["Price"], "0")
        self.assertEqual(rows[1]["Daily Digest"], "Saved digest")
        receipt = verify_saved(self.output, "a" * 40)
        self.assertTrue(receipt["complete"])

    def test_missing_work_or_no_plugin_call_cannot_claim_completion(self):
        self.log["attempts"].pop()
        result = self.finish()
        self.assertFalse(result["research_complete"])
        self.assertEqual(result["pending_fields"], [("AAA", "Earnings Date")])
        self.assertEqual(result["not_researched_fields"], [("AAA", "Earnings Date")])
        self.assertEqual(result["research_outcome_counts"],
                         {"not_researched": 1, "verified": 1})

    def test_first_source_error_requires_bounded_repair_retry(self):
        self.evidence["items"] = self.evidence["items"][:1]
        attempt = self.log["attempts"][1]
        attempt.update(outcome="source_error", reason="Source access failed")
        result = self.finish()
        self.assertFalse(result["research_complete"])
        self.assertEqual(result["pending_fields"], [("AAA", "Earnings Date")])
        self.assertEqual(result["research_outcome_counts"]["pending_review_or_retry"], 1)

    def test_plugin_skipped_is_visible_even_after_web_research(self):
        self.log["plugin_checks"] = [{"name": "Zacks", "status": "unavailable", "calls": 0}]
        self.assertFalse(self.finish()["research_complete"])

    def test_old_run_or_cutoff_cannot_be_mixed_into_new_run(self):
        self.log["run_id"] = "another-run"
        with self.assertRaisesRegex(ValueError, "not for this run"):
            self.finish()

    def test_bad_evidence_cannot_be_called_verified(self):
        self.evidence["items"][0]["published_at"] = "2026-10-16T12:00:00-04:00"
        with self.assertRaisesRegex(ValueError, "did not pass"):
            self.finish()
        self.assertFalse(self.output.exists())

    def test_manifest_detects_modified_publication(self):
        self.finish()
        with (self.output / "extended_chatgpt_reviewed.csv").open("a") as handle:
            handle.write("tampered")
        with self.assertRaisesRegex(ValueError, "manifest"):
            verify_saved(self.output, "a" * 40)

    def test_output_cannot_overwrite_a_previous_review(self):
        self.finish()
        with self.assertRaisesRegex(ValueError, "new output"):
            self.finish()

    def test_digest_callback_can_fill_only_new_missing_digest(self):
        def add_digest(stage, cutoff, symbols):
            self.assertEqual(symbols, {"AAA"})
            for filename in ("extended_chatgpt_reviewed.csv", "screener_chatgpt_reviewed.csv"):
                path = stage / filename
                fields, rows = read_csv(path)
                rows[0]["Daily Digest"] = "Contract announced [AAA-1]."
                write_csv(path, rows)
            return {"status": "OFFLINE_FIXTURE", "new_digests": 1}
        result = self.finish(digest_enricher=add_digest)
        self.assertEqual(result["digest_followup"]["new_digests"], 1)
        self.assertEqual(read_csv(self.output / "extended_chatgpt_reviewed.csv")[1][1]["Daily Digest"], "Saved digest")

    def test_broken_adapter_cannot_change_a_preexisting_price(self):
        def broken(stage, cutoff, symbols):
            file = stage / "extended_chatgpt_reviewed.csv"
            _, rows = read_csv(file)
            rows[0]["Price"] = "999"
            write_csv(file, rows)
            return {"status": "BROKEN_FIXTURE"}
        with self.assertRaisesRegex(ValueError, "existing value changed"):
            self.finish(digest_enricher=broken)
        self.assertFalse(self.output.exists())

    def test_a_receipt_requires_the_complete_manifest(self):
        self.finish()
        (self.output / "manifest.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            verify_saved(self.output, "a" * 40)


    def test_rejected_evidence_is_flagged_without_stopping_valid_imports(self):
        self.evidence["items"] = [story()]
        self.evidence["items"][0]["published_at"] = "2026-10-16T12:00:00-04:00"
        result = self.finish(continue_on_rejected=True)
        self.assertFalse(result["research_complete"])
        self.assertEqual(result["status"], "PARTIAL_CHATGPT_RESEARCH")
        self.assertEqual(len(result["rejected_evidence"]), 1)
        self.assertTrue(result["warnings"])
        saved_log = json.loads((self.output / "research_log.json").read_text())
        attempt = next(a for a in saved_log["attempts"] if a["field"] == "News Title")
        self.assertEqual(attempt["previous_outcome"], "verified")
        self.assertEqual(attempt["outcome"], "source_error")
        self.assertTrue(attempt["retry_required"])
        self.assertIn(("AAA", "News Title"), result["pending_fields"])


    def test_digest_exception_rolls_back_partial_changes_and_saves(self):
        def broken(stage, cutoff, symbols):
            (stage / "extended_chatgpt_reviewed.csv").write_text("partial")
            raise RuntimeError("offline simulated failure")
        result = self.finish(digest_enricher=broken)
        self.assertTrue(result["research_complete"])
        self.assertTrue(result["digest_followup"]["continued_without_gemini"])
        self.assertEqual(len(read_csv(self.output / "extended_chatgpt_reviewed.csv")[1]), 2)

    def test_existing_failed_digest_status_can_update(self):
        self.rows[1]["Daily Digest"] = ""
        self.rows[1]["Daily Digest AI Status"] = "GEMINI_ERROR_503"
        write_csv(self.root / "extended.csv", self.rows)
        write_csv(self.root / "screener.csv", self.rows)
        (self.root / "full_run_status.json").unlink()
        self.contract = prepare(self.root, CUTOFF, coverage_policy_version=1, news_contract_version=1)
        self.evidence = json.loads((self.root / "chatgpt_evidence_template.json").read_text())
        self.evidence["items"] = [story(), story("earnings_date")]
        self.log["baseline_sha256"] = self.contract["baseline_hashes"]["extended.csv"]
        def recovered(stage, cutoff, symbols):
            for name in ("extended_chatgpt_reviewed.csv", "screener_chatgpt_reviewed.csv"):
                path = stage / name
                _, rows = read_csv(path)
                rows[1]["Daily Digest"] = "Saved summary [BBB-1]."
                rows[1]["Daily Digest AI Status"] = "OK"
                write_csv(path, rows)
            return {"status": "OK", "updated_tickers": ["BBB"]}
        self.assertTrue(self.finish(digest_enricher=recovered)["research_complete"])


class FinancialEvidenceTests(unittest.TestCase):
    def evidence(self, field, inputs, **kwargs):
        item = story("field_value")
        item.update(field=field, inputs=inputs,
                    unit="ratio" if field == "LT Debt/Equity" else "percentage_points",
                    as_of="2026-10-15T10:00:00Z", period_end="2026-09-30",
                    currency="USD", basis="Same period and unit verified",
                    definition_reference="docs/LOCKED_FIELDS_2026-10-04.md")
        item.update(kwargs)
        return {"cutoff": CUTOFF, "news_window_start": "2026-10-12T00:00:00-04:00", "items": [item]}

    def test_real_zero_debt_and_negative_equity_are_not_missing(self):
        data = self.evidence("LT Debt/Equity", {"long_term_debt": 0, "stockholders_equity": -50})
        rows, report = apply_reviewed([{"Ticker": "AAA", "LT Debt/Equity": ""}], data)
        self.assertEqual(rows[0]["LT Debt/Equity"], 0)
        self.assertFalse(report["rejected"])

    def test_zero_equity_and_future_inputs_are_rejected(self):
        for inputs, changes in (({"long_term_debt": 1, "stockholders_equity": 0}, {}),
                                 ({"long_term_debt": 1, "stockholders_equity": 2}, {"as_of": "2026-10-16T12:00:00Z"})):
            data = self.evidence("LT Debt/Equity", inputs, **changes)
            self.assertEqual(len(apply_reviewed([{"Ticker": "AAA"}], data)[1]["rejected"]), 1)

    def test_existing_zero_is_preserved_instead_of_replaced(self):
        data = self.evidence("LT Debt/Equity", {"long_term_debt": 20, "stockholders_equity": 50})
        rows, report = apply_reviewed([{"Ticker": "AAA", "LT Debt/Equity": "0"}], data)
        self.assertEqual(rows[0]["LT Debt/Equity"], "0")
        self.assertEqual(report["fields_added"], {})

    def test_revenue_calculation_and_short_export_units(self):
        data = self.evidence("Revenue Surprise %", {"actual_revenue": 120, "consensus_revenue": 100},
                             consensus_url="https://consensus.example/estimates",
                             consensus_as_of="2026-10-14T00:00:00Z")
        full, _ = apply_reviewed([{"Ticker": "AAA"}], data)
        short, _ = apply_reviewed([{"Ticker": "AAA"}], data, compatibility=True)
        self.assertEqual(full[0]["Revenue Surprise %"], 20)
        self.assertEqual(short[0]["Revenue Surprise"], "20.00%")
        data["items"][0]["consensus_as_of"] = "2026-10-15T13:00:00Z"
        self.assertTrue(apply_reviewed([{"Ticker": "AAA"}], data)[1]["rejected"])

    def test_eps_basis_and_fiscal_year_are_required(self):
        data = self.evidence("EPS Growth This Year", {"annual_eps_estimate": 3, "prior_year_eps": 2},
                             eps_basis="adjusted", fiscal_year=2026, prior_fiscal_year=2025,
                             fiscal_year_start="2026-01-01", fiscal_year_end="2026-12-31",
                             estimate_url="https://estimates.example/aaa")
        rows, _ = apply_reviewed([{"Ticker": "AAA"}], data)
        self.assertEqual(rows[0]["EPS Growth This Year"], 50)
        data["items"][0]["prior_fiscal_year"] = 2024
        self.assertTrue(apply_reviewed([{"Ticker": "AAA"}], data)[1]["rejected"])


class DigestFollowupTests(unittest.TestCase):
    def test_actual_finishing_adapter_preserves_strings_and_records_gemini_errors(self):
        script = Path(__file__).resolve().parents[1] / "scripts/finish_full_screener_run.py"
        spec = importlib.util.spec_from_file_location("finish_full_screener_run", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fake = types.ModuleType("screener.news_digest")
        def failed(frame, **kwargs):
            frame["Daily Digest AI Status"] = "GEMINI_ERROR_429"
            frame["News Evidence JSON"] = "[]"
            return frame
        fake.enrich_news_frame = failed
        with tempfile.TemporaryDirectory() as td, patch.dict(sys.modules, {"screener.news_digest": fake}), patch.dict(os.environ, {"GEMINI_API_KEY": "offline-fixture"}):
            stage = Path(td)
            rows = [{"Ticker": "AAA", "Price": "7.000000", "Daily Digest": "", "Daily Digest AI Status": "PENDING"},
                    {"Ticker": "BBB", "Price": "0", "Daily Digest": "Existing digest", "Daily Digest AI Status": "EXISTING"}]
            for name in ("extended_chatgpt_reviewed.csv", "screener_chatgpt_reviewed.csv"):
                write_csv(stage / name, rows)
            result = module.gemini_followup(stage, CUTOFF, {"AAA"})
            self.assertEqual(result["new_digests"], 0)
            data = read_csv(stage / "extended_chatgpt_reviewed.csv")[1]
            self.assertEqual(data[0]["Price"], "7.000000")
            self.assertEqual(data[0]["Daily Digest AI Status"], "GEMINI_ERROR_429")
            self.assertEqual(data[1]["Daily Digest"], "Existing digest")

    def test_saved_gemini_errors_are_selected_for_retry(self):
        script = Path(__file__).resolve().parents[1] / "scripts/finish_full_screener_run.py"
        spec = importlib.util.spec_from_file_location("finish_full_screener_run_retry", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fake = types.ModuleType("screener.news_digest")
        def add_digest(frame, **kwargs):
            frame = frame.copy()
            frame["Daily Digest"] = "Saved headline summary [AAA-1]."
            frame["Daily Digest AI Status"] = "OK"
            frame["Daily Digest Method"] = "gemini_headline_digest"
            frame["Daily Digest Provider"] = "gemini"
            frame["News Evidence JSON"] = '[{"evidence_id":"AAA-1"}]'
            return frame
        fake.enrich_news_frame = add_digest
        rows = [{"Ticker": "AAA", "Price": "7.000000", "News Title": "Older saved headline",
                 "News URL": "https://example.test/a", "News Published At": "2026-10-18T15:00:00Z",
                 "Daily Digest": "", "Daily Digest AI Status": "GEMINI_ERROR_503"}]
        with tempfile.TemporaryDirectory() as td, patch.dict(sys.modules, {"screener.news_digest": fake}), patch.dict(os.environ, {"GEMINI_API_KEY": "offline-fixture"}):
            stage = Path(td)
            for name in ("extended_chatgpt_reviewed.csv", "screener_chatgpt_reviewed.csv"):
                write_csv(stage / name, rows)
            result = module.gemini_followup(stage, CUTOFF, set())
            saved = read_csv(stage / "extended_chatgpt_reviewed.csv")[1][0]
            self.assertEqual(result["retried_existing"], 1)
            self.assertEqual(result["new_digests"], 1)
            self.assertEqual(saved["Daily Digest AI Status"], "OK")
            self.assertEqual(saved["Price"], "7.000000")



if __name__ == "__main__":
    unittest.main()

