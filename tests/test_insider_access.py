"""Source identity, persistence, and cumulative progress across bounded runs."""
import json
import os
from pathlib import Path
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from collectors.insider_access import (
    MAX_DOCUMENT_BYTES, InsiderDocumentCache, InsiderDocumentError,
    InsiderDocumentRequestLimit, document_identity,
    validate_ownership_xml,
)


CIK = 1341439
ACCESSION = "0001341439-26-000042"
RAW = Path("tests/fixtures/sec_form4_raw_2026-06-02.xml").read_text()


def response(xml=RAW, ok=True):
    return SimpleNamespace(ok=ok, text=xml)


def fetch(cache, http, accession=ACCESSION, **kwargs):
    return cache.fetch(CIK, accession, "xslF345X06/form4.xml", http=http,
                       headers={"User-Agent": "test admin@example.com"},
                       deadline=kwargs.pop("deadline", 100), **kwargs)


def test_raw_url_and_cross_instance_reuse(tmp_path):
    http = SimpleNamespace(get=Mock(return_value=response()))
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    result = fetch(cache, http)
    assert not result.from_cache
    assert result.url == "https://www.sec.gov/Archives/edgar/data/1341439/000134143926000042/form4.xml"
    assert http.get.call_args.kwargs["timeout"] == 10
    assert http.get.call_args.kwargs["headers"]["User-Agent"] == "test admin@example.com"
    fresh_process = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    assert fetch(fresh_process, http).from_cache
    assert http.get.call_count == 1
    assert fresh_process.cache_hits == 1


def test_success_before_later_timeout_survives_and_completes_next_run(tmp_path):
    elapsed = [1.0]
    http = SimpleNamespace(get=Mock(side_effect=[response(), TimeoutError("slow filing")]))
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: elapsed[0])
    # Caller cannot aggregate this issuer yet, but its first source is persisted.
    assert not fetch(cache, http, deadline=20).from_cache
    second = "0001341439-26-000043"
    with pytest.raises(TimeoutError):
        fetch(cache, http, accession=second, deadline=20)
    assert len(list(cache.directory.glob("*.json"))) == 1
    http.get.side_effect = [response()]
    new_run = InsiderDocumentCache(tmp_path, monotonic=lambda: elapsed[0])
    records = [fetch(new_run, http, deadline=20),
               fetch(new_run, http, accession=second, deadline=20)]
    assert [record.from_cache for record in records] == [True, False]
    assert new_run.network_requests == 1
    assert len(list(new_run.directory.glob("*.json"))) == 2


def test_late_success_saved_without_releasing_late_document(tmp_path):
    elapsed = [1.0]
    def slow_get(*args, **kwargs):
        assert kwargs["timeout"] == 2
        elapsed[0] = 4
        return response()
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: elapsed[0])
    http = SimpleNamespace(get=Mock(side_effect=slow_get))
    with pytest.raises(TimeoutError):
        fetch(cache, http, deadline=3)
    elapsed[0] = 1
    assert fetch(InsiderDocumentCache(tmp_path, monotonic=lambda: elapsed[0]), http).from_cache
    assert http.get.call_count == 1


@pytest.mark.parametrize("xml,reason", [
    (RAW.replace("0001341439", "0001362468"), "issuer CIK"),
    (RAW.replace("<documentType>4</documentType>", "<documentType>4/A</documentType>"), "reconciliation"),
    ("<html>SEC display</html>", "invalid ownership XML"),
    ("<ownershipDocument><issuer><issuerCik>1341439</issuerCik></issuer><documentType>4</documentType></ownershipDocument>", "tables unavailable"),
    ("<!DOCTYPE ownershipDocument [<!ENTITY issuer '1341439'>]>" + RAW, "declarations invalid"),
])
def test_unverified_response_never_persisted(tmp_path, xml, reason):
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    http = SimpleNamespace(get=Mock(return_value=response(xml)))
    with pytest.raises(InsiderDocumentError, match=reason):
        fetch(cache, http)
    assert not list(cache.directory.glob("*.json"))


def test_namespaced_real_xml_is_verified():
    namespaced = RAW.replace("<ownershipDocument>", '<ownershipDocument xmlns="urn:sec:ownership">')
    assert validate_ownership_xml(namespaced, CIK).findtext("issuer/issuerCik") == "0001341439"


