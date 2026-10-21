"""Recover real worker schema slips without relaxing source or time checks."""
from copy import deepcopy
import unittest

import test_full_run_contract as fixtures
from screener.chatgpt_supplement import apply_reviewed, normalize_evidence_schema


class EvidenceSchemaNormalizationTests(unittest.TestCase):
    def frame(self):
        return [{"Ticker": "AAA", "News Title": "", "Earnings Date": ""}]

    def apply(self, items):
        return apply_reviewed(self.frame(), {"cutoff": fixtures.CUTOFF,
                              "news_window_start": "2026-10-11T23:59:59-04:00", "items": items})

    def test_exact_confirmed_earnings_field_alias_is_safely_imported(self):
        item = fixtures.story("earnings_date")
        item.update(kind="field_value", field="Earnings Date")
        original = deepcopy(item)
        rows, report = self.apply([item])
        self.assertEqual(rows[0]["Earnings Date"], "2026-11-01")
        self.assertEqual(report["earnings_dates_added"], 1)
        self.assertTrue(report["schema_repairs"])
        self.assertEqual(item, original)

    def test_conversion_needs_exact_field_and_explicit_valid_event_schema(self):
        item = fixtures.story("earnings_date")
        item.update(kind="field_value", field="Earnings Date")
        for patch in ({"confirmation": "estimated"}, {"event_basis": "unknown"},
                      {"value": "Nov 1"}, {"field": "Earnings"}):
            with self.subTest(patch=patch):
                bad = dict(item, **patch)
                rows, report = self.apply([bad])
                self.assertEqual(report["earnings_dates_added"], 0)
                self.assertEqual(rows[0]["Earnings Date"], "")
                self.assertEqual(len(report["rejected"]), 1)

    def test_explicit_publication_date_alias_infers_date_without_inventing_time(self):
        item = fixtures.story()
        item.pop("published_at")
        item.pop("publication_precision")
        item["publication_date"] = "2026-10-14"
        rows, report = self.apply([item])
        self.assertEqual(report["news_added"], 1)
        self.assertEqual(rows[0]["News Published Date"], "2026-10-14")
        self.assertEqual(rows[0]["News Published At"], "")
        self.assertEqual(rows[0]["News Publication Precision"], "date")
        self.assertEqual(len(report["schema_repairs"][0]["repairs"]), 2)

    def test_valid_precision_alias_and_timezone_timestamp_are_preserved(self):
        item = fixtures.story()
        item["date_precision"] = item.pop("publication_precision")
        fixed, notes = normalize_evidence_schema(item)
        self.assertEqual(fixed["publication_precision"], "timestamp")
        self.assertEqual(fixed["published_at"], item["published_at"])
        self.assertTrue(notes)
        item.pop("date_precision")
        fixed, _ = normalize_evidence_schema(item)
        self.assertEqual(fixed["publication_precision"], "timestamp")

    def test_conflicting_alias_rejects_only_that_item_and_keeps_valid_research(self):
        bad = fixtures.story()
        bad.update(publication_precision="date", published_date="2026-10-14",
                   publication_date="2026-10-13")
        good = fixtures.story("earnings_date")
        rows, report = self.apply([bad, good])
        self.assertEqual(report["news_added"], 0)
        self.assertEqual(report["earnings_dates_added"], 1)
        self.assertEqual(rows[0]["Earnings Date"], "2026-11-01")
        self.assertIn("Conflicting", report["rejected"][0]["reason"])
        bad = fixtures.story()
        bad["date_precision"] = "date"
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            normalize_evidence_schema(bad)

    def test_unsupported_precision_and_ambiguous_missing_precision_are_not_guessed(self):
        bad = fixtures.story()
        bad["date_precision"] = "day-ish"
        with self.assertRaisesRegex(ValueError, "date_precision"):
            normalize_evidence_schema(bad)
        bad = fixtures.story()
        bad.pop("publication_precision")
        bad["published_date"] = "2026-10-15"
        with self.assertRaisesRegex(ValueError, "exactly one"):
            normalize_evidence_schema(bad)

    def test_dates_are_not_extracted_from_prose_or_naive_timestamps(self):
        bad = fixtures.story()
        bad.pop("publication_precision")
        bad.pop("published_at")
        bad["publication_evidence"] = "The release says October 14 at noon."
        with self.assertRaisesRegex(ValueError, "exactly one"):
            normalize_evidence_schema(bad)
        bad["published_at"] = "2026-10-14T12:00:00"
        with self.assertRaisesRegex(ValueError, "exactly one"):
            normalize_evidence_schema(bad)

    def test_normalization_does_not_admit_old_future_or_unconfirmed_evidence(self):
        for day in ("2026-10-01", "2026-10-16"):
            with self.subTest(day=day):
                bad = fixtures.story()
                bad.pop("publication_precision")
                bad.pop("published_at")
                bad["publication_date"] = day
                _, report = self.apply([bad])
                self.assertEqual(report["news_added"], 0)
                self.assertEqual(len(report["rejected"]), 1)

    def test_nonobject_candidate_does_not_discard_other_valid_items(self):
        _, report = self.apply([None, fixtures.story()])
        self.assertEqual(report["news_added"], 1)
        self.assertEqual(len(report["rejected"]), 1)

    def test_explicit_actual_reviewer_alias_and_exact_news_field_recover_worker_item(self):
        item = fixtures.story()
        item["actual_reviewer"] = item.pop("reviewed_by")
        item.pop("kind")
        item["field"] = "News Title"
        _, report = self.apply([item])
        self.assertEqual(report["news_added"], 1)
        self.assertEqual(len(report["schema_repairs"][0]["repairs"]), 2)
        item["reviewed_by"] = "someone else"
        _, report = self.apply([item])
        self.assertEqual(report["news_added"], 0)
        self.assertIn("Conflicting", report["rejected"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
