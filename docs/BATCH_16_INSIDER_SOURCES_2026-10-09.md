# Batch 16: incremental SEC Form 4 source access

The 20-second issuer deadline previously discarded all successfully downloaded
documents when a later filing failed. The next run started from the same first
filing. The new `collectors/insider_access.py` saves each individually verified
ownership XML immediately, so repeated bounded runs can complete an issuer's
source set while incomplete activity aggregates remain unavailable.

## Actual source result

The live ALGT submissions response returned HTTP 200 and its checked index
contained 14 eligible, unamended Form 4 filings in the 180-day window ending
2026-10-09. No overlapping continuation index was required. The full source set
was attempted against SEC's raw XML URLs with a 20-second deadline per pass:

| Pass | Cache hits | HTTP requests | New verified XML saved | Elapsed | Source-set result |
| --- | ---: | ---: | ---: | ---: | --- |
| 1 | 0 | 7 | 6 | 20.005 s | Incomplete; last request timed out |
| 2 | 6 | 7 | 6 | 20.004 s | Incomplete; last request timed out |
| 3 | 12 | 2 | 2 | 5.897 s | All 14 documents verified |
| 4 | 14 | 0 | 0 | Under 0.01 s | All 14 loaded from a fresh cache object |

The timeouts consumed the remaining request allowance, with approximately 5 ms
of request/library overhead. This source-only probe checked the submission index
once before the XML passes. Production must charge its refreshed index request
to the same issuer deadline, so its per-pass document throughput can be lower.
Partial passes produce source progress only; they
do not establish zero activity or publish a partial transaction total. This is
one issuer's source-access result, not a new coverage claim for the full 289-name
universe. Issuers above the 20-filing cap and unresolved Form 4/A still remain
unavailable. Full measured requests and accessions are recorded in
`docs/evidence/batch16_insider_document_cache_2026-10-09.json`.

## Identity and persistence

- Cache keys contain issuer CIK, accession, and a hash of the raw XML filename.
  The stored envelope independently records all three and the exact SEC URL.
- The source route accepts only SEC accession syntax and a safe XML basename.
  SEC's `xslF345X…/` display prefix is stripped before requesting the raw XML.
  Redirects to a different filing URL are rejected.
- Every live response and cache hit must parse as `ownershipDocument`, match the
  issuer CIK, declare document type `4`, and contain an ownership transaction
  table. Namespaced SEC XML is accepted; HTML, missing identity, amendments,
  entity declarations, and wrong issuers are rejected.
- Form 4 XML does not necessarily contain its accession. Accession provenance
  therefore comes from the exact immutable SEC filing URL and validated cache
  envelope, never from an inferred XML attribute. The envelope also includes a
  SHA-256 digest to detect payload corruption.
- Individual XML entries expire after 45 wall-clock days, independently of the
  screener target session. New sessions must check submission coverage again but
  may reuse unexpired immutable filing documents.
- Atomic temporary-file replacement prevents a stopped writer from exposing a
  partially written JSON entry. Each XML is capped at 2 MiB; the document cache
  is bounded to 4,000 entries and 128 MiB, evicting oldest writes. Invalid cache
  entries are deleted and refetched; interrupted temporary writes are pruned
  after 60 seconds. Cache write failures preserve verified live
  responses and increment a diagnostic counter.

## Integration hook

Construct one `InsiderDocumentCache(CACHE_DIR)` for the insider stage, preferably
before its 90-second clock starts. Its subdirectory is
`CACHE_DIR/insider_form4_documents`, covered by the existing CI restore/save path
`.cache/smcolab`. CI saves that cache after successful and failed collection.

For each candidate returned by the existing bounded index planner, use:

```python
document = cache.fetch(
    cik, accession, primary_document,
    http=requests, headers=SEC_HEADERS,
    deadline=issuer_deadline, request_timeout=10.0,
)
xml_text = document.text
```

The request timeout is the smaller of 10 seconds and the issuer's remaining
allowance. There is at most one request and no retry per document invocation.
Existing SEC identity/contact headers are passed through unchanged. Cache hits
need no HTTP or SEC pacing sleep. `InsiderDocumentError` explains invalid or
failed sources; `TimeoutError` signals exhausted time. A valid response arriving
after the deadline is persisted before `TimeoutError` is raised, preventing it
from contributing to the current incomplete aggregate while retaining progress.

Keep the checked submission-index coverage, 20-filing cap, amendment rejection,
90-second stage budget, and 20-second issuer budget. Complete every planned
document before running the transaction summarizer. A cache hit is evidence for
one accession only, not evidence that all issuer filings were covered.

## Verification

`tests/test_insider_access.py` has 26 passing tests for real SEC fixture identity,
namespaces, stylesheet removal, cross-instance persistence, progress after later
failure, late-success persistence, corrupt envelopes, wrong CIK/accession/URL,
amendments, invalid/oversized XML, redirected sources, expiry, size/entry eviction,
interrupted atomic-write cleanup,
expired budgets, unsafe routes, and unwritable caches.

The combined access, index-history, and transaction-date suites passed:

```text
python -m pytest tests/test_insider_access.py tests/test_insider_history.py tests/test_insider_transaction_filter.py
61 passed
```

The new module also passed Python compilation. Collector wiring and full-stage
verification are handled in the parent integration pass.
