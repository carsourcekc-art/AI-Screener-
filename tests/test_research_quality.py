"""Receipt-backed quality gates; no live source or model calls."""
from copy import deepcopy
import json
import unittest

import test_full_run_contract as fixtures
from screener.research_quality import assess_research_quality, normalize_checks, plugin_tested, source_domain, source_health
from screener.full_run import digest, prepare, verify_saved


def check(check_id="broad", **values):
    result = {"check_id": check_id, "ticker": "AAA", "field": "News Title",
              "tool_name": "web", "action": "search", "route": "broad_web",
              "query": "Alpha AAA news October 12-15 2026", "individual": True,
              "checked_at_utc": "2026-10-20T19:00:00Z", "status": "success",
              "receipt_ref": "actual-tool-result-1", "findings": []}
    result.update(values)
    return result


def opened(**values):
    return check("issuer", action="open", route="issuer", url="https://www.alpha.example/news",
                 findings=[{"url": "https://alpha.example/news/old", "publication_precision": "date",
                            "published_date": "2026-10-01", "eligibility": "outside_window",
                            "note": "The original archive's most recent release is dated October 1."}], **values)


def no_result(**values):
    result = {"ticker": "AAA", "field": "News Title", "outcome": "checked_no_relevant_result",
              "source_check_ids": ["broad", "issuer"]}
    result.update(values)
    return result


def strict_log(attempt=None, checks=None):
    return {"coverage_policy": {"version": 2}, "attempts": [attempt or no_result()],
            "source_checks": checks if checks is not None else [check(), opened()]}


