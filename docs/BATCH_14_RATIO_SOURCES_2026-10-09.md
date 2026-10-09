# Batch 14: dated Quick Ratio and LT Debt/Equity sources

The October 9 Finviz export contains 402 rows and 72 columns. A fresh bounded
TradingView scan returned 398 unique primary listings in three requests. All 398
prices match the reference within $0.01; both describe the October 8 completed
market session. This is a current-source comparison, not an October 7 backfill.

## Current benchmark results

| Measure | Quick Ratio | LT Debt/Equity |
|---|---:|---:|
| Finviz finite values, out of 402 | 373 | 374 |
| TradingView finite values, out of 398 | 370 | 373 |
| Common finite reference/source values | 368 | 371 |
| Common values within absolute 0.005 | 368/368 | 369/371 |
| Common values within max(0.01, 5% of reference) | 368/368 | 371/371 |
| Eligible after capture/session/financial-date guards | 356 | 359 |
| Eligible values within absolute 0.005 | 356/356 | 357/359 |
| Eligible values within max(0.01, 5% of reference) | 356/356 | 359/359 |

The 0.005 threshold measures agreement with two-decimal reference rounding.
The separate practical threshold is deliberately looser and is not described
as an exact match. Eligible coverage is 356/373 (95.4%) of reference Quick
values and 359/374 (96.0%) of reference LT values. The source has no eligible
selected values for which the reference is missing.

The two LT rounding exceptions are LFCR (reference 9.64, source 9.633132) and
ATEC (46.18 versus 46.160222). Both differ by less than 0.1% of the reference.
These exceptions remain visible in the evidence; the result is not presented
as 100% agreement at the rounding threshold.

## Formula and source dates

[TradingView's Quick Ratio definition](https://www.tradingview.com/support/solutions/43000597050-quick-ratio/)
uses current assets less inventories, divided by current liabilities, and does
not calculate this ratio for banks. Four scanner inventory aliases
(`inventories_fq`, `total_inventory_fq`, `inventory_fq`, `inventories_total_fq`)
were null throughout this capture. A missing inventory is never treated as zero;
Quick uses the provider's directly reported `quick_ratio_fq` instead.

For all 373 finite LT observations, `long_term_debt_to_equity_fq` agrees with
`long_term_debt_fq / shrhldrs_equity_fq` within absolute 1e-9. This is a stronger
component check than dividing debt by `total_equity_fq`, which can include a
different minority-interest scope. The provider's [financial field catalog](https://www.tradingview.com/support/solutions/43000564727-what-financial-data-is-available-in-pine/)
distinguishes shareholders' equity from total equity. Provider lease scope
remains the provider's definition.

Of the 398 returned listings, 12 lack a release date (including two lacking a
fiscal date), and three have a release date before their fiscal period end.
Those 15 financial snapshots are rejected. The four unreturned listings are
BATRK, BIPC, CENTA, and LILAK; primary-listing filtering is not bypassed for
alternate share classes. The release date is the actual response's reported
`earnings_release_trading_date_fq`, an availability proxy; it is not represented
as a verified SEC filing timestamp or intraday filing reconstruction.

## Implementation

`collectors/ratio_source_candidates.py` consumes existing `client.tv` and
`client.tv_meta` only. `RATIO_TV_COLUMNS` adds four columns to the existing
bounded scan. It performs no network requests and resets no request budgets.
The root collector invokes `apply_tradingview_ratio_candidates` after legacy
and SEC ratio enrichment so subsequent retries cannot restore older definitions.

Eligible Quick and LT candidates are preferred over the currently unaccepted
retained providers. `prefer_validated=False` supports missing-only use. Total
Debt/Equity and its accepted normalization are never changed.

Eligibility requires a finite ratio, an HTTP 200 primary-listing response with
matching symbol identity, a quote session equal to the requested session, and
a fetched day matching the collection cutoff day. The collection day may be
up to four days after that quote session, supporting a next-morning/weekend
capture while refusing newer quotes in older archives. The fiscal period must
be no more than 200 days old, with period <= release date <= session. Future,
missing, inconsistent, or stale financial dates are rejected. Quick banks and
negative Quick values are rejected. LT components require finite nonnegative
debt and finite nonzero equity; negative equity is retained as a real signed
ratio. The direct LT ratio must agree with its component division when those
columns are present.

Selected fields record source, formula, fiscal period, reported release date,
retrieval time, prior value, and source conflict. A provider release date clears
any obsolete SEC `Filed` label on the replaced field. Rejected TV alternatives
preserve existing selected SEC/provider records, values, and CSV provenance.

## Replay and limits

The saved adapter replay uses all 402 reference symbols and a genuine October 7
collector file only to verify replacement/preservation behavior. It selects
356 Quick values (205 replace retained finite values, 151 fill missing rows)
and 359 LT values (19 replace finite values, 340 fill missing rows). It retains
22 Quick and four LT values where the new source is ineligible. The resulting
378 Quick and 363 LT populated rows are replay coverage, not a claim of complete
current accuracy: retained October 7 observations remain temporally unaligned.
No fresh full production collector output was manufactured. Acceptance rests
on the current date-aligned source comparisons above; full-output accuracy
requires the next actual collection.

Evidence:

- `evidence/batch14_current_finviz_ratio_scan_2026-10-09.json`: exact requests,
  metadata, source values, financial dates, and component alias probes.
- `evidence/batch14_current_finviz_ratio_comparison_2026-10-09.csv`: every one
  of the 402 reference rows with source values and dates.
- `evidence/batch14_ratio_adapter_replay_2026-10-09.json`: denominators,
  thresholds, input digest, and explicit old-input limitations.
- `evidence/batch14_ratio_adapter_replay_2026-10-09.csv`: per-row decisions,
  prior/replay/reference values, source dates, and rejection statuses.

Tests exercise zero and negative equity handling, component coherence,
nonfinite inputs, bank applicability, response identity, missing/future/stale
dates, rejection of historical-session backfills, no requests, preserved Total
Debt/Equity, retained SEC provenance, missing-only mode, and all eligible values
from the broad saved capture. No Finviz requests or runtime dependencies on its
export were added.
