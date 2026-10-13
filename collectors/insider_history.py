"""Bounded SEC Form 4 submission-index coverage, without partial aggregates.

The caller supplies page retrieval and enforces its existing request deadlines.
An index plan is usable only when every overlapping page has been checked.
Form 4/A remains unavailable until original transaction lines can be linked.
"""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
import re


# This bounds complete source history metadata, not newly fetched XML requests.
# The caller separately limits new document requests and its elapsed deadline.
DEFAULT_MAX_HISTORY_FILINGS = 150


@dataclass(frozen=True)
class Form4History:
    candidates: tuple = ()
    reason: str = ""
    pages_loaded: int = 0


def _date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Invalid SEC date")
    return date.fromisoformat(value)


def acceptance_timestamp(value):
    """Parse SEC public acceptance time, rejecting dates and timezone guesses."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("SEC acceptance timestamp needs an explicit timezone")
    return value.astimezone(timezone.utc)



def submission_filings_at_cutoff(submission_filings, snapshot_cutoff):
    """Give the unchanged amendment resolver the verified public recent index.

    Remove only 4/4A rows whose explicit acceptance is later than the snapshot.
    Unknown times remain present: the history guard must reject uncertainty on
    the cutoff day. No missing originals or amendment linkage are manufactured.
    Continuation metadata is preserved, so the existing resolver still rejects
    unsupported continuation histories. Original input objects are never edited.
    """
    cutoff = acceptance_timestamp(snapshot_cutoff)
    if not isinstance(submission_filings, dict):
        raise ValueError("incomplete SEC submission index")
    recent = submission_filings.get("recent")
    if not isinstance(recent, dict):
        raise ValueError("incomplete SEC submission index")
    forms = recent.get("form")
    acceptance = recent.get("acceptanceDateTime")
    if not isinstance(forms, list):
        raise ValueError("incomplete SEC submission index")
    if acceptance is None:
        return dict(submission_filings)
    if not isinstance(acceptance, list) or len(acceptance) != len(forms):
        raise ValueError("incomplete SEC acceptance timestamp index")
    keep = []
    for position, form in enumerate(forms):
        if str(form).strip() in {"4", "4/A"}:
            try:
                accepted = acceptance_timestamp(acceptance[position])
            except (ValueError, TypeError):
                accepted = None
            if accepted is not None and accepted > cutoff:
                continue
        keep.append(position)
    filtered = {}
    for name, values in recent.items():
        if isinstance(values, list):
            if len(values) != len(forms):
                raise ValueError("incomplete SEC submission index")
            filtered[name] = [values[position] for position in keep]
        else:
            filtered[name] = values
    return {**submission_filings, "recent": filtered}


def _index_candidates(index, start, end, seen, snapshot_cutoff=None):
    if not isinstance(index, dict):
        return "incomplete SEC submission index"
    keys = ("form", "accessionNumber", "primaryDocument", "filingDate")
    if any(key not in index for key in keys):
        return "incomplete SEC submission index"
    arrays = [index.get(key, []) for key in keys]
    if (any(not isinstance(values, list) for values in arrays)
            or len({len(values) for values in arrays}) != 1):
        return "incomplete SEC submission index"
    acceptance = index.get("acceptanceDateTime")
    if snapshot_cutoff is not None and acceptance is not None and (
            not isinstance(acceptance, list) or len(acceptance) != len(arrays[0])):
        return "incomplete SEC acceptance timestamp index"
    for position, (form, accession, document, filed) in enumerate(zip(*arrays)):
        form = str(form).strip()
        if form not in {"4", "4/A"}:
            continue
        try:
            filed = _date(filed)
        except (ValueError, TypeError):
            return "SEC Form 4 filing date unavailable"
        if not start <= filed <= end:
            continue
        if snapshot_cutoff is not None:
            value = acceptance[position] if acceptance is not None else None
            try:
                accepted = acceptance_timestamp(value)
            except (ValueError, TypeError):
                # A filing date earlier than the cutoff's SEC calendar day is a
                # conservative historical eligibility check. Same-day uncertainty
                # must never produce a checked zero or an apparent transaction.
                cutoff_day = snapshot_cutoff.astimezone(ZoneInfo("America/New_York")).date()
                if filed >= cutoff_day:
                    return "SEC Form 4 public acceptance timestamp unavailable on cutoff day"
            else:
                if accepted > snapshot_cutoff:
                    continue
        if (not isinstance(accession, str) or not accession.strip()
                or not isinstance(document, str) or not document.strip()):
            return "incomplete SEC Form 4 history; missing document"
        accession = accession.strip()
        document = document.strip()
        raw_document = re.sub(r"^xslF345X\d+/", "", document)
        signature = (filed, raw_document, form)
        key = accession.replace("-", "")
        if key in seen and seen[key][0] != signature:
            return "conflicting duplicate SEC accession"
        if key not in seen:
            seen[key] = (signature, (filed, accession, document, form))
    return ""


def form4_history_candidates(submission_filings, cutoff, target_date, cik,
                             load_page, *, max_pages=2,
                             max_filings=DEFAULT_MAX_HISTORY_FILINGS,
                             allow_amendments=False, snapshot_cutoff=None):
    """Merge recent and at most two overlapping continuation indexes.

    ``load_page(name)`` returns the continuation JSON object or raises. It must
    observe the caller's issuer and stage deadlines. Any failure returns no
    candidates, so incomplete coverage cannot become an apparently real zero.
    A continuation page has the index arrays at its top level, not under
    ``filings.recent``. No HTTP, retries, credentials, or ticker routing live here.
    ``max_filings`` bounds eligible metadata after deduplication. It must not be
    reused as a per-run XML request limit: previously verified documents may
    complete a larger history without spending another network request.
    """
    try:
        start, end = _date(cutoff), _date(target_date)
        if snapshot_cutoff is not None:
            snapshot_cutoff = acceptance_timestamp(snapshot_cutoff)
        cik_padded = f"{int(cik):010d}"
        if start > end or len(cik_padded) != 10 or int(cik) < 0:
            raise ValueError("Invalid window or CIK")
    except (ValueError, TypeError, OverflowError):
        return Form4History(reason="SEC submission window unavailable")
    if not isinstance(submission_filings, dict) or "recent" not in submission_filings:
        return Form4History(reason="incomplete SEC submission index")
    seen = {}
    reason = _index_candidates(submission_filings["recent"], start, end, seen, snapshot_cutoff)
    if reason:
        return Form4History(reason=reason)
    # Already ambiguous/over-limit recent records cannot improve by spending
    # more page requests. Check those blockers before retrieving continuations.
    if not allow_amendments and any(value[0][2] == "4/A" for value in seen.values()):
        return Form4History(reason="SEC Form 4/A requires original-line reconciliation")
    if len(seen) > max_filings:
        return Form4History(reason="SEC Form 4 history exceeds filing limit")

    pages = submission_filings.get("files", [])
    if not isinstance(pages, list):
        return Form4History(reason="older SEC submission coverage unknown")
    required = {}
    for page in pages:
        try:
            page_start, page_end = _date(page["filingFrom"]), _date(page["filingTo"])
            if page_start > page_end:
                raise ValueError("Reversed page dates")
        except (KeyError, ValueError, TypeError):
            return Form4History(reason="older SEC submission coverage unknown")
        if page_start > end or page_end < start:
            continue
        name = page.get("name")
        if not isinstance(name, str) or not re.fullmatch(
                rf"CIK{cik_padded}-submissions-\d{{3,}}\.json", name):
            return Form4History(reason="older SEC submission page name unavailable or invalid")
        count = page.get("filingCount")
        if count is not None and (type(count) is not int or count < 0):
            return Form4History(reason="older SEC submission page count invalid")
        signature = (page_start, page_end, count)
        if name in required and required[name] != signature:
            return Form4History(reason="conflicting older SEC submission page metadata")
        required[name] = signature
    if len(required) > max_pages:
        return Form4History(reason="older SEC submission history exceeds page limit")

    loaded = 0
    for name, (page_start, page_end, expected_count) in required.items():
        try:
            index = load_page(name)
        except TimeoutError:
            return Form4History(reason="incomplete SEC Form 4 history; time budget", pages_loaded=loaded)
        except Exception:
            return Form4History(reason="older SEC submission page request failed", pages_loaded=loaded)
        loaded += 1
        # A response of {} or a truncated array is not a checked empty page.
        keys = ("form", "accessionNumber", "primaryDocument", "filingDate")
        if not isinstance(index, dict) or any(key not in index for key in keys):
            return Form4History(reason="incomplete older SEC submission index", pages_loaded=loaded)
        reason = _index_candidates(index, start, end, seen, snapshot_cutoff)
        if reason:
            return Form4History(reason=reason, pages_loaded=loaded)
        if expected_count is not None and len(index["form"]) != expected_count:
            return Form4History(reason="incomplete older SEC submission index; filing count mismatch", pages_loaded=loaded)
        try:
            if any(not page_start <= _date(filed) <= page_end for filed in index["filingDate"]):
                raise ValueError("Continuation records outside advertised page")
        except (ValueError, TypeError):
            return Form4History(reason="older SEC submission page dates inconsistent", pages_loaded=loaded)
        if not allow_amendments and any(value[0][2] == "4/A" for value in seen.values()):
            return Form4History(reason="SEC Form 4/A requires original-line reconciliation", pages_loaded=loaded)
        if len(seen) > max_filings:
            return Form4History(reason="SEC Form 4 history exceeds filing limit", pages_loaded=loaded)
    candidates = tuple(sorted((value[1] for value in seen.values()), reverse=True))
    return Form4History(candidates=candidates, pages_loaded=loaded)