def test_expected_amendment_xml_can_be_cached_without_becoming_a_form4(tmp_path):
    xml = Path('tests/fixtures/amendments_oct9/0001610717-26-000328.xml').read_text()
    http = SimpleNamespace(get=Mock(return_value=response(xml)))
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    kwargs = dict(http=http, headers={}, deadline=100, expected_form='4/A')
    first = cache.fetch(1611115, '0001610717-26-000328', 'form4a.xml', **kwargs)
    assert not first.from_cache
    second = InsiderDocumentCache(tmp_path, monotonic=lambda: 1).fetch(
        1611115, '0001610717-26-000328', 'form4a.xml', **kwargs)
    assert second.from_cache
    assert http.get.call_count == 1
    with pytest.raises(InsiderDocumentError):
        validate_ownership_xml(xml, 1611115)
    with pytest.raises(InsiderDocumentError):
        validate_ownership_xml(RAW, CIK, expected_form='4/A')


@pytest.mark.parametrize("field,value", [
    ("accession", "000134143926000099"), ("cik", 1362468),
    ("url", "https://www.sec.gov/Archives/edgar/data/1341439/000134143926000099/form4.xml"),
    ("xml", RAW.replace("BERG JEFFREY", "OTHER OWNER")),
])
def test_corrupt_identity_or_payload_refetched(tmp_path, field, value):
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    http = SimpleNamespace(get=Mock(return_value=response()))
    fetch(cache, http)
    path, = cache.directory.glob("*.json")
    record = json.loads(path.read_text())
    record[field] = value
    path.write_text(json.dumps(record))
    assert not fetch(cache, http).from_cache
    assert http.get.call_count == 2


def test_ttl_expiry_is_refetched_across_target_sessions(tmp_path):
    wall = [time.time()]
    cache = InsiderDocumentCache(tmp_path, ttl_seconds=30, wall_clock=lambda: wall[0],
                                 monotonic=lambda: 1)
    http = SimpleNamespace(get=Mock(return_value=response()))
    fetch(cache, http)
    wall[0] += 10
    assert fetch(cache, http).from_cache
    wall[0] += 21
    assert not fetch(cache, http).from_cache
    assert http.get.call_count == 2


def test_cache_entry_and_byte_caps(tmp_path):
    cache = InsiderDocumentCache(tmp_path, max_cache_files=2, monotonic=lambda: 1)
    http = SimpleNamespace(get=Mock(return_value=response()))
    for number in range(4):
        fetch(cache, http, accession=f"0001341439-26-{number:06d}")
        assert len(list(cache.directory.glob("*.json"))) <= 2
    cache.max_cache_bytes = 1
    cache.prune()
    assert not list(cache.directory.glob("*.json"))
    assert not fetch(cache, http).from_cache
    assert not list(cache.directory.glob("*.json"))


def test_expired_budget_does_not_read_or_request(tmp_path):
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 100)
    http = SimpleNamespace(get=Mock())
    with pytest.raises(TimeoutError):
        fetch(cache, http, deadline=99)
    http.get.assert_not_called()


@pytest.mark.parametrize("accession,document", [
    ("1", "form4.xml"), (ACCESSION, "../../form4.xml"),
    (ACCESSION, "https://other.example/form4.xml"), (ACCESSION, "form4.xml?x=1"),
    (ACCESSION, "xslF345X06/../form4.xml"),
])
def test_untrusted_source_paths_rejected(accession, document):
    with pytest.raises(InsiderDocumentError):
        document_identity(CIK, accession, document)


def test_redirected_accession_rejected(tmp_path):
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    resp = response()
    resp.url = "https://www.sec.gov/Archives/edgar/data/1341439/000134143926000099/form4.xml"
    with pytest.raises(InsiderDocumentError, match="accession URL mismatch"):
        fetch(cache, SimpleNamespace(get=Mock(return_value=resp)))
    assert not list(cache.directory.glob("*.json"))


def test_read_only_cache_does_not_lose_validated_live_response(tmp_path, monkeypatch):
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    monkeypatch.setattr("collectors.insider_access.tempfile.NamedTemporaryFile",
                        Mock(side_effect=OSError("read only")))
    result = fetch(cache, SimpleNamespace(get=Mock(return_value=response())))
    assert result.text == RAW
    assert cache.write_errors == 1


