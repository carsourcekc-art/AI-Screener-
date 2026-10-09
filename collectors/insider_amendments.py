"""Pure, conservative reconciliation of one complete Form 4 filing family.

No HTTP or arithmetic: callers retain the original XML and replacement XML,
including unchanged rows and footnotes. Current collector wiring is unchanged.
Only recent-only complete indexes and one explicit full restatement qualify.
"""
from dataclasses import dataclass
from datetime import date
import re
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class AmendmentResolution:
    original_accession: str = ""
    effective_accession: str = ""
    effective_xml: str = ""
    replaced_accessions: tuple = ()
    reason: str = ""


def _date(value):
    if type(value) is date:
        return value
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("invalid typed date")
    return date.fromisoformat(value)


def _cik(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{1,10}", value) or int(value) == 0:
        raise ValueError("invalid CIK")
    return str(int(value))


def _xml(text, expected_form, cik):
    if not isinstance(text, str) or len(text.encode()) > 2 * 1024 * 1024:
        raise ValueError("missing or oversized XML")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I):
        raise ValueError("unsupported XML entities")
    root = ET.fromstring(text)
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1]
    if (root.tag != "ownershipDocument" or root.findtext("documentType") != expected_form
            or len(root.findall("issuer")) != 1 or len(root.findall("periodOfReport")) != 1):
        raise ValueError("document type mismatch")
    if _cik(root.findtext("issuer/issuerCik")) != cik:
        raise ValueError("issuer mismatch")
    owner_nodes = root.findall("reportingOwner")
    if any(len(n.findall("reportingOwnerId/rptOwnerCik")) != 1 for n in owner_nodes):
        raise ValueError("incomplete reporting-owner identity")
    owners = [_cik(n.findtext("reportingOwnerId/rptOwnerCik")) for n in owner_nodes]
    if not owners or len(set(owners)) != len(owners):
        raise ValueError("missing or duplicate reporting owners")
    period = _date(root.findtext("periodOfReport"))
    if expected_form == "4/A" and len(root.findall("dateOfOriginalSubmission")) != 1:
        raise ValueError("missing or duplicate original date")
    if expected_form == "4" and root.find("dateOfOriginalSubmission") is not None:
        raise ValueError("original declares amendment date")
    original_date = _date(root.findtext("dateOfOriginalSubmission")) if expected_form == "4/A" else None
    return root, frozenset(owners), period, original_date


def _titles(root):
    nodes = root.findall("nonDerivativeTable/*/securityTitle")
    if not nodes or any(n.find("footnoteId") is not None for n in nodes):
        raise ValueError("unknown security scope")
    def title(n):
        v = n.findtext("value")
        if not v or not v.strip():
            raise ValueError("missing security title")
        return " ".join(v.casefold().split())
    titles = frozenset(title(n) for n in nodes)
    underlying = root.findall("derivativeTable/*/underlyingSecurity/underlyingSecurityTitle")
    if any(n.find("footnoteId") is not None for n in underlying):
        raise ValueError("unknown underlying security scope")
    if any(title(n) not in titles for n in underlying):
        raise ValueError("unknown derivative class scope")
    return titles


def _full_restatement(root, original_day):
    # Narrow positive declaration, with its original date independently checked.
    pattern = re.compile(r"^This Form 4/A restates in its entirety the original Form 4 filed on (\d{1,2})/(\d{1,2})/(\d{4})(?:\s|\.)")
    for node in root.findall("footnotes/footnote"):
        match = pattern.match((node.text or "").strip())
        if match and date(int(match[3]), int(match[1]), int(match[2])) == original_day:
            return True
    return False


