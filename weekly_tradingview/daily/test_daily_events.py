import csv
import json
import tempfile
import unittest
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch
from pyarrow import parquet

from daily_events import (CLINICAL, CORPORATE, COUNT, NEW_FIELDS, add, categories, clinical_events,
                          clinical_prior, collect_clinical, collect_daily, collect_feed, collect_sec,
                          event, identities, same_day, sec_item_fields)
from monthly import prepare_month, read_rows
from run_daily import TYPES, LEGACY_TYPES, create_stock_csv

DAY = date(2026, 12, 30)
CUTOFF = datetime(2026, 12, 31, 3, tzinfo=timezone.utc)
SYMBOL = "NASDAQ:TEST"
STOCK = {SYMBOL: {"name":"TEST","description":"Test Therapeutics Inc.","close":5,
                  "market_cap_basic":25_000_000,"observed_at":CUTOFF.isoformat()}}


def trial(posted="2026-12-30", first="2026-10-10", phase="PHASE2", status="COMPLETED", results=True, milestone="2027-05"):
    return {"hasResults":results,"protocolSection":{
        "identificationModule":{"nctId":"NCT12345678","briefTitle":"Test drug study"},
        "sponsorCollaboratorsModule":{"leadSponsor":{"name":"Test Therapeutics, Inc."}},
        "designModule":{"phases":[phase]},
        "statusModule":{"lastUpdatePostDateStruct":{"date":posted},"studyFirstPostDateStruct":{"date":first},
            "overallStatus":status,"resultsFirstPostDateStruct":{"date":"2026-12-30" if results else "2026-10-10"},
            "completionDateStruct":{"date":milestone,"type":"ESTIMATED"}}}}


