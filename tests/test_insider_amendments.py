"""Real SEC original/competitor/all-amendment evidence at a historical cutoff."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from collectors.insider_amendments import resolve_full_restatement_family

FIXTURES = Path(__file__).parent / "fixtures" / "amendments_oct9"
ORIGINAL = "0001610717-26-000292"
COMPETITOR = "0001610717-26-000291"
AMENDMENT = "0001610717-26-000328"


def sources():
    index = json.loads((FIXTURES / "issuer_submissions.json").read_text())["filings"]
    docs = {p.stem: p.read_text() for p in FIXTURES.glob("*.xml")}
    return index, docs


def resolve(index=None, docs=None, cutoff="2026-07-08"):
    real_index, real_docs = sources()
    return resolve_full_restatement_family(real_index if index is None else index,
        real_docs if docs is None else docs, ORIGINAL, "0001611115", cutoff)


def test_real_complete_day_and_all_in_period_amendments_identify_full_restatement():
    index, docs = sources()
    relevant = [a for a, f, d in zip(index['recent']['accessionNumber'], index['recent']['form'], index['recent']['filingDate']) if f == '4/A' and '2026-06-24' <= d <= '2026-07-08']
    assert len(relevant) == 9 and all(a in docs for a in relevant)
    result = resolve(index, docs)
    assert not result.reason
    assert result.effective_accession == AMENDMENT
    assert result.replaced_accessions == (ORIGINAL,)
    assert result.effective_xml == docs[AMENDMENT]  # Preserve every line and footnote.
    root = ET.fromstring(result.effective_xml)
    rows = root.findall('nonDerivativeTable/nonDerivativeTransaction')
    assert len(rows) == 3
    assert [r.findtext('transactionCoding/transactionCode') for r in rows] == ['M', 'M', 'S']
    assert root.findtext('nonDerivativeTable/nonDerivativeTransaction[3]/transactionAmounts/transactionShares/value') == '17950'
    assert len(root.findall('derivativeTable/derivativeTransaction')) == 2


def test_real_original_at_original_date_does_not_use_future_amendment():
    index, docs = sources()
    del docs[AMENDMENT]
    result = resolve(index, docs, '2026-06-24')
    assert not result.reason and result.effective_accession == ORIGINAL
    assert result.effective_xml == docs[ORIGINAL] and not result.replaced_accessions


def test_current_window_remains_blocked_when_later_amendment_documents_missing():
    result = resolve(cutoff='2026-10-09')
    assert result.reason and not result.effective_xml


@pytest.mark.parametrize('missing', [COMPETITOR, AMENDMENT, '0001610717-26-000295', '0001610717-26-000335'])
def test_any_required_original_or_amendment_missing_blocks_even_unrelated(missing):
    index, docs = sources()
    del docs[missing]
    result = resolve(index, docs)
    assert result.reason and not result.effective_xml


def test_a_second_matching_original_rejects_instead_of_selecting_first():
    index, docs = sources()
    docs[COMPETITOR] = docs[COMPETITOR].replace('0002021724', '0002067605')
    assert 'multiple matching originals' in resolve(index, docs).reason


@pytest.mark.parametrize('old,new,reason', [
    ('This Form 4/A restates in its entirety the original Form 4 filed on', 'This Form 4/A adds lines to the original Form 4 filed on', 'partial'),
    ('2026-06-24</dateOfOriginalSubmission>', '2026-06-26</dateOfOriginalSubmission>', 'chain'),
    ('2026-06-22</periodOfReport>', '2026-06-23</periodOfReport>', 'period'),
    ('<value>Common Stock</value>', '<value>Class B Common Stock</value>', 'scope'),
    ('0001611115</issuerCik>', '0001611116</issuerCik>', 'issuer'),
])
def test_unknown_replacement_scope_identity_and_linkage_are_rejected(old, new, reason):
    index, docs = sources()
    assert old in docs[AMENDMENT]
    docs[AMENDMENT] = docs[AMENDMENT].replace(old, new)
    assert reason in resolve(index, docs).reason


def test_two_same_family_amendments_reject_unresolved_ordering():
    index, docs = sources()
    docs['0001610717-26-000329'] = docs[AMENDMENT]
    assert 'multiple amendments' in resolve(index, docs).reason


def test_declared_original_day_must_match_restatement_sentence():
    index, docs = sources()
    docs[AMENDMENT] = docs[AMENDMENT].replace('filed on 6/24/2026', 'filed on 6/23/2026')
    assert 'partial' in resolve(index, docs).reason


def test_unchecked_continuation_coverage_rejects():
    index, docs = sources()
    index['files'] = [{'name': 'unloaded.json'}]
    assert 'coverage incomplete' in resolve(index, docs).reason


def test_truncated_index_rejects_before_publishing_effective_xml():
    index, docs = sources()
    index['recent']['form'].pop()
    result = resolve(index, docs)
    assert 'truncated' in result.reason and not result.effective_xml


def test_wrong_form_and_entity_xml_reject():
    index, docs = sources()
    docs[AMENDMENT] = docs[AMENDMENT].replace('<documentType>4/A</documentType>', '<documentType>4</documentType>')
    assert 'type mismatch' in resolve(index, docs).reason
    docs[AMENDMENT] = '<!DOCTYPE ownershipDocument>' + docs[AMENDMENT]
    assert 'entities' in resolve(index, docs).reason


def test_malformed_typed_original_date_rejects():
    index, docs = sources()
    docs[AMENDMENT] = docs[AMENDMENT].replace('2026-06-24</dateOfOriginalSubmission>', '06/24/2026</dateOfOriginalSubmission>')
    assert 'typed date' in resolve(index, docs).reason


def test_security_title_footnote_requires_scope_review():
    index, docs = sources()
    docs[AMENDMENT] = docs[AMENDMENT].replace('<value>Common Stock</value>', '<value>Common Stock</value><footnoteId id="F1"/>', 1)
    assert 'security scope' in resolve(index, docs).reason


def test_additional_reporting_owner_with_missing_identity_is_not_ignored():
    index, docs = sources()
    docs[AMENDMENT] = docs[AMENDMENT].replace('</ownershipDocument>', '<reportingOwner><reportingOwnerId/></reportingOwner></ownershipDocument>')
    assert 'reporting-owner identity' in resolve(index, docs).reason


def test_conflicting_accession_metadata_rejects():
    index, docs = sources()
    recent = index['recent']
    for key in ('form', 'accessionNumber', 'filingDate', 'primaryDocument'):
        recent[key].append({'form': '4', 'accessionNumber': ORIGINAL, 'filingDate': '2026-06-25', 'primaryDocument': 'form4.xml'}[key])
    assert 'conflicting duplicate accession' in resolve(index, docs).reason


def controlled_window():
    # Explicitly synthetic complete metadata; all three XML sources are real.
    _, docs = sources()
    index = {'files': [], 'recent': {
        'form': ['4', '4', '4/A'],
        'accessionNumber': [ORIGINAL, COMPETITOR, AMENDMENT],
        'filingDate': ['2026-06-24', '2026-06-24', '2026-07-08'],
        'primaryDocument': ['form4.xml', 'form4.xml', 'form4a.xml']}}
    return index, docs


def window_candidates(index, start='2026-06-24', end='2026-07-08'):
    r = index['recent']
    return [(d, a, p, f) for f, a, d, p in zip(r['form'], r['accessionNumber'], r['filingDate'], r['primaryDocument']) if f in {'4', '4/A'} and start <= d <= end]


def window(index, docs, candidates=None, cutoff='2026-06-24', as_of='2026-07-08'):
    from collectors.insider_amendments import reconcile_verified_history
    return reconcile_verified_history(index, docs, window_candidates(index, cutoff, as_of) if candidates is None else candidates, '1611115', as_of, cutoff=cutoff)


def test_controlled_complete_window_replaces_once_and_preserves_unrelated_original():
    index, docs = controlled_window()
    result = window(index, docs)
    assert not result.reason
    assert {r.accession for r in result.records} == {AMENDMENT, COMPETITOR}
    amended = next(r for r in result.records if r.accession == AMENDMENT)
    assert amended.original_accession == ORIGINAL and amended.full_restatement_verified
    assert amended.xml == docs[AMENDMENT]
    unrelated = next(r for r in result.records if r.accession == COMPETITOR)
    assert unrelated.xml == docs[COMPETITOR] and not unrelated.full_restatement_verified


def test_actual_issuer_window_is_not_claimed_complete_by_family_fixture():
    index, docs = sources()
    assert len(window_candidates(index)) == 24
    result = window(index, docs)
    assert result.reason and not result.records


def test_wrapper_rejects_omitted_and_duplicate_candidates():
    index, docs = controlled_window()
    candidates = window_candidates(index)
    assert 'complete index' in window(index, docs, candidates[:-1]).reason
    assert 'duplicate candidate' in window(index, docs, candidates + candidates[:1]).reason


def test_wrapper_rejects_outside_window_original_even_when_source_available():
    index, docs = controlled_window()
    result = window(index, docs, cutoff='2026-07-01')
    assert 'outside candidate window' in result.reason and not result.records


def test_wrapper_rejects_partial_amendment_without_publishing_originals():
    index, docs = controlled_window()
    docs[AMENDMENT] = docs[AMENDMENT].replace('restates in its entirety', 'adds lines to')
    result = window(index, docs)
    assert 'partial' in result.reason and not result.records


def test_wrapper_rejects_every_missing_eligible_xml():
    for missing in (ORIGINAL, COMPETITOR, AMENDMENT):
        index, docs = controlled_window()
        del docs[missing]
        assert window(index, docs).reason and not window(index, docs).records


def test_owner_shift_to_unknown_cik_does_not_silently_retain_original():
    index, docs = sources()
    docs[AMENDMENT] = docs[AMENDMENT].replace('0002067605', '0009999999')
    assert 'owner/period identity' in resolve(index, docs).reason


def test_wrapper_unamended_window_retains_each_xml_without_restatement_flag():
    index, docs = controlled_window()
    result = window(index, docs, as_of='2026-06-24')
    assert not result.reason
    assert {r.accession for r in result.records} == {ORIGINAL, COMPETITOR}
    assert all(not r.full_restatement_verified and r.xml == docs[r.accession] for r in result.records)