def resolve_full_restatement_family(submission_filings, documents, original_accession,
                                    issuer_cik, as_of):
    """Return one original family's effective immutable filing, or a blocker.

    ``submission_filings`` is SEC's full ``filings`` object. Continuation pages
    are currently rejected. ``documents`` maps exact index accessions to raw
    source XML strings verified against their immutable SEC URLs by the caller.
    Every original on the original filing date and every amendment filed between
    that date and ``as_of`` must be supplied, including unrelated amendments.
    Missing records return no effective XML. Multiple same-family amendments,
    owner/period changes, class changes and partial amendments are rejected.
    This does not resolve other issuer families or assert whole-window coverage.
    """
    try:
        cutoff, cik = _date(as_of), _cik(str(issuer_cik))
        if not isinstance(submission_filings, dict) or submission_filings.get("files") != []:
            raise ValueError("original-date/index coverage incomplete")
        index = submission_filings.get("recent")
        keys = ("form", "accessionNumber", "filingDate", "primaryDocument")
        if not isinstance(index, dict) or any(not isinstance(index.get(k), list) for k in keys):
            raise ValueError("incomplete submission index")
        if len({len(index[k]) for k in keys}) != 1:
            raise ValueError("truncated submission index")
        rows = {}
        for form, accession, filed, primary in zip(*(index[k] for k in keys)):
            day = _date(filed)
            if form not in {"4", "4/A"}:
                continue
            if not isinstance(accession, str) or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession):
                raise ValueError("invalid accession")
            if not isinstance(primary, str) or not primary.strip():
                raise ValueError("missing primary document")
            item = (form, day, primary)
            if accession in rows and rows[accession] != item:
                raise ValueError("conflicting duplicate accession")
            rows[accession] = item
        original_meta = rows.get(original_accession)
        if not original_meta or original_meta[0] != "4" or original_meta[1] > cutoff:
            raise ValueError("original unavailable at cutoff")
        original_day = original_meta[1]
        original = _xml(documents.get(original_accession), "4", cik)
        if original[2] > original_day:
            raise ValueError("original chronology invalid")
        original_scope = _titles(original[0])
        day_originals = [(acc, _xml(documents.get(acc), "4", cik))
                         for acc, (form, day, _) in rows.items()
                         if form == "4" and day == original_day]
        originals = [acc for acc, parsed in day_originals if parsed[1:3] == original[1:3]]
        if originals != [original_accession]:
            raise ValueError("multiple matching originals")
        replacements = []
        for accession, (form, day, primary) in rows.items():
            if form == "4/A" and original_day <= day <= cutoff:
                parsed = _xml(documents.get(accession), form, cik)
                if parsed[3] > day or parsed[2] > day:
                    raise ValueError("amendment chronology invalid")
                same_owner = parsed[1] == original[1]
                owner_overlap = bool(parsed[1] & original[1])
                same_period = parsed[2] == original[2]
                same_day = parsed[3] == original_day
                if same_day:
                    matching_day_owner = any(other[1:3] == parsed[1:3]
                                             for _, other in day_originals)
                    if not matching_day_owner:
                        raise ValueError("unresolved original-date owner/period identity")
                if owner_overlap and ((same_day and not (same_owner and same_period))
                                      or (same_owner and same_period and not same_day)):
                    raise ValueError("unresolved owner/period/amendment chain")
                if same_owner and same_period and same_day:
                    if _titles(parsed[0]) != original_scope:
                        raise ValueError("security scope changed")
                    if not _full_restatement(parsed[0], original_day):
                        raise ValueError("partial or unproven full restatement")
                    replacements.append(accession)
        if len(replacements) > 1:
            raise ValueError("multiple amendments require chain reconciliation")
        effective = replacements[0] if replacements else original_accession
        return AmendmentResolution(original_accession, effective, documents[effective],
                                   (original_accession,) if replacements else ())
    except (ValueError, TypeError, KeyError, ET.ParseError, AttributeError) as exc:
        return AmendmentResolution(reason=str(exc))


@dataclass(frozen=True)
class EffectiveFiling:
    filed: date
    accession: str
    primary_document: str
    form: str
    xml: str
    original_accession: str
    full_restatement_verified: bool = False


@dataclass(frozen=True)
class HistoryResolution:
    records: tuple = ()
    reason: str = ""


