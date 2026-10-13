"""Actual resumability and exact cutoff tests, with bounded deterministic transport."""
from datetime import datetime, timezone
from types import SimpleNamespace

from collectors.insider_catchup import (run_insider_catchup, get_cached_submission,
                                       get_cached_submission_page)
from collectors.insider_history import form4_history_candidates

CUTOFF = datetime(2026, 10, 12, 21, 0, tzinfo=timezone.utc)


def index(cik, count=2, accepted=None):
    return {"form": ["4"] * count,
            "accessionNumber": [f"{cik:010d}-26-{i:06d}" for i in range(count)],
            "primaryDocument": ["doc.xml"] * count,
            "filingDate": ["2026-10-12"] * count,
            "acceptanceDateTime": accepted or ["2026-10-12T20:00:00Z"] * count}


class Http:
    def __init__(self, count=2):
        self.calls = []
        self.count = count

    def get(self, url, **kwargs):
        self.calls.append(url)
        if "submissions/CIK" in url:
            cik = int(url.split("CIK")[1].split(".")[0])
            return SimpleNamespace(ok=True, json=lambda: {"filings": {"recent": index(cik, self.count), "files": []}})
        cik = int(url.split("/data/")[1].split("/")[0])
        xml = f"<ownershipDocument><documentType>4</documentType><issuer><issuerCik>{cik}</issuerCik></issuer><nonDerivativeTable/></ownershipDocument>"
        return SimpleNamespace(ok=True, text=xml, url=url)


def run(tmp_path, http, symbols=("AAA", "BBB"), cap=3, cutoff=CUTOFF):
    return run_insider_catchup(symbols, {"AAA": {"SEC CIK": 1}, "BBB": {"SEC CIK": 2}},
        http=http, headers={"User-Agent": "test tester@example.com"}, snapshot_cutoff=cutoff,
        cache_dir=tmp_path, deadline=100, max_requests=cap, monotonic=lambda: 1)


def test_resume_uses_saved_index_and_xml_and_rotates(tmp_path):
    http = Http()
    first = run(tmp_path, http, cap=2)
    assert first["requests"] == 2 and first["documents_saved"] == 1
    assert first["issuers"]["AAA"]["available"] == 1
    assert not first["issuers"]["AAA"]["complete"]
    old_xml = http.calls[-1]
    second = run(tmp_path, http, cap=3)
    assert second["documents_saved"] == 2
    assert http.calls[2].endswith("CIK0000000002.json")
    assert http.calls.count(old_xml) == 1
    third = run(tmp_path, http, cap=10)
    assert third["issuers"]["AAA"]["complete"]
    assert third["issuers"]["BBB"]["complete"]
    assert third["documents_saved"] == 1
    assert len(http.calls) == 6  # two indexes, four distinct XMLs
    fourth = run(tmp_path, http, cap=10)
    assert fourth["requests"] == 0 and fourth["documents_saved"] == 0
    assert all(v["complete"] for v in fourth["issuers"].values())


def test_new_cutoff_refreshes_index_but_does_not_reload_immutable_xml(tmp_path):
    http = Http(count=1)
    run(tmp_path, http, symbols=("AAA",), cap=3)
    assert get_cached_submission(tmp_path, 1, CUTOFF) is not None
    later = CUTOFF.replace(hour=22)
    assert get_cached_submission(tmp_path, 1, later) is None
    result = run(tmp_path, http, symbols=("AAA",), cap=3, cutoff=later)
    assert result["requests"] == 1 and result["documents_saved"] == 0
    assert result["issuers"]["AAA"]["complete"]


def history(recent, cutoff=CUTOFF):
    return form4_history_candidates({"recent": recent, "files": []}, "2026-04-15",
        "2026-10-12", 1, lambda name: None, snapshot_cutoff=cutoff)


def test_same_day_later_acceptance_excluded_offsets_compared_as_instants():
    payload = index(1, 3, ["2026-10-12T16:59:00-04:00", "2026-10-12T21:01:00Z", "2026-10-12T21:00:00Z"])
    plan = history(payload)
    assert not plan.reason and len(plan.candidates) == 2
    assert all(len(row) == 4 for row in plan.candidates)
    assert payload["accessionNumber"][1] not in [row[1] for row in plan.candidates]


def test_missing_or_naive_acceptance_on_cutoff_day_never_checked_zero():
    for value in (None, "2026-10-12T20:00:00"):
        plan = history(index(1, 1, [value]))
        assert "acceptance timestamp unavailable" in plan.reason and not plan.candidates
    payload = index(1, 1)
    del payload["acceptanceDateTime"]
    assert history(payload).reason


