# Batch 5 results — October 8, 2026

## Outcome

Completed a shared process repair for five existing fields: Insider Transactions % Est, Insider Buy Count 180D, Insider Sell Count 180D, Insider Net Shares 180D and Insider Net Value 180D. Related side totals, activity flags, latest transaction metadata and estimate basis improve through the same rule. All output columns and frozen strategy inputs are retained. No new ticker-specific routing or values; no increased SEC request budgets or provider calls.

These calculation defects are closed as implemented/tested. This does not claim live full-universe coverage or Finviz-equivalent percentage accuracy. The queue now separates one live-family check from difficult source/comparability tasks, instead of repeating five unfinished calculations.

## General fixes

- Missing, negative or nonfinite shares/prices cannot become zero. Verified counts remain available; unknown prices leave value missing while valid shares remain. A missing buy side does not erase verified sell-side evidence. Net value is missing when either side cannot be calculated; that cannot imply flat activity.
- Counts mean reported non-derivative Table I P/S transaction **lines**, not unique insiders, filings, or all insider ownership changes. P/S covers open-market or private purchases/sales. Awards, gifts, conversions, withholding and derivative transactions are excluded.
- A verified history with no qualifying P/S rows produces zero counts/shares/value. Valid derivative-only or exercise-only filings are no longer mislabeled unparsed. No numeric total-ownership-change estimate is manufactured from that zero.
- Actual transaction dates control the 180-day window; absent/invalid P/S dates or transaction codes cannot support verified totals. Filing dates are bounded by as-of date; missing filing dates/index array truncation are unverified.
- Repeated identical accession documents are fetched once; conflicting duplicate accession metadata rejects the history. Identical legitimate transaction rows remain separate, including identical rows within one filing. No fuzzy deduplication of people/date/amounts is introduced.
- Security titles and acquisition/disposition direction are parsed. Missing/mixed security classes cannot be summed as one share base. Verified dollar totals can combine classes when amounts/prices are known; share totals remain unavailable. An explicit P/D or S/A direction conflict invalidates amounts. No preferred-security transaction estimate uses common-stock ownership inputs.
- Percentage safeguards require finite current ownership/shares, ownership in (0,100], one known common/ordinary security title, finite net shares and a positive implied prior denominator. The canonical directional formula is retained, with a basis explicitly disclosing class/report-date uncertainty and exclusions. Removed the unsupported claim of Finviz-comparability. This is not a reconstructed historical ownership baseline.
- Form 4/A histories return an explicit original-line-reconciliation flag before aggregation. Amendments may add or replace selected lines or explain other changes; summing both versions or replacing an entire original filing is unsafe without linkage. This prevents double counting; automatic reconciliation is **parked**, not claimed solved.
- Older submission pages overlapping the requested window produce an explicit missing-history flag. Older pages outside the window do not block verified current results. This avoids false historical zeros without adding requests.
- Insider cache schema 5 invalidates schema-4 pre-repair aggregates and preserves batch-4 ownership/shares input matching. Other provider caches remain unaffected.

## Evidence and validation

151 tests and 22 subtests passed locally; collector compiled; all eight frozen prompts verified. Thirty-two additional actual-production-function cases cover arithmetic, unknown/invalid amounts, security scope, direction conflicts, duplicate accessions versus valid duplicate lines, amendments, dates/index coverage, verified no-P/S cases and cache invalidation. The existing SEC raw XML fixture verifies exercise-only zero-P/S behavior; synthetic P/S fixtures test the exact collector functions and mocked requests. Synthetic tests are not live numerical accuracy evidence.

A verified fixture containing two purchases of 10 shares at $5 plus one sale of 4 at $6 yields buy count 2, sell count 1, net shares 16 and net value $76. With current 10% ownership and 1,000 shares outstanding, its labeled directional estimate is 16/84 × 100. Unknown purchase price keeps counts/net shares but leaves net dollars missing. These values belong to tests, never production ticker overrides.

Latest true daily full output remains October 7. It is not overwritten or regenerated. Next new evening output must check schema-5 flags/population and preserved R18 behavior along with already pending archive/digest checks. Previous bounded live requests show source access/timeouts and filing-limit exclusions remain material; this batch does not claim to remove them.

## Primary definition references

- SEC Form 4 General Instruction 9, amendments: https://www.sec.gov/files/form4.pdf
- SEC transaction codes: https://www.sec.gov/edgar/searchedgar/ownershipformcodes.html

The instructions establish selected-line amendment behavior and P/S scope; they do not establish proprietary Finviz equivalence.

## Next action

Move to Institutional Transactions % Est / Institutional Transactions Source. Keep hard insider linkage/source-equivalence tasks parked until new general evidence. Verify the next new daily insider output once; do not reopen the closed arithmetic tasks because live access remains incomplete.


Post-save verification: implementation 4af725e249c06c49ea786026c00e1062305818ee is applied on main. Daily Automated Screener [37762232892](https://github.com/thedukeryan/AI-Screener-/actions/runs/37762232892) and Quick Enrichment Verification [37762232991](https://github.com/thedukeryan/AI-Screener-/actions/runs/37762232991) both succeeded. Daily logs confirm 151 tests and 22 subtests passed in 9.48 seconds, eight frozen prompts verified, and immutable Oct7 evening snapshot skipped. Seven changed/new files read back exactly. This is code/integration verification, not next-session population or Finviz percentage acceptance.