def test_invalid_envelope_and_failed_live_response_never_stick(tmp_path):
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    http = SimpleNamespace(get=Mock(return_value=response()))
    fetch(cache, http)
    path, = cache.directory.glob("*.json")
    path.write_text("[]")
    http.get.return_value = response(ok=False)
    with pytest.raises(InsiderDocumentError, match="request failed"):
        fetch(cache, http)
    assert not path.exists()
    http.get.return_value = response()
    assert not fetch(cache, http).from_cache


def test_oversized_xml_never_persisted(tmp_path):
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    http = SimpleNamespace(get=Mock(return_value=response(RAW + " " * MAX_DOCUMENT_BYTES)))
    with pytest.raises(InsiderDocumentError, match="size invalid"):
        fetch(cache, http)
    assert not list(cache.directory.glob("*.json"))


def test_stale_interrupted_writes_pruned_without_removing_active_write(tmp_path):
    cache = InsiderDocumentCache(tmp_path)
    stale = cache.directory / ".form4-stale.tmp"
    fresh = cache.directory / ".form4-fresh.tmp"
    stale.write_text("partial")
    fresh.write_text("active")
    old = time.time() - 61
    os.utime(stale, (old, old))
    cache.prune()
    assert not stale.exists()
    assert fresh.exists()


def test_request_allowance_exhaustion_permits_cache_hit_but_never_missing_request(tmp_path):
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    http = SimpleNamespace(get=Mock(return_value=response()))
    fetch(cache, http)
    assert fetch(cache, http, allow_network=False).from_cache
    with pytest.raises(InsiderDocumentRequestLimit, match="XML request limit"):
        fetch(cache, http, accession="0001341439-26-000043", allow_network=False)
    assert http.get.call_count == 1 and cache.network_requests == 1


def test_twenty_five_document_history_completes_incrementally_without_larger_request_cap(tmp_path):
    accessions = [f"0001341439-26-{number:06d}" for number in range(25)]
    http = SimpleNamespace(get=Mock(return_value=response()))
    statuses = []
    # Each process starts at the same full index and owns its XML allowance.
    # Twenty successes survive the incomplete first run; five finish the next.
    for _ in range(3):
        cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
        new_requests, documents = 0, []
        try:
            for accession in accessions:
                document = fetch(cache, http, accession=accession,
                                 allow_network=new_requests < 20)
                documents.append(document)
                new_requests += not document.from_cache
        except InsiderDocumentRequestLimit:
            complete = False
        else:
            complete = True
        # No caller aggregate is usable until every required document returns.
        statuses.append((complete, len(documents), cache.network_requests, cache.cache_hits))
        assert cache.network_requests <= 20
    assert statuses == [(False, 20, 20, 0), (True, 25, 5, 20), (True, 25, 0, 25)]
    assert http.get.call_count == 25


def test_cached_remainder_can_complete_after_twentieth_new_request(tmp_path):
    http = SimpleNamespace(get=Mock(return_value=response()))
    accessions = [f"0001341439-26-{number:06d}" for number in range(25)]
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    for accession in accessions[20:]:
        fetch(cache, http, accession=accession)
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    new_requests = 0
    for accession in accessions:
        document = fetch(cache, http, accession=accession, allow_network=new_requests < 20)
        new_requests += not document.from_cache
    assert new_requests == cache.network_requests == 20
    assert cache.cache_hits == 5


def test_expired_or_corrupt_cache_is_not_a_hit_after_allowance_exhaustion(tmp_path):
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: 1)
    http = SimpleNamespace(get=Mock(return_value=response()))
    fetch(cache, http)
    path, = cache.directory.glob("*.json")
    record = json.loads(path.read_text())
    record["sha256"] = "corrupt"
    path.write_text(json.dumps(record))
    with pytest.raises(InsiderDocumentRequestLimit):
        fetch(cache, http, allow_network=False)
    assert not path.exists() and http.get.call_count == 1


def test_cached_document_still_observes_deadline_without_network_allowance(tmp_path):
    elapsed = [1]
    cache = InsiderDocumentCache(tmp_path, monotonic=lambda: elapsed[0])
    http = SimpleNamespace(get=Mock(return_value=response()))
    fetch(cache, http)
    elapsed[0] = 20
    with pytest.raises(TimeoutError):
        fetch(cache, http, deadline=20, allow_network=False)
    assert http.get.call_count == 1
