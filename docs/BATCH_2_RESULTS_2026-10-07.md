# Batch 2 field review — October 7, 2026 (Chicago)

## Completed decisions

| Field | Decision | Retained evidence and actual output |
|---|---|---|
| After-Hours Volume | Accepted for daily use; stop reopening minor differences | Saved historical SIP comparisons 10/10 within 1%, max difference 0.69%. Oct7 output: 275/289 actual SIP values (95.2%); 14 unavailable Yahoo rows stay missing. Closing auction included, administrative duplicate prints excluded. Only complete source batches applied. |
| Quick Ratio | Park broader accuracy acceptance | Populated 286/289, but 288 rows have no SEC-source override; 13/13 comparisons within 5% were selected eligible SEC fallback candidates, not a validation of the majority Yahoo values. Later SEC trial: 5 pass, 1 fail, 4 missing, 1 without benchmark. Need broad dated comparator coverage of retained primary values. |
| Total Debt/Equity | Park remaining source/definition differences | Unit repair already applied. Saved 156/185 match within 5% or 0.005 rounding floor; 29 residual conflicts are not fixed by units. Current coverage 260/289. Do not add ticker-specific overrides. |
| Float % | Park source/date/share-class agreement | Current 286/289 values all equal row Shares Float / Shares Outstanding. Three >100% conflicts correctly remain missing and flagged. Correct arithmetic does not validate a mixed provider/economic-class denominator. |
| Shares Outstanding | Park independent denominator validation | Populated 289/289. Generic Yahoo/SEC path lacks comprehensive output source/effective dates; zero cap-vs-price-times-shares gaps beyond the existing 20% guard is internal consistency, not an independent share-count benchmark. |

Sources: docs/PARALLEL_FIELD_RESULTS_2026-10-03.md; docs/SEC_QUICK_RATIO_2026-10-03.md; docs/FIELD_FIX_VERIFICATION_2026-09-30.md; collectors/field_enrichment.py, sec_fields.py, market_fields.py and current collector; immutable data/snapshots/evening/2026-10-07_evening_full.csv (289 rows).

No new price/financial provider pull or full collection was requested for this review. One unavailable historical market artifact request returned 502; retained report supplied the documented evidence and the source trial was not rerun. Targeted copied SEC tests lacked a helper fixture in the isolated checkout; no SEC production changes are being published or claiming a newly passed complete SEC suite. Existing debt/unit and SEC repairs were preserved.

## Full-run validation recovered

Run 37697686228 successfully saved the new CSV and its source records despite intervening documentation commits. The prior run's lost file was not recovered or overwritten. Four-hour output: 281 OK with regular-session endpoints 16:00 Eastern and 240–245-minute baseline gaps; 8 rejected rows stay missing. All 289 ranges explicitly report a five-year window ending Oct7. All 289 news evidence strings parse, 118 nonempty / 171 empty. News statuses are populated accurately.

## Additional process fix — Daily Digest batch size

Actual export: all 118 news-bearing rows returned AI_INPUT_LIMIT because the old provider helper rejected an entire input above 100 tickers. The small previous smoke tests did not exercise this case.

The Gemini helper now partitions evidence by <=40 tickers and <=60,000 serialized input characters per request, maximum four requests per enrichment run. A single oversized ticker or any excess request stays explicitly AI_INPUT_LIMIT. Each failed request gets its own per-ticker error status and cannot erase earlier or later successes. Invalid or unreturned model output remains missing with an explicit status. Existing headlines, source dates, evidence-ID validation and existing digests remain preserved. No new news search source or ticker exception was introduced.

Validation: 10 local tests of actual production module, including the 118-ticker case (40/40/38), character-bound partitioning, failed-middle-request preservation, oversized input, capped calls, missing key, existing-digest preservation and evidence rejection; compilation passed. Provider calls were mocked. Remote full-suite verification is triggered by this commit. The immutable Oct7 CSV is intentionally NOT rewritten: actual live large-batch summaries still require the next suitable run or bounded source-only verification.

## Next actions

1. Confirm remote tests for this commit.
2. Check the next new evening snapshot's per-row Gemini statuses and evidence; successful small smoke checks do not replace this.
3. Keep the four parked fields out of easy-work batches until a general evidence/definition solution is available. Prefer remaining clear source/process work; no individual-ticker corrections.
