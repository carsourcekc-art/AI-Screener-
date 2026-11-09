# Screener improvement plan
Date: November 9, 2026
Status: digest marked complete. The initial six financial fields are accepted for output comparability. Reconcile the saved-source versus final-CSV discrepancy before choosing a new test batch.

## Goal

Make the main screener comparable to Finviz in values and layout. Small documented gaps and minor differences are acceptable. Keep four weekly news/digest groups and five year ranges. Keep accepted fields stable, including 50 Day High.

This plan supersedes the earlier digest comparison as the next testing task. Do not use the field lab to retest digest.

## 1. Use the existing reference

Use 1030smuni.csv, supplied for October 30 after close, and saved run 41422503234. A new Finviz export is useful for a later fresh comparison but is not required to start planning or test saved news.

Match the reference date and session for technical calculations. Separate differences caused by a newer quote, estimate or fiscal period from formula errors. Our custom weekly digests and five year ranges need their own checks; Finviz lifetime ranges are not equivalent.

## 2. Complete one source directory

Extend the source ledger in docs/SCREENER_CHANGE_REGISTER_2026-11-02.md. Include APIs, websites and sources previously tested, requested or configured.

For each source list:
1. Supported fields and whether the connected route can search, read URLs, return structured data or summarize supplied text.
2. Account tier, requests/tokens per minute, day or month, resets, shared restrictions and verified date.
3. Working status, strengths, weaknesses, existing evidence and setup still needed.
4. Actual usage and local caps separately from account allowance. Unknown remains UNKNOWN.

Mike reports NVIDIA resets every minute. Verify the account/model allowance and any other quotas before the test. A text model receiving a URL does not prove browsing. A missing published cap does not prove unrestricted access.

Give every suitable source with verified minute only or unrestricted free allowance an opportunity on the selected fields. Compare overall quality and unique gap fills. Continue comparing after a source fills most rows. Use lower allowance sources where they add useful coverage, especially difficult blanks. Pace requests across resets and retain quota ledgers. No paid API or GPT API.

## 3. Retarget the existing test screener

Use ten fixed tickers from the October 30 Finviz file, weighted toward the six fields' blanks and largest mismatches. Keep the same tickers and cutoff for every source. Do not test digest in this field lab.

The older model field lab is digest only and is not used for this batch. The financial CSV comparator remains available for future source comparisons. Its initial six-field batch is closed for output comparability pending source-provenance reconciliation. It makes no API calls. Add bounded API adapters that export candidate CSVs before live source testing. Reuse saved API receipts first; save per field values, sources, dates, missing counts and quota use.

## 4. Digest is complete in the screener

The production digest stack was added on November 8, commit 8badc8e. It is checked off as integrated. Do not include digest in the next field lab. Live provider and factual quality review remain separate follow up work and do not reopen digest development unless a concrete defect appears.

## 5. Current field status

No field from the initial six is confirmed as needing a screener-wide calculation fix. The final 100 ticker screener CSV matches the corresponding Finviz values at displayed precision on every populated row for all six fields; blanks align as well:

| Field | Populated values matching Finviz |
| --- | ---: |
| Revenue Surprise | 76/76 |
| EPS Next Q | 80/80 |
| EPS Surprise | 88/88 |
| Analyst Recom | 82/82 |
| EPS Growth This Year | 81/81 |
| EPS Growth Quarter | 71/71 |

Mark these six **Accepted for now** for output comparability. The run used a Finviz missing-field backup, so this does not prove independent calculation accuracy. A separate ten ticker saved-source comparison differs on some values; reconcile that source/provenance conflict before considering more tests. Do not prioritize a field because of one ticker. A field returns to the fix list only if multiple tickers show a meaningful mismatch or field-wide coverage is worse than Finviz.

## 6. Next correction batch

Investigate these five fields at the screener level. Do not fix individual tickers:

1. Insider Transactions: 0/25 populated in both snapshots of the November 1 source-recovery comparison.
2. Institutional Transactions: 0/25 in that comparison, versus 92/100 in the October 30 final output; resolve the route/coverage inconsistency.
3. After-Hours Volume: median relative difference about 622% across the full comparison.
4. Trades: median relative difference about 72.5% across the full comparison.
5. Institutional Ownership: median absolute gap 2.12 percentage points across the full comparison.

These five have field-wide missingness, inconsistent coverage, or aggregate differences. The batch is selected, not tested. Use a pinned ten ticker sample chosen from the field-wide missing/outlier distribution, compare same-cutoff Finviz values, reuse saved receipts, and record per-field sources and limits before any production change.

## Current status

Digest integration is complete in the production caller. The new offline six field comparator is at scripts/compare_financial_fields.py with a pinned ten ticker input. The saved baseline comparison used zero API calls. Next add bounded extraction for TradingView, Yahoo, Finnhub and Alpha Vantage as needed; do not launch the digest lab for this batch.
