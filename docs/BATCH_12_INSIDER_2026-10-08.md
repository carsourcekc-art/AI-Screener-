# Batch 12: bounded SEC insider history continuation

Date: 2026-10-08 UTC.

## Result

Implemented and integrated a shared helper for the remaining older-submission-index coverage gap. It can merge the recent SEC index with at most two overlapping continuation pages, deduplicate accession documents, and return usable candidates only after all required pages succeed. The helper has 33 passing tests; the complete insider test group has 84 passing tests. The next new daily output check remains separate.

This improves the input history for existing Insider Buy/Sell Count 180D, Buy/Sell/Net Shares 180D, Buy/Sell/Net Value 180D and latest-transaction fields. It is **one shared process improvement**, not eight newly accepted accuracy fields. Their already completed transaction calculations are preserved. No ticker-specific routing or values were added.

## Practical limits

The [SEC's official API documentation](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) explains that the recent index includes at least one year or 1,000 filings, whichever is more; additional history is listed in continuation files with date ranges. A current 180-day run usually needs only the recent index. This improvement mainly helps historical as-of windows or a genuinely overlapping continuation page. No measured current-day coverage gain is claimed.

Form 4/A amendments remain unavailable when the original transaction lines cannot be identified. The amendment can add, replace or explain selected lines; replacing the whole original filing or adding both versions would be guessing. The helper rejects an amended history before extra continuation requests when already visible in recent records, and after reading a continuation when first discovered there.

Missing pages, malformed metadata, truncated arrays, advertised-count mismatches, inconsistent date ranges, conflicting duplicates, more than two required pages or more than 20 eligible Form 4 documents all return no usable candidates with an explicit reason. Incomplete history cannot silently become zero or a partial aggregate. Non-P/S and derivative-only documents still follow the existing checked-history calculations.

Existing 20-second issuer and 90-second stage deadlines, six workers, 20 XML-document cap and missing-data behavior are retained by the integration below. At most two additional index GETs occur only when relevant continuation pages exist. No retries, new credentials, extra source provider, or unbounded crawl are introduced.

Standalone single-cell Colab use remains supported when neither helper import is available. A small recent-only fallback preserves verified counts, shares, values and checked-empty histories from the original process. Overlapping older pages and ambiguous amendments stay explicitly unavailable in that mode; no continuation requests or partial aggregates are introduced. Four tests block both module imports and exercise the actual collector fallback.

## Integration instructions for the root owner

The integration below is now applied in `fetch_insider_data`; the already tested transaction summarizer is unchanged. This replaces the index-selection block through the amendment/sort/filing-limit checks:

```python
from insider_history import form4_history_candidates

submission_filings = response.json().get("filings", {})
cutoff = (
    pd.Timestamp(TARGET_DATE_STR) - pd.Timedelta(days=INSIDER_LOOKBACK_DAYS)
).date()

def load_submission_page(name):
    remaining = issuer_deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("SEC issuer/stage budget exhausted")
    page_response = requests.get(
        f"https://data.sec.gov/submissions/{name}",
        headers=SEC_HEADERS,
        timeout=min(5.0, max(0.1, remaining)),
    )
    if not page_response.ok:
        raise RuntimeError("SEC continuation request failed")
    payload = page_response.json()
    if time.monotonic() >= issuer_deadline:
        raise TimeoutError("SEC issuer/stage budget exhausted")
    return payload

history = form4_history_candidates(
    submission_filings, cutoff, TARGET_DATE_STR, cik,
    load_submission_page, max_pages=2,
    max_filings=INSIDER_MAX_FORM4_FILINGS,
)
if history.reason:
    result["Insider Activity Flag"] = f"Not Verified ({history.reason})"
    return result
if time.monotonic() >= issuer_deadline:
    result["Insider Activity Flag"] = "Not Verified (incomplete SEC Form 4 history; time budget)"
    return result
candidates = list(history.candidates)
```

Use the existing sibling-module import convention; `from collectors.insider_history` can be a fallback where AST-loaded tests run with the repository root on the import path. Do not silently continue with a partial recent index if the helper import fails.

Both insider cache acceptance and write schema are bumped from 5 to 6. Otherwise a same-day schema-5 result saying an older page was required could hide this improvement. Input-basis and target-date matching are retained.

Updated the older-page test in `tests/test_insider_aggregation.py`: an overlapping page now needs a valid same-CIK `name`, complete index arrays, optional matching `filingCount`, and a successful page response. Added actual production-fetch tests for checked-empty continuation, recovered purchase, cross-index deduplication, failed continuation preserving missing counts, and deadlines before/after the page request and after index planning. An irrelevant older page makes no continuation requests and preserves the existing checked-empty behavior.

## Verification

`python -m pytest -q tests/test_insider_history.py`: **33 passed**. Fixtures are synthetic SEC-shaped indexes, deliberately not represented as live provider retrievals.

`python -m pytest -q tests/test_insider_history.py tests/test_insider_budget.py tests/test_insider_aggregation.py tests/test_insider_transaction_filter.py`: **84 passed**, including the real production-fetch integration, standalone Colab behavior and existing calculation safeguards.

Covered: zero/one/two/three continuation pages; inclusive as-of boundaries; irrelevant pages; validated same-CIK filenames; duplicate page and accession handling; conflicting metadata; missing/invalid ranges; request and deadline failures; empty/malformed/truncated pages; filing-count mismatch; page date mismatch; amendments in recent and continuation indexes; original filing cap; non-Form-4-only pages; and invalid filing dates. No HTTP calls occur in these tests.

Next verification: full suite, then one genuinely new daily output. Keep amendment-to-original-line reconciliation and inaccessible/over-budget histories later without recycling the completed calculations.
