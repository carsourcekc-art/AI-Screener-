"""Continuation-index coverage without HTTP or ticker-specific fixtures."""
from datetime import date
from unittest.mock import Mock

import pytest

from collectors.insider_history import DEFAULT_MAX_HISTORY_FILINGS, form4_history_candidates


START, END = date(2026, 4, 5), "2026-10-02"


def index(forms=(), accessions=None, docs=None, dates=None):
    n = len(forms)
    return {"form": list(forms), "accessionNumber": accessions or [str(i + 1) for i in range(n)],
            "primaryDocument": docs or ["form4.xml"] * n,
            "filingDate": dates or ["2026-09-25"] * n}


def page(number=1, start="2026-04-05", end="2026-09-25", count=None):
    out = {"name": f"CIK0000000001-submissions-{number:03}.json",
           "filingFrom": start, "filingTo": end}
    if count is not None:
        out["filingCount"] = count
    return out


def plan(recent=None, files=None, loader=None, **kwargs):
    loader = loader or Mock(return_value=index())
    result = form4_history_candidates(
        {"recent": recent if recent is not None else index(), "files": files or []},
        START, END, 1, loader, **kwargs)
    return result, loader


def test_recent_only_requires_no_page_requests():
    result, loader = plan(index(["4"]))
    assert not result.reason
    assert len(result.candidates) == 1
    assert result.pages_loaded == 0
    loader.assert_not_called()


def test_one_overlapping_page_recovers_form4_and_deduplicates_recent_accession():
    loader = Mock(return_value=index(["4", "4"], accessions=["1", "2"],
                                    docs=["xslF345X06/form4.xml", "form4.xml"]))
    result, _ = plan(index(["4"], accessions=["1"]), [page(count=2)], loader)
    assert not result.reason
    assert [row[1] for row in result.candidates] == ["2", "1"]
    assert result.pages_loaded == 1
    loader.assert_called_once_with("CIK0000000001-submissions-001.json")


def test_two_pages_needed_inclusive_boundaries_and_sorting():
    loader = Mock(side_effect=[index(["4"], accessions=["2"], dates=[END]),
                              index(["4"], accessions=["1"], dates=[START.isoformat()])])
    result, _ = plan(files=[page(1, end=END, count=1), page(2, count=1)], loader=loader)
    assert not result.reason
    assert [row[0].isoformat() for row in result.candidates] == [END, START.isoformat()]
    assert loader.call_count == 2


def test_irrelevant_old_or_future_pages_are_not_requested():
    result, loader = plan(files=[page(start="2025-01-01", end="2025-12-31"),
                                page(2, start="2026-10-03", end="2026-12-31")])
    assert not result.reason and not result.candidates
    loader.assert_not_called()


def test_three_overlapping_pages_reject_before_any_page_requests():
    result, loader = plan(files=[page(1), page(2), page(3)])
    assert not result.candidates and "page limit" in result.reason
    loader.assert_not_called()


def test_duplicate_same_page_is_requested_once():
    result, loader = plan(files=[page(), page()])
    assert not result.reason and result.pages_loaded == 1
    assert loader.call_count == 1


def test_conflicting_page_metadata_rejects_without_requests():
    result, loader = plan(files=[page(), page(end="2026-09-26")])
    assert "conflicting" in result.reason and not result.candidates
    loader.assert_not_called()


@pytest.mark.parametrize("name", [None, "../CIK0000000001-submissions-001.json",
                                 "https://example.com/page.json", "CIK0000000002-submissions-001.json"])
def test_only_same_cik_continuation_filenames_are_allowed(name):
    metadata = page()
    metadata["name"] = name
    result, loader = plan(files=[metadata])
    assert "name unavailable or invalid" in result.reason
    loader.assert_not_called()


@pytest.mark.parametrize("metadata", [{}, {"filingFrom": "invalid", "filingTo": END},
                                     {"filingFrom": END, "filingTo": "2026-04-05"}])
def test_unknown_page_coverage_rejects_without_zero(metadata):
    result, loader = plan(index(["4"]), [metadata])
    assert "coverage unknown" in result.reason and not result.candidates
    loader.assert_not_called()


@pytest.mark.parametrize("error,reason", [(RuntimeError("HTTP failure"), "request failed"),
                                        (TimeoutError("budget expired"), "time budget")])
def test_page_failure_discards_recent_partial_history(error, reason):
    result, _ = plan(index(["4"]), [page()], Mock(side_effect=error))
    assert reason in result.reason and not result.candidates
    assert result.pages_loaded == 0


def test_second_page_failure_discards_first_page_and_recent_records():
    loader = Mock(side_effect=[index(["4"], accessions=["2"]), TimeoutError()])
    result, _ = plan(index(["4"]), [page(1), page(2)], loader)
    assert not result.candidates and result.pages_loaded == 1
    assert "time budget" in result.reason


@pytest.mark.parametrize("bad", [{}, {"form": []}, index(["4"]) | {"accessionNumber": []},
                                index(["4"]) | {"form": "4"}])