def test_missing_older_acceptance_conservative_and_invalid_cutoff_rejected():
    payload = index(1, 1, [None])
    payload["filingDate"] = ["2026-10-11"]
    assert not history(payload).reason
    assert "window unavailable" in history(payload, CUTOFF.replace(tzinfo=None)).reason


def test_no_filings_genuinely_checked_empty_and_failures_remain_partial(tmp_path):
    http = Http(count=0)
    result = run(tmp_path, http, symbols=("AAA",), cap=3)
    assert result["issuers"]["AAA"] == {"required": 0, "available": 0, "complete": True, "reason": "", "has_amendments": False}
    class BadHttp(Http):
        def get(self, url, **kwargs):
            return SimpleNamespace(ok=False)
    result = run(tmp_path / "failed", BadHttp(), symbols=("AAA",), cap=3)
    assert not result["issuers"]["AAA"]["complete"]
    assert "request failed" in result["issuers"]["AAA"]["reason"]


def test_continuation_checkpoint_reused_after_request_cap(tmp_path):
    class Paged(Http):
        def get(self, url, **kwargs):
            self.calls.append(url)
            if url.endswith("CIK0000000001.json"):
                return SimpleNamespace(ok=True, json=lambda: {"filings": {"recent": index(1, 0), "files": [{"name": "CIK0000000001-submissions-001.json", "filingFrom": "2026-10-11", "filingTo": "2026-10-12", "filingCount": 1}]}})
            if "submissions-001.json" in url:
                return SimpleNamespace(ok=True, json=lambda: index(1, 1))
            self.calls.pop()
            return super().get(url, **kwargs)
    http = Paged()
    result = run(tmp_path, http, symbols=("AAA",), cap=2)
    assert not result["issuers"]["AAA"]["complete"]
    assert get_cached_submission_page(tmp_path, 1, CUTOFF, "CIK0000000001-submissions-001.json")
    result = run(tmp_path, http, symbols=("AAA",), cap=2)
    assert result["requests"] == 1 and result["issuers"]["AAA"]["complete"]
    assert len(http.calls) == 3


def test_deadline_expired_starts_no_network_and_zero_cap_is_bounded(tmp_path):
    http = Http()
    result = run_insider_catchup(["AAA"], {"AAA": {"SEC CIK": 1}}, http=http, headers={},
        snapshot_cutoff=CUTOFF, cache_dir=tmp_path, deadline=1, max_requests=4, monotonic=lambda: 1)
    assert result["requests"] == 0 and not http.calls and result["stop_reason"] == "time budget"
    result = run(tmp_path, http, cap=0)
    assert result["requests"] == 0 and result["stop_reason"] == "request cap"


def test_bad_index_does_not_block_next_issuer_or_retry_same_issuer(tmp_path):
    class FailsOne(Http):
        def get(self, url, **kwargs):
            if "CIK0000000001" in url:
                self.calls.append(url)
                raise RuntimeError("bounded transport request failed")
            return super().get(url, **kwargs)
    http = FailsOne(count=1)
    result = run(tmp_path, http, cap=10)
    assert not result["issuers"]["AAA"]["complete"]
    assert result["issuers"]["BBB"]["complete"]
    assert sum("CIK0000000001" in url for url in http.calls) == 1


def test_same_day_unknown_acceptance_never_warms_xml_or_claims_complete(tmp_path):
    class MissingAcceptance(Http):
        def get(self, url, **kwargs):
            self.calls.append(url)
            payload = index(1, 1, [None])
            return SimpleNamespace(ok=True, json=lambda: {"filings": {"recent": payload, "files": []}})
    http = MissingAcceptance()
    result = run(tmp_path, http, symbols=("AAA",), cap=3)
    assert result["requests"] == 1 and result["documents_saved"] == 0
    assert not result["issuers"]["AAA"]["complete"]
    assert "acceptance timestamp unavailable" in result["issuers"]["AAA"]["reason"]


def test_public_snapshot_index_filter_preserves_resolver_shape_and_unknowns():
    from collectors.insider_history import submission_filings_at_cutoff
    payload = index(1, 3, ["2026-10-12T20:00:00Z", "2026-10-12T21:01:00Z", None])
    payload["form"] = ["4", "4/A", "4"]
    original = {"recent": payload, "files": []}
    filtered = submission_filings_at_cutoff(original, CUTOFF)
    assert filtered["recent"]["form"] == ["4", "4"]
    assert filtered["recent"]["acceptanceDateTime"] == ["2026-10-12T20:00:00Z", None]
    assert original["recent"]["form"] == ["4", "4/A", "4"]
    assert filtered["files"] == []
    assert "acceptance timestamp unavailable" in form4_history_candidates(filtered,
        "2026-04-15", "2026-10-12", 1, lambda name: None, snapshot_cutoff=CUTOFF).reason
