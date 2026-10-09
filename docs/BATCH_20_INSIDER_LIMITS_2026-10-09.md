# Batch 20: separate insider history size from new XML requests

The October 7 output contains 109 of 289 rows with `Not Verified (SEC Form 4 history exceeds filing limit)`. The old 20-document history limit rejected those issuers before fetching any XML, so the persistent document cache could never make progress on them. This batch separates the size of the complete history from the number of new XML requests allowed in one run.

## Process change

`collectors/insider_history.py` exposes `DEFAULT_MAX_HISTORY_FILINGS = 150` and uses it as the default `max_filings`. The limit applies after accession deduplication across the recent index and up to two overlapping continuation pages. It bounds metadata and the eventual document loop; it does not authorize 150 network requests. Missing required recent-index arrays now fail closed, including an empty object that previously looked like a checked empty history. Amendments, incomplete pages, duplicate conflicts and histories above the cap still return no usable candidates.

`InsiderDocumentCache.fetch(..., allow_network=False)` can still return a validated cached document. If that document is unavailable, it raises `InsiderDocumentRequestLimit("SEC Form 4 XML request limit")` without making an HTTP request. Existing issuer validation, immutable accession URL identity, digest checking, TTL and elapsed-deadline checks remain in effect.

The collector integration must use a 150-document metadata cap and retain the existing **20 new XML requests per issuer**, **20-second issuer deadline** and **90-second stage deadline**. Each issuer owns a local successful-new-request count; shared cache counters are diagnostic and cannot implement an issuer allowance under concurrent collection. Increment that local count only when `document.from_cache` is false. Failures already abort the issuer. Pass `allow_network = new_xml_requests < 20`, including after the twentieth success, so cached remaining documents can finish the full history. Skip the existing 0.10-second network pacing sleep on cache hits. Without the cache module, enforce the same local request cap before the direct HTTP branch.

The caller must return unavailable until all eligible documents have been checked and parsed. A completed prefix is never a partial aggregate or a verified zero. Documents saved from that prefix are reusable on later runs.

## Evidence and validation

The saved October 7 CSV was read without modification from `/workspace/scratch/007feb7e4a00/batch2_evening.csv` (SHA-256 `88e6ed393dcf62b76865d87146334b9d76f88e3756bb78005414df7930272789`). Its 289 rows contain 109 history-limit statuses, 168 filing-request failures, six no-filings statuses and six unparsed-transaction statuses. It retains no exact eligible-filing counts for rejected rows, so this evidence cannot establish a distribution above 20 or prove how many of the 109 fit within 150. The 150 cap is a bounded engineering choice, not a measured recovery forecast.

One bounded live submission-index request on October 9 returned:

| Item | Observed result |
| --- | --- |
| Source | `https://data.sec.gov/submissions/CIK0000903651.json` |
| HTTP status / elapsed | 200 / 5.005 seconds |
| Response identity | CIK `0000903651`, `INNODATA INC`, ticker list `["INOD"]` |
| Filing-date window | 2026-04-10 through 2026-10-07, inclusive |
| Eligible recent Form 4 / Form 4/A | 22 / 0 |
| Overlapping continuation pages | 0 |
| New history plan | 22 candidates; empty failure reason |
| XML requests in this probe | 0 |

This source supplies an actual history above the old 20 limit. It validates the metadata planning path only. The probe did not collect or aggregate that issuer's XML and does not establish new live field coverage or numerical accuracy. This observed source does not create an issuer-specific route, override or value in production.

The focused command `.venv/bin/python -m pytest tests/test_insider_history.py tests/test_insider_access.py -q` passed **75 tests**. New tests use a constructed 25-document history with a real issuer-validated XML fixture to demonstrate:

- First process: 20 new XML successes persist, the next missing document exhausts the allowance, and history remains incomplete.
- Second process: 20 verified cache hits plus five new requests complete all 25 documents.
- Third process: 25 verified cache hits complete the history with zero HTTP requests.
- Five previously cached documents at the end can complete the history after twenty new requests earlier in the loop.
- A corrupt entry after allowance exhaustion cannot trigger an extra request; cached reads still obey the elapsed deadline.
- Metadata planning admits 21, 25 and 150 records, but rejects 151, above-cap continuation results, amendments and missing required index arrays without releasing partial candidates.

The constructed test validates persistence, request accounting and completeness; its fixture reuse is not a comparison of 25 independently retrieved SEC filings. Prior batch 16 already demonstrated real 14-document cache accumulation; that evidence is retained and is not repeated here.

## Remaining limits

This repair removes the prefetch blocker for bounded histories above 20. Cold or partly cached histories can still remain unavailable after the request or time budget, and later scheduled runs must actually reach those issuers to make progress. Global cache limits of 4,000 files / 128 MiB and the 45-day TTL can evict documents before a large universe is complete. The fix does not raise those bounds or solve stage-order starvation, Form 4/A reconciliation, larger histories, SEC access failures or ownership-change comparability. Numerical acceptance and population in a fresh scheduled snapshot remain pending.
