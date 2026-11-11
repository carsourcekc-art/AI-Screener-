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

Correction dated November 11: the earlier claim that six fields matched Finviz on every populated row came from comparing the screener CSV with a Finviz-formatted export generated from the same screener frame. That was not an independent benchmark. Do not rely on that claim. The independent reference is the supplied October 30 file, 1030smuni.csv, with 710 tickers; run 41422503234 overlaps on 23. Full correction and evidence: docs/FIELD_INVESTIGATION_CORRECTIONS_2026-11-11.md.

The separate ten-ticker saved-source comparison remains useful as a source-level snapshot, but it does not validate every ticker. Keep the initial six fields accepted provisionally for output comparability; independent field-wide validation remains limited.

## 6. Status of the selected correction batch

1. Insider Transactions: the October 30 output had 93/100 values from the existing Finviz quote-field fallback. The SEC Form 4 collector already has a User-Agent and collects raw P/S trades; that is not the same definition as Finviz’s derived percentage change in insider holdings. Do not label this a missing-User-Agent fix or treat SEC raw trades as a direct Finviz match.
2. Institutional Transactions: 92/100 values in the October 30 output came from the existing Finviz “Inst Trans” fallback. They are comparable to Finviz because they use Finviz’s displayed value, not because an independent provider reproduced it. The earlier 0/25 source-recovery result came from a different test path; its exact cause is unknown.
3. After-Hours Volume: candidate correction is on the working branch. It excludes the 4 p.m. closing-auction trade from displayed after-hours volume and keeps odd-lot extended trades. Replay on 23 overlapping tickers reduced median relative error from 622% to 0.42%; 22/23 were within 5%. Three offline regression tests passed. This is not yet a live production validation, so do not mark completed.
4. Trades: still open; the earlier aggregate comparison showed about 72.5% median relative difference.
5. Institutional Ownership: still open; the earlier aggregate comparison showed about a 2.12 percentage-point median gap.

Do not promote a field based on one ticker. Use a pinned sample and same-date independent Finviz values. Reuse saved receipts and record source, date, units, missing count and quota use. The three investigations above do not change the remaining fields’ priority.

## Current status

Digest integration is complete and excluded from field testing. The After-Hours Volume correction is committed to the working branch, not the default branch; live confirmation is pending. Insider and Institutional Transactions currently have Finviz-comparable values through the existing fallback. The stale six-field match claim has been corrected. Continue with the remaining batch using the independent October 30 CSV, and do not use the digest lab.

## Finviz coverage and next sample, November 10, 2026

Mike wants a sample of about 100 tickers and wants news and digest included in that sample. This overrides the older instruction in this document excluding digest from a future sample. Keep the production digest integration and existing quota guards; no repeated provider comparison is implied.

The existing Finviz quote backup handles seven fields only, and only fills missing values. It has not been expanded into a primary source for all Finviz fields. The working-branch time allowance was raised from 120 seconds to 900 seconds in commit c6f6629ec8a31c5d1cf0219256834f27cf1941fa. The existing one-second spacing and stop on blocks or rate limits remain. Faster request spacing is unverified. The higher allowance permits extra time but cannot guarantee all requests will succeed.

Old comparison notes use only 23 overlapping tickers against the supplied October 30 Finviz export. Treat outliers as review items, not proven screener-wide defects. For a current run, use a current independent Finviz export with matching tickers and cutoff to measure accuracy. The Finviz-formatted file produced by the screener is not an independent reference.