def reconcile_verified_history(submission_filings, documents, candidates,
                               issuer_cik, as_of, *, cutoff):
    """Resolve every eligible amendment before returning any window records.

    Candidate tuples are ``(filed, accession, primary_document, form)``. Their
    exact set must equal the full index's Form 4/4A set in [cutoff, as_of]. Every
    amendment's uniquely identified original must also belong to that window.
    The family resolver checks all date candidates and subsequent amendments;
    no partial amendment, outside-window original or unresolved chain passes.
    The caller verifies immutable source URLs before supplying documents.
    """
    try:
        start, end = _date(cutoff), _date(as_of)
        cik = _cik(str(issuer_cik))
        if start > end:
            raise ValueError("invalid window")
        if not isinstance(submission_filings, dict) or submission_filings.get("files") != []:
            raise ValueError("whole index coverage incomplete")
        index = submission_filings.get("recent")
        keys = ("form", "accessionNumber", "filingDate", "primaryDocument")
        if not isinstance(index, dict) or any(not isinstance(index.get(k), list) for k in keys):
            raise ValueError("incomplete submission index")
        if len({len(index[k]) for k in keys}) != 1:
            raise ValueError("truncated submission index")
        all_rows = {}
        for form, acc, filed, primary in zip(*(index[k] for k in keys)):
            day = _date(filed)
            if form not in {"4", "4/A"}:
                continue
            if not isinstance(acc, str) or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", acc):
                raise ValueError("invalid accession")
            if not isinstance(primary, str) or not primary.strip():
                raise ValueError("missing primary document")
            row = (day, acc, primary, form)
            if acc in all_rows and all_rows[acc] != row:
                raise ValueError("conflicting duplicate accession")
            all_rows[acc] = row
        expected = {acc: row for acc, row in all_rows.items() if start <= row[0] <= end}
        supplied = {}
        for candidate in candidates:
            filed, acc, primary, form = candidate
            day = filed if type(filed) is date else _date(filed)
            row = (day, acc, primary, form)
            if acc in supplied:
                raise ValueError("duplicate candidate")
            supplied[acc] = row
        if supplied != expected:
            raise ValueError("candidate window does not match complete index")
        parsed = {acc: _xml(documents.get(acc), row[3], cik) for acc, row in expected.items()}
        replacements = {}
        consumed = set()
        for accession, row in expected.items():
            if row[3] != "4/A":
                continue
            amendment = parsed[accession]
            original_day = amendment[3]
            matches = []
            for original_acc, original_row in all_rows.items():
                if original_row[3] == "4" and original_row[0] == original_day:
                    original = _xml(documents.get(original_acc), "4", cik)
                    if original[1:3] == amendment[1:3]:
                        matches.append(original_acc)
            if len(matches) != 1:
                raise ValueError("amendment original linkage not unique")
            original_acc = matches[0]
            if original_acc not in expected:
                raise ValueError("amendment original outside candidate window")
            result = resolve_full_restatement_family(submission_filings, documents,
                                                    original_acc, cik, as_of)
            if result.reason:
                raise ValueError(result.reason)
            if result.effective_accession != accession or result.replaced_accessions != (original_acc,):
                raise ValueError("amendment not consumed by verified replacement")
            if original_acc in replacements:
                raise ValueError("unresolved multiple amendment chain")
            replacements[original_acc] = accession
            consumed.add(accession)
        required = {acc for acc, row in expected.items() if row[3] == "4/A"}
        if consumed != required:
            raise ValueError("unresolved amendment remains in window")
        effective = []
        for accession, row in expected.items():
            if row[3] != "4":
                continue
            effective_acc = replacements.get(accession, accession)
            target = expected[effective_acc]
            effective.append(EffectiveFiling(target[0], effective_acc, target[2], target[3],
                                            documents[effective_acc], accession,
                                            effective_acc != accession))
        return HistoryResolution(tuple(sorted(effective, key=lambda r: (r.filed, r.accession), reverse=True)))
    except (ValueError, TypeError, KeyError, ET.ParseError, AttributeError) as exc:
        return HistoryResolution(reason=str(exc))
