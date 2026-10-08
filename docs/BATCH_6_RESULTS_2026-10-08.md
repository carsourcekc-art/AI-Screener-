# Batch 6 — Institutional Transactions process and source

October 8, 2026 UTC. Code/process completion is distinct from live population and broad numeric accuracy acceptance.

## Completed

Two existing fields: Institutional Transactions % Est and Institutional Transactions Source. Added five useful evidence columns: Institutional Transactions Basis, Institutional Transactions Status, Institutional Transactions Report Date, Institutional Transactions Holder Count and Institutional Transactions Retrieved At. Existing output headers, accepted fields, filter settings and frozen strategy inputs remain retained; no ticker-specific production values/routing.

The old calculation guessed fraction-versus-percent units from median magnitude and could combine dates or silently discard invalid rows. The corrected general helper:

- Uses the known Yahoo/yfinance raw pctChange schema as a fraction. A raw 3.0 remains a 300% change; it is never silently divided by 100 because it is large. Explicit percent strings are parsed as percentages; bare numeric aliases with unknown units remain unavailable.
- Requires finite nonnegative shares, finite changes greater than -1, identifiable holders and valid report dates at/before target date and no more than 200 days old. All rows in the listed sample must share the same report date. Missing/invalid rows cannot silently create a misleading partial aggregate.
- Computes the share-weighted implied prior position: prior = current shares / (1 + fractional change); sample estimate = (sum current / sum prior - 1) × 100. Nonpositive/unrecoverable or nonfinite total prior positions stay missing.
- Deduplicates verified identical records of the same holder/date/amount/change. Conflicting duplicate holder records are missing, not summed or arbitrarily selected. No fuzzy identity matching.
- Distinguishes missing source, empty listed sample, missing units, conflicting/mixed periods and source request failure. An empty table or failed request cannot imply zero institutional activity.
- Labels the calculation as a **listed-holder sample**, not total institutional ownership. Exited/unlisted institutions, exact preceding report periods and filing-availability dates are unavailable. Report Date is the provider report date, not an invented filing date. This does not reconstruct historical point-in-time ownership or establish Finviz equivalence.

A field-specific institutional schema 1 retains raw holder inputs in the advanced cache for date/unit rechecks without requests. Fresh legacy entries refresh institutional holders only and preserve accepted Revenue Surprise / LT Debt fields; earnings and balance-sheet calls are skipped for this refresh. Normal stale-cache behavior stays intact. Failed refreshes preserve unrelated facts while withholding the unsupported institutional estimate. Internal raw records are removed from CSV rows; only explicit metadata columns are exported.

## Existing comparison and live source limit

Saved October 7 production output has 27/289 populated estimates. Supplied 107Smuni.csv has 286/297 institutional transaction values. There are 26 comparable values: 1 within 0.5 percentage points, 4 within 1 percentage point, median absolute difference 6.349929139059647 percentage points and maximum 120.39910303845348. Saved input values and exact measured counts are in [evidence/batch6_institutional_comparison_2026-10-08.json](evidence/batch6_institutional_comparison_2026-10-08.json). This comparison diagnoses the old source; it is not new-process numerical acceptance.

One research-only FTK source probe used the installed yfinance 1.7.0 institutional ownership fetch with a 35-second external cap. Yahoo returned HTTP 429 / YFRateLimitError, with no holder rows. Stopped without retries. No source population improvement or new actual-table unit/date comparison is claimed.

The installed provider parser was inspected: it requests formatted=false, extracts raw values unchanged, converts reportDate seconds to Date Reported, and retains the raw pctChange column. Process tests assert the supported schema explicitly. Future source-schema changes must be verified rather than guessed from magnitudes.

## Validation and limits

181 tests and 22 subtests passed locally, including 30 new helper/actual collector/cache/header checks. Both changed modules compile; eight frozen prompts verified. Tests cover known fraction units above 200%, explicit percent strings, unknown numeric aliases, weighted arithmetic, invalid amounts, date conflicts, duplicate holder records, no-source/no-table behavior, field-only refresh, preservation of unrelated cached facts and final column retention.

The synthetic weighted sample of 110 current shares with +10% change and 180 with -10% change yields prior positions 100 and 200, so the sample change is (290/300 - 1) × 100 = -3.333333%. This fixture illustrates the exact calculation; it is not a production ticker override or Finviz validation.

Latest true full snapshot remains October 7 and is never overwritten. Next genuinely new scheduled output checks institutional statuses and cache migration once, alongside the already saved insider/archive/digest checks. Source metadata being populated does not mean numeric estimates are available or accepted.

## Primary references

- Finviz defines Institutional Transactions as percentage change in total institutional ownership: https://elite.finviz.com/help/screener
- Official yfinance API: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.get_institutional_holders.html
- Provider parser inspected locally (installed yfinance 1.7.0): yfinance/scrapers/holders.py, _fetch, _parse_institution_ownership and _parse_raw_values. Upstream: https://github.com/ranaroussi/yfinance/blob/main/yfinance/scrapers/holders.py

## Next

Do not repeat closed institutional unit/date/cache repairs or the same failed Finviz comparison. Total-ownership equivalence remains a later source task. Next bounded existing-field batch: Quick Ratio, Total Debt/Equity and LT Debt/Equity, prioritizing a shared source/definition repair and parking blocked items promptly.


Post-save verification: implementation 58516bdd33323a26f8967f5d320e26c8cfc182f0 is applied on main. Daily Automated Screener [37771977410](https://github.com/thedukeryan/AI-Screener-/actions/runs/37771977410) and Quick Enrichment Verification [37771977311](https://github.com/thedukeryan/AI-Screener-/actions/runs/37771977311) both succeeded. Daily logs confirm 181 tests and 22 subtests passed in 8.67 seconds, eight frozen prompts verified, and the immutable Oct7 evening snapshot skipped. Seven changed/new files read back exactly. Passing CI confirms code/integration, not live institutional sample population or Finviz accuracy acceptance.