class EventTests(unittest.TestCase):
    def test_conservative_date(self):
        self.assertTrue(same_day("2026-12-31T02:01:00Z", DAY, CUTOFF))
        self.assertFalse(same_day("2026-12-31T03:01:00Z", DAY, CUTOFF))
        self.assertFalse(same_day("2026-12-30T03:01:00Z", DAY, CUTOFF))
        self.assertFalse(same_day("2026-12-30", DAY, CUTOFF))

    def test_actual_clinical_diff_and_precision(self):
        current = trial()
        prior = trial(posted="2026-12-29", phase="PHASE1", status="RECRUITING", results=False, milestone="2027-08")
        fields = clinical_events(current, prior, DAY)
        self.assertEqual(set(fields),set(CLINICAL[:-1]))
        self.assertEqual(fields[CLINICAL[1]]["previous"],["PHASE1"])
        self.assertEqual(fields[CLINICAL[4]]["milestones"][0]["precision"], "month")
        self.assertEqual(fields[CLINICAL[4]]["milestones"][0]["date"], "2027-05")
        self.assertTrue(all(x["posted"]==DAY.isoformat() for x in fields.values()))
        self.assertEqual(clinical_events(trial(posted="2026-12-29"), prior, DAY),{})

    def test_missing_history_never_asserts_change(self):
        fields = clinical_events(trial(), None, DAY)
        self.assertEqual(set(fields),{CLINICAL[0],CLINICAL[3]})
        first = clinical_events(trial(first="2026-12-30"), None, DAY)
        self.assertIn(CLINICAL[4],first)
        self.assertNotIn(CLINICAL[1],first)

    def test_history_must_precede_target(self):
        class Client:
            def json(self,url):
                if "history=true" in url:
                    return {"history":{"changes":[{"version":0},{"version":1},{"version":2}]}}
                if url.endswith("/1"):
                    return {"study":trial(posted="2026-12-30")}
                return {"study":trial(posted="2026-12-29")}
        self.assertEqual(clinical_prior(Client(),"NCT12345678",DAY)["protocolSection"]["statusModule"]["lastUpdatePostDateStruct"]["date"],"2026-12-29")

    def test_clinical_pagination_and_count(self):
        class Client:
            def json(self,url):
                if url.endswith("/version"):
                    return {"dataTimestamp":"2026-12-30T14:00:00Z"}
                if "pageToken" in url:
                    return {"studies":[]}
                if "/api/v2/studies?" in url:
                    return {"studies":[trial(first="2026-12-30")],"nextPageToken":"next"}
                if url.endswith("NCT12345678"):
                    return trial(first="2026-12-30")
                raise AssertionError(url)
        with patch("daily_events.collect_sec",return_value={"status":"sampled"}), patch("daily_events.FEEDS",{}):
            rows, status, _ = collect_daily(STOCK,{},DAY,CUTOFF,client=Client())
        self.assertEqual(rows[SYMBOL][COUNT],1)
        self.assertEqual(status["ClinicalTrials.gov"]["status"],"complete")

    def test_unavailable_sources_dont_stop_and_no_false_zero(self):
        class Client:
            def json(self,url): raise TimeoutError
            def get(self,url): raise TimeoutError
        rows, report, _ = collect_daily(STOCK,{},DAY,CUTOFF,client=Client())
        self.assertNotIn(COUNT, rows.get(SYMBOL,{}))
        self.assertEqual(report["ClinicalTrials.gov"]["status"],"unavailable_or_partial")
        self.assertEqual(report["ACCESS Newswire"]["direct_status"],"not_configured")
        self.assertEqual(report["ACCESS Newswire"]["status"],"unavailable_or_partial")

    def test_saved_prior_comparison_without_history_endpoint(self):
        from daily_events import compact_trial
        previous = trial(posted="2026-12-29",phase="PHASE1",status="RECRUITING",results=False,milestone="2027-08")
        class Client:
            def json(self,url):
                if url.endswith("/version"): return {"dataTimestamp":"2026-12-30T10:00:05"}
                if "/api/v2/studies?" in url: return {"studies":[trial()]}
                if url.endswith("NCT12345678"): return trial()
                raise AssertionError(url)
        with patch("daily_events.collect_sec",return_value={}), patch("daily_events.FEEDS",{}), patch("daily_events.clinical_prior",side_effect=AssertionError("should use prior")) as history:
            rows, report, state = collect_daily(STOCK,{},DAY,CUTOFF,client=Client(),
                prior_state={"as_of":"2026-12-29","studies":{"NCT12345678":compact_trial(previous)}})
        history.assert_not_called()
        self.assertEqual(rows[SYMBOL][COUNT],1)
        self.assertIn("trial_phase_changes",rows[SYMBOL])
        self.assertEqual(state["as_of"],"2026-12-30")

    def test_stale_refresh_leaves_count_blank(self):
        class Client:
            def json(self,url): return {"dataTimestamp":"2026-12-29T10:00:05"}
        with patch("daily_events.collect_sec",return_value={}), patch("daily_events.FEEDS",{}):
            rows, report, _ = collect_daily(STOCK,{},DAY,CUTOFF,client=Client())
        self.assertEqual(report["ClinicalTrials.gov"]["status"],"stale_or_unverified_refresh")
        self.assertNotIn(COUNT,rows.get(SYMBOL,{}))

    def test_rss_date_identity_and_dedup(self):
        class Client:
            def get(self,url):
                return b"""<rss><channel>
                <item><title>Test Therapeutics signs a strategic partnership</title><link>http://example.com/new</link><pubDate>Wed, 30 Dec 2026 15:00:00 -0600</pubDate></item>
                <item><title>Test Therapeutics signs a strategic partnership</title><link>https://example.com/old</link><pubDate>Tue, 29 Dec 2026 15:00:00 -0600</pubDate></item>
                <item><title>Unknown Corporation signs a strategic partnership</title><link>https://example.com/unknown</link><pubDate>Wed, 30 Dec 2026 15:00:00 -0600</pubDate></item>
                </channel></rss>"""
        names,tickers = identities(STOCK)
        out = defaultdict(dict)
        report = collect_feed(Client(),"https://example.com/rss","wire",DAY,CUTOFF,names,tickers,out)
        self.assertEqual(report["matched"],1)
        self.assertEqual(len(out[SYMBOL]["partnerships"]),1)
        add(out,SYMBOL,"partnerships",event("2026-12-30T15:30:00-06:00","Test Therapeutics signs a strategic partnership","https://example.com/same","second"))
        self.assertEqual(len(out[SYMBOL]["partnerships"]),1)
        self.assertEqual(out[SYMBOL]["partnerships"][0]["also_reported_by"][0]["url"],"https://example.com/same")

    def test_sec_form_not_confused_with_categories(self):
        self.assertEqual(sec_item_fields("8-K","Item 1.01"),set())
        self.assertEqual(sec_item_fields("8-K","Item 2.02 Item 3.02"),{"earnings_guidance","dilution_financing"})
        self.assertEqual(sec_item_fields("4",""),{"insider_activity"})
        self.assertEqual(sec_item_fields("SC 13D",""),{"institutional_activist_activity"})
        self.assertEqual(categories("Test Therapeutics launches new product"),[])
        self.assertNotIn("earnings_guidance",categories("Test Therapeutics to report quarterly financial results"))

    def test_sec_atom_issuer_only(self):
        class Client:
            def json(self,url):
                return {"0":{"cik_str":123,"ticker":"TEST"}}
            def get(self,url):
                if "type=4&" not in url:
                    return b'<feed xmlns="http://www.w3.org/2005/Atom"></feed>'
                return b"""<feed xmlns="http://www.w3.org/2005/Atom">
                  <entry><title>4 - Test Therapeutics (0000000123) (Issuer)</title><updated>2026-12-30T15:00:00-06:00</updated><link href="https://www.sec.gov/Archives/new"/><summary>Form 4</summary></entry>
                  <entry><title>4 - Test Therapeutics (0000000123) (Reporting)</title><updated>2026-12-30T15:00:00-06:00</updated><link href="https://www.sec.gov/Archives/reporting"/></entry>
                  <entry><title>4 - Test Therapeutics (0000000123) (Issuer)</title><updated>2026-12-29T15:00:00-06:00</updated><link href="https://www.sec.gov/Archives/old"/></entry>
                  </feed>"""
        out = defaultdict(dict)
        _, tickers = identities(STOCK)
        report = collect_sec(Client(), DAY, CUTOFF, tickers, out)
        self.assertEqual(report["matched_filings"],1)
        self.assertEqual(out[SYMBOL]["insider_activity"][0]["url"],"https://www.sec.gov/Archives/new")

    def test_exact_179_plus_14_and_old_month_migration(self):
        self.assertEqual(len(LEGACY_TYPES),179)
        self.assertEqual(len(TYPES),193)
        self.assertEqual(list(TYPES)[:179],list(LEGACY_TYPES))
        self.assertEqual(list(TYPES)[179:],list(NEW_FIELDS))
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            snapshot = root/"incoming.csv"
            create_stock_csv(snapshot,date(2026,12,29),"old","as_collected",STOCK,{}, {})
            with snapshot.open() as stream:
                oldrow = next(csv.DictReader(stream))
            with snapshot.open("w",newline="") as stream:
                wr = csv.DictWriter(stream,fieldnames=LEGACY_TYPES,extrasaction="ignore")
                wr.writeheader(); wr.writerow(oldrow)
            first = root/"first"
            prepare_month(snapshot, STOCK, LEGACY_TYPES, first)
            create_stock_csv(snapshot,DAY,"new","as_collected",STOCK,{}, {},
                             daily_events={SYMBOL:{COUNT:0,"partnerships":[{"title":"signed"}]}})
            second = root/"second"
            prepare_month(snapshot, STOCK, TYPES, second, first, legacy_types=LEGACY_TYPES)
            rows = list(read_rows(second/"2026_12_Nano_Mid.csv", list(TYPES)))
            self.assertTrue(all(rows[0][f]==oldrow[f] for f in LEGACY_TYPES))
            self.assertTrue(all(rows[0][f]=="" for f in NEW_FIELDS))
            self.assertEqual(rows[1][COUNT],"0")
            self.assertEqual(json.loads(rows[1]["partnerships"])[0]["title"],"signed")
            self.assertEqual(parquet.read_table(second/"2026_12_Nano_Mid.parquet")[COUNT].to_pylist(),[None,0])
            with self.assertRaises(ValueError):
                prepare_month(snapshot, STOCK, TYPES, root/"bad", first)