def test_truncated_or_malformed_page_never_counts_as_complete_empty(bad):
    result, _ = plan(index(["4"]), [page()], Mock(return_value=bad))
    assert not result.candidates and "index" in result.reason


def test_advertised_filing_count_must_match_whole_page():
    result, _ = plan(files=[page(count=2)], loader=Mock(return_value=index(["4"])))
    assert not result.candidates and "count mismatch" in result.reason


def test_page_rows_must_match_advertised_date_range_even_non_form4():
    result, _ = plan(files=[page()], loader=Mock(return_value=index(["8-K"], dates=["2026-09-26"])))
    assert not result.candidates and "dates inconsistent" in result.reason


def test_duplicate_accession_conflict_across_pages_rejects_whole_history():
    result, _ = plan(index(["4"]), [page()], Mock(return_value=index(["4"], docs=["different.xml"])))
    assert not result.candidates and "conflicting duplicate" in result.reason


def test_amendment_in_recent_is_parked_before_requesting_older_pages():
    result, loader = plan(index(["4/A"]), [page()])
    assert "original-line reconciliation" in result.reason and not result.candidates
    loader.assert_not_called()


def test_amendment_found_in_page_is_parked_without_false_aggregate():
    result, _ = plan(index(["4"]), [page()], Mock(return_value=index(["4/A"], accessions=["2"])))
    assert "original-line reconciliation" in result.reason and not result.candidates


def test_form4_limit_applies_after_dedup_across_pages():
    recent = index(["4"] * 20, accessions=[str(i) for i in range(20)])
    result, _ = plan(recent, [page()], Mock(return_value=index(["4"], accessions=["21"])), max_filings=20)
    assert not result.candidates and "filing limit" in result.reason


def test_over_limit_recent_does_not_spend_more_requests():
    result, loader = plan(index(["4"] * 21), [page()], max_filings=20)
    assert "filing limit" in result.reason
    loader.assert_not_called()


def test_non_ps_or_no_filings_can_produce_complete_index_only_after_page_success():
    result, loader = plan(files=[page(count=1)], loader=Mock(return_value=index(["10-Q"])))
    assert not result.reason and not result.candidates and result.pages_loaded == 1
    assert loader.call_count == 1


@pytest.mark.parametrize("date_value", [None, "invalid", "2026-09-25T00:00:00Z"])
def test_unverifiable_form4_date_is_not_silently_ignored(date_value):
    result, _ = plan(files=[page()], loader=Mock(return_value=index(["4"], dates=[date_value])))
    assert not result.candidates and "filing date unavailable" in result.reason


def test_missing_recent_payload_is_not_a_checked_empty_history():
    result = form4_history_candidates({}, START, END, 1, Mock())
    assert "incomplete SEC submission index" in result.reason


@pytest.mark.parametrize("count", [21, 25, DEFAULT_MAX_HISTORY_FILINGS])
def test_complete_history_metadata_can_exceed_new_xml_request_allowance(count):
    result, loader = plan(index(["4"] * count))
    assert not result.reason and len(result.candidates) == count
    loader.assert_not_called()


def test_default_history_cap_rejects_without_loading_continuations():
    result, loader = plan(index(["4"] * (DEFAULT_MAX_HISTORY_FILINGS + 1)), [page()])
    assert not result.candidates and "filing limit" in result.reason
    loader.assert_not_called()


def test_continuation_can_complete_history_above_twenty_after_deduplication():
    recent = index(["4"] * 20, accessions=[str(i) for i in range(20)])
    older = index(["4"] * 10, accessions=[str(i) for i in range(15, 25)])
    result, _ = plan(recent, [page(count=10)], Mock(return_value=older))
    assert not result.reason and len(result.candidates) == 25
    assert result.pages_loaded == 1


def test_page_pushes_metadata_over_cap_without_releasing_partial_history():
    recent = index(["4"] * DEFAULT_MAX_HISTORY_FILINGS)
    older = index(["4"], accessions=["extra"])
    result, _ = plan(recent, [page(count=1)], Mock(return_value=older))
    assert not result.candidates and "filing limit" in result.reason
    assert result.pages_loaded == 1


def test_larger_history_still_rejects_amendment_before_page_requests():
    result, loader = plan(index(["4"] * 25 + ["4/A"]), [page()])
    assert not result.candidates and "original-line reconciliation" in result.reason
    loader.assert_not_called()


def test_amendment_opt_in_only_plans_documents_and_still_checks_all_indexes():
    result, loader = plan(index(['4', '4/A']), allow_amendments=True)
    assert not result.reason and len(result.candidates) == 2
    loader.assert_not_called()
    result, loader = plan(index(['4/A']), [page()], Mock(side_effect=RuntimeError()), allow_amendments=True)
    assert not result.candidates and 'request failed' in result.reason


@pytest.mark.parametrize("missing", ["form", "accessionNumber", "primaryDocument", "filingDate"])
def test_empty_recent_requires_all_arrays_to_verify_complete_empty_history(missing):
    recent = index()
    del recent[missing]
    result, loader = plan(recent)
    assert not result.candidates and "incomplete SEC submission index" in result.reason
    loader.assert_not_called()