class ResearchQualityTests(unittest.TestCase):
    def test_one_actual_search_can_cover_all_weekly_fields_without_inflating_calls(self):
        fields = ["News Title", "News 2w", "News 3w", "News 4w"]
        receipts = [check(fields=fields), opened(fields=fields)]
        log = strict_log(checks=receipts)
        log.update(cutoff="2026-10-21T20:00:00Z", news_contract_version=2)
        log["attempts"] = [no_result(field=field) for field in fields]
        # The dated October1 item remains an unresolved week3 lead only.
        receipts[1]["findings"][0]["eligibility"] = "in_window"
        health = source_health(log)
        self.assertEqual(health["measured_source_checks"], 2)
        self.assertEqual([item["field"] for item in health["quality_pending_fields"]], ["News 3w"])

    def test_unscoped_current_news_receipts_cannot_certify_a_weekly_search(self):
        quality = assess_research_quality(strict_log(attempt=no_result(field="News 2w")))
        self.assertEqual(quality["pending_fields"][0]["field"], "News 2w")

    def test_shared_weekly_receipt_attributes_only_accepted_period_values(self):
        receipt = opened(fields=["News Title", "News 2w"])
        log = strict_log(checks=[receipt])
        accepted = [{"ticker": "AAA", "field": "News 2w", "source": "https://alpha.example/story",
                     "evidence_id": "news-week2"}]
        health = source_health(log, accepted, [{"evidence_id": "news-week2", "source_check_ids": ["issuer"]}])
        self.assertEqual(health["tools"]["web"]["linked_accepted_fields"], 1)
        self.assertEqual(health["accepted_news_by_period"], {"News 2w": 1})

    def test_invalid_shared_receipt_field_list_cannot_prove_completion(self):
        valid, invalid = normalize_checks({"source_checks": [check(fields=["News Title", "Trades"])]})
        self.assertEqual(valid, [])
        self.assertIn("unique news periods", invalid[0]["validation_errors"][-1])

    def test_domain_uses_hostname_and_rejects_credentials_and_relative_urls(self):
        self.assertEqual(source_domain("HTTPS://WWW.SEC.GOV:443/Archives/a.htm?x=1"), "sec.gov")
        self.assertEqual(source_domain("https://investors.alpha.example/news"), "investors.alpha.example")
        self.assertIsNone(source_domain("alpha.example/news"))
        self.assertIsNone(source_domain("https://name:password@alpha.example/news"))
        self.assertIsNone(source_domain("https://[broken"))

    def test_legacy_claims_do_not_count_as_measured_success_or_additions(self):
        health = source_health({"plugin_checks": [{"name": "Zacks", "calls": 86, "status": "success"},
                                                  {"name": "The Fly", "calls": 22, "status": "restricted"}]})
        self.assertEqual(health["measured_source_checks"], 0)
        self.assertEqual(health["accepted_field_additions"], 0)
        self.assertEqual(health["legacy_plugin_claims"]["recorded_calls"], 108)
        self.assertFalse(health["legacy_plugin_claims"]["verified_from_receipts"])

    def test_strict_plugin_test_requires_actual_receipt_not_historical_claims(self):
        log = strict_log()
        log["plugin_checks"] = [{"name": "Zacks", "calls": 86, "status": "success"}]
        self.assertFalse(plugin_tested(log))
        log["coverage_policy"] = {"version": 1}
        self.assertTrue(plugin_tested(log))

    def test_actual_plugin_error_or_empty_response_is_still_an_actual_test(self):
        for status in ("success", "restricted", "quota", "authentication", "error", "no_data", "outside_window"):
            with self.subTest(status=status):
                log = strict_log(checks=[check("plugin", action="plugin", route="plugin", status=status)])
                self.assertTrue(plugin_tested(log))
                self.assertEqual(source_health(log)["accepted_field_additions"], 0)
        log["source_checks"][0]["receipt_ref"] = ""
        self.assertFalse(plugin_tested(log))

    def test_transport_success_and_useful_imports_are_separate(self):
        log = strict_log(checks=[check(), opened()])
        log["source_checks"].append(check("plugin", action="plugin", route="plugin", tool_name="Zacks"))
        health = source_health(log)
        self.assertEqual(health["tools"]["Zacks"]["transport_completed"], 1)
        self.assertEqual(health["tools"]["Zacks"]["linked_accepted_fields"], 0)
        self.assertEqual(health["accepted_news_additions"], 0)
        self.assertEqual(health["actions"], {"search": 1, "open": 1, "plugin": 1})

    def test_accepted_imports_require_explicit_matching_links_for_tool_attribution(self):
        log = strict_log()
        accepted = [{"ticker": "AAA", "field": "News Title", "source": "https://alpha.example/story",
                     "evidence_id": "news-1"}]
        evidence = [{"evidence_id": "news-1", "source_check_ids": ["issuer"]}]
        health = source_health(log, accepted, evidence)
        self.assertEqual(health["accepted_field_additions"], 1)
        self.assertEqual(health["domains"]["alpha.example"]["accepted_field_additions"], 1)
        self.assertEqual(health["tools"]["web"]["linked_accepted_fields"], 1)
        self.assertEqual(source_health(log, accepted)["tools"]["web"]["linked_accepted_fields"], 0)

    def test_restricted_plugin_preserves_error_and_gets_no_addition_credit(self):
        restricted = check("plugin", action="plugin", route="plugin", tool_name="The Fly",
                           status="restricted", url="https://thefly.com/news", error="accessType=restricted")
        log = strict_log(checks=[restricted])
        health = source_health(log, [{"ticker": "AAA", "field": "News Title", "source": "https://alpha.example/story",
                                      "evidence_id": "news-1"}],
                               [{"evidence_id": "news-1", "source_check_ids": ["plugin"]}])
        self.assertEqual(health["tools"]["The Fly"]["transport_completed"], 0)
        self.assertEqual(health["tools"]["The Fly"]["linked_accepted_fields"], 0)
        self.assertEqual(health["source_checks"][0]["error"], "accessType=restricted")
        self.assertEqual(health["source_controls"][0]["source"], "The Fly")
        self.assertTrue(health["source_controls"][0]["stop_for_run"])

    def test_source_domain_failure_does_not_disable_all_web_tools(self):
        blocked = opened(status="error", error="HTTP 403", http_status=403)
        health = source_health(strict_log(checks=[check(), blocked]))
        control = health["source_controls"][0]
        self.assertEqual((control["scope"], control["source"]), ("url", "https://www.alpha.example/news"))
        self.assertTrue(control["stop_for_run"])

    def test_repeated_distinct_forbidden_urls_or_provider_quota_can_stop_domain(self):
        first = opened(status="error", http_status=403)
        second = deepcopy(first)
        second.update(check_id="second", url="https://www.alpha.example/another")
        controls = source_health(strict_log(checks=[first, second]))["source_controls"]
        self.assertEqual((controls[0]["scope"], controls[0]["source"]), ("domain", "alpha.example"))
        first.update(http_status=429, status="quota")
        control = source_health(strict_log(checks=[first]))["source_controls"][0]
        self.assertEqual(control["scope"], "domain")

    def test_genuine_receipt_with_explicit_unknown_fetch_clock_is_not_discarded(self):
        log = strict_log()
        receipt = log["source_checks"][1]
        receipt.pop("checked_at_utc")
        receipt.update(observation_time_status="unknown_actual_call_time",
                       recorded_at_utc="2026-10-20T19:00:00Z",
                       clock_semantics="worker_review_time_not_fetch_time")
        quality = assess_research_quality(log)
        self.assertEqual(quality["pending_fields"], [])
        self.assertTrue(any("review times are not fetch times" in x for x in quality["warnings"]))
        self.assertNotIn("checked_at_utc", quality["checks"][1])
        receipt.pop("receipt_ref")
        self.assertTrue(assess_research_quality(log)["pending_fields"])

    def test_partial_and_malformed_checks_survive_as_warnings(self):
        malformed = {"check_id": [], "action": [], "route": {}, "status": [], "findings": [None]}
        valid, invalid = normalize_checks({"source_checks": [None, malformed, check(receipt_ref="")]})
        self.assertEqual(valid, [])
        self.assertEqual(len(invalid), 3)
        health = source_health({"source_checks": {"not": "a list"}})
        self.assertEqual(health["malformed_source_checks"], 1)
        self.assertTrue(health["warnings"])

    def test_duplicate_receipt_ids_are_excluded_instead_of_counted_twice(self):
        valid, invalid = normalize_checks({"source_checks": [check(), check()]})
        self.assertEqual(len(valid), 0)
        self.assertEqual(len(invalid), 2)

    def test_individual_broad_search_plus_dated_issuer_open_resolves_no_result(self):
        self.assertEqual(assess_research_quality(strict_log())["pending_fields"], [])

    def test_group_search_does_not_prove_individual_coverage(self):
        log = strict_log(checks=[check(individual=False), opened()])
        reasons = assess_research_quality(log)["pending_fields"][0]["reasons"]
        self.assertIn("individual broad discovery receipt missing", reasons)

    def test_second_identical_route_and_no_open_date_remain_pending(self):
        log = strict_log(checks=[check(), check("issuer")])
        reasons = assess_research_quality(log)["pending_fields"][0]["reasons"]
        self.assertIn("second distinct source route missing", reasons)
        self.assertIn("opened source with publication-date findings missing", reasons)

    def test_failed_open_and_missing_actual_receipt_do_not_satisfy_coverage(self):
        log = strict_log(checks=[check(), opened(status="error", error="HTTP 403")])
        self.assertTrue(assess_research_quality(log)["pending_fields"])
        log = strict_log(checks=[check(), opened(receipt_ref="")])
        self.assertTrue(assess_research_quality(log)["pending_fields"])

    def test_foreign_ticker_or_field_receipts_do_not_satisfy_coverage(self):
        for values in ({"ticker": "BBB"}, {"field": "Earnings Date"}):
            log = strict_log(checks=[check(), opened(**values)])
            self.assertTrue(assess_research_quality(log)["pending_fields"])

    def test_news_financial_boilerplate_cannot_claim_completion(self):
        for outcome in ("unsupported_definition", "not_applicable"):
            self.assertTrue(assess_research_quality(strict_log(no_result(outcome=outcome)))["pending_fields"])

    def test_genuine_bounded_repair_failure_can_be_an_honest_terminal_gap(self):
        attempt = no_result(outcome="source_error", retry_after_repair_completed=True)
        log = strict_log(attempt, [check(), opened(status="error", error="HTTP 403",
                                                 phase="retry_after_repair")])
        self.assertEqual(assess_research_quality(log)["pending_fields"], [])
        log["source_checks"][1].pop("phase")
        self.assertTrue(assess_research_quality(log)["pending_fields"])

    def test_in_window_lead_cannot_be_silently_called_no_result(self):
        log = strict_log()
        log["source_checks"][1]["findings"][0].update(published_date="2026-10-14", eligibility="in_window")
        self.assertTrue(assess_research_quality(log)["pending_fields"])
        log["source_checks"][1]["findings"][0]["relevance"] = "irrelevant"
        self.assertEqual(assess_research_quality(log)["pending_fields"], [])

    def test_unknown_historical_verified_evidence_remains_importable(self):
        log = strict_log(no_result(outcome="verified", checked_at_utc=None,
                                  observation_time_status="unknown_historical"), [])
        self.assertEqual(assess_research_quality(log)["pending_fields"], [])

    def test_legacy_mode_warns_without_rewriting_historical_outcomes(self):
        log = {"attempts": [no_result()]}
        before = deepcopy(log)
        quality = assess_research_quality(log)
        self.assertFalse(quality["strict"])
        self.assertEqual(quality["pending_fields"], [])
        self.assertTrue(quality["warnings"])
        self.assertEqual(log, before)

    def test_unsupported_policy_does_not_silently_disable_strict_checks(self):
        for value in ("2", {"version": True}, {"version": 3}):
            with self.assertRaisesRegex(ValueError, "coverage policy"):
                assess_research_quality({"coverage_policy": value})

    def fixture(self):
        fixture = fixtures.FullRunTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        return fixture

    def test_finalizer_saves_source_health_and_keeps_insufficient_news_pending(self):
        fixture = self.fixture()
        fixture.log.update(coverage_policy={"version": 2}, source_checks=[])
        fixture.log["attempts"][0].update(outcome="checked_no_relevant_result")
        fixture.evidence["items"] = [fixture.evidence["items"][1]]
        result = fixture.finish()
        self.assertFalse(result["research_complete"])
        self.assertIn(("AAA", "News Title"), result["pending_fields"])
        self.assertEqual(result["source_health"]["accepted_field_additions"], 1)
        manifest = json.loads((fixture.output / "manifest.json").read_text())
        self.assertIn("source_health.json", manifest)
        health = json.loads((fixture.output / "source_health.json").read_text())
        self.assertEqual(len(health["quality_pending_fields"]), 1)

    def test_finalizer_completes_genuinely_checked_no_news_and_preserves_other_imports(self):
        fixture = self.fixture()
        fixture.log.update(coverage_policy={"version": 2}, source_checks=[check(), opened(),
                           check("plugin", action="plugin", route="plugin", tool_name="Zacks", status="no_data")])
        fixture.log["attempts"][0].update(no_result())
        fixture.evidence["items"] = [fixture.evidence["items"][1]]
        result = fixture.finish()
        self.assertTrue(result["research_complete"])
        self.assertEqual(result["source_health"]["measured_source_checks"], 3)
        self.assertEqual(result["news_added"], 0)

    def test_finalizer_and_pinned_verifier_reject_legacy_only_plugin_completion_in_v2(self):
        fixture = self.fixture()
        fixture.log.update(coverage_policy={"version": 2}, source_checks=[])
        result = fixture.finish()
        self.assertFalse(result["plugin_stage_tested"])
        self.assertFalse(result["research_complete"])
        result["research_complete"] = True
        status_path = fixture.output / "full_run_status.json"
        status_path.write_text(json.dumps(result))
        manifest_path = fixture.output / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["full_run_status.json"] = digest(status_path)
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "actual plugin receipt"):
            verify_saved(fixture.output, "a" * 40)

    def test_new_contract_requires_v2_even_when_log_omits_or_downgrades_policy(self):
        for policy in (None, {"version": 1}):
            with self.subTest(policy=policy):
                fixture = self.fixture()
                (fixture.root / "full_run_status.json").unlink()
                contract = prepare(fixture.root, fixtures.CUTOFF, news_contract_version=1)
                self.assertEqual(contract["required_research_coverage_policy"], 2)
                queue = json.loads((fixture.root / "chatgpt_work_queue.json").read_text())
                self.assertEqual(queue["required_research_coverage_policy"], 2)
                if policy is not None:
                    fixture.log["coverage_policy"] = policy
                result = fixture.finish()
                self.assertFalse(result["research_complete"])
                self.assertFalse(result["plugin_stage_tested"])
                self.assertEqual(result["required_research_coverage_policy"], 2)

    def test_new_contract_missing_news_proof_saves_partial_usable_output(self):
        fixture = self.fixture()
        (fixture.root / "full_run_status.json").unlink()
        prepare(fixture.root, fixtures.CUTOFF, news_contract_version=1)
        fixture.log["attempts"][0].update(outcome="checked_no_relevant_result")
        fixture.evidence["items"] = [fixture.evidence["items"][1]]
        result = fixture.finish()
        self.assertFalse(result["research_complete"])
        self.assertIn(("AAA", "News Title"), result["pending_fields"])
        self.assertEqual(result["earnings_dates_added"], 1)
        self.assertTrue((fixture.output / "extended_chatgpt_reviewed.csv").exists())

    def test_pinned_verification_rechecks_strict_quality_before_certifying_completion(self):
        fixture = self.fixture()
        fixture.log.update(coverage_policy={"version": 2}, source_checks=[])
        fixture.log["attempts"][0].update(outcome="checked_no_relevant_result")
        fixture.evidence["items"] = [fixture.evidence["items"][1]]
        result = fixture.finish()
        status_path = fixture.output / "full_run_status.json"
        result["research_complete"] = True
        status_path.write_text(json.dumps(result))
        manifest_path = fixture.output / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["full_run_status.json"] = digest(status_path)
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "research quality"):
            verify_saved(fixture.output, "a" * 40)


if __name__ == "__main__":
    unittest.main()
