# Batch 7 — Quick Ratio, Total Debt/Equity, LT Debt/Equity

October 8, 2026 UTC. Shared process repairs are implemented/tested. Broad Finviz-equivalent accuracy acceptance remains separate.

## Completed changes

**Quick Ratio:** strict SEC instant-fact validation now requires valid end/filed dates, end <= filed <= cutoff, supported filing form, accession and finite numeric values. Conflicting latest facts are rejected instead of whichever record happens to appear first. Current assets and inventory must be nonnegative and inventory cannot exceed assets; current liabilities must be positive and the resulting ratio finite. Missing inventory is not assumed zero. Cached candidates are recomputed from their saved components before use, so old derived values cannot bypass the new rules. No SEC cache purge or additional requests. Existing financial/real-estate exclusions remain unchanged. The existing 13 source-backed comparisons still pass; that limited sample is not broad provider acceptance.

**LT Debt/Equity:** Yahoo balance-sheet columns are selected by latest eligible reporting date, not first-column order. Future/stale periods, duplicate latest period columns, conflicting rows, nonfinite or negative debt and zero equity remain unavailable. Do not silently replace a missing latest-quarter component with an older quarter. A known same-period alias can supply a missing preferred component; its debt/lease and equity scope is recorded. Actual zero debt produces zero; negative equity keeps the real signed ratio. Source, Basis, Status, Period End and Retrieved At are retained in the CSV. The provider does not supply filing-availability dates, so this is not historical reconstruction.

A general SEC fallback uses **LongTermDebtNoncurrent / StockholdersEquity**, requiring matched reporting period and accession and the same date/finite-value safeguards. It fills missing LT ratios only and preserves every existing finite LT value. Candidate/evidence comes from companyfacts already requested by the collector; no new SEC calls or issuer routing. Old caches without these facts wait for normal SEC refresh rather than triggering a whole-universe refetch. No absent debt is fabricated as zero. This specific borrowing/equity scope is disclosed, not asserted to be universal Finviz equivalence.

**Total Debt/Equity:** numeric providers and unit conversion are preserved. Existing tests still confirm Yahoo percentages divided by 100, FMP ratios unchanged and one-time cache migration. Added Source/Basis/Retrieved At attribution from matching retained cache values. If selected enrichment mixed Yahoo/FMP fields, its per-field provider remains explicitly unverified instead of guessed. Total liabilities is not silently substituted for borrowing debt to improve a comparison. Quick Ratio retained-value provenance is similarly explicit. SEC replacement resets its source/basis/retrieval metadata correctly.

**Cache:** ratio schema 1 saves the raw already requested balance sheet for no-request date rechecks. Fresh legacy records refresh only institutional holders and/or LT balance sheet requiring migration; accepted revenue and other saved facts remain retained. Institutional-only refresh still skips the balance sheet; ratio-only refresh skips earnings and institutional holders; combined refresh skips earnings. Unrequested source raw inputs survive a refresh of the other source. Provider failures preserve unrelated facts and leave failed ratios missing. Private source tables stay out of CSV rows.

No output field removal, new ticker-specific values/routing, new strategy/filter changes, artificial historical filing dates or new live provider calls.

## Validation

210 tests and 22 subtests passed locally. Both changed modules and collector compile; eight frozen prompts verified. Twenty-nine new checks cover date-independent column selection, missing/invalid components, aliases/scope, signed ratios, SEC conflicts, cached candidate rechecks, missing-only fallback, retained numeric provenance and all four cache migration combinations. Existing SEC source samples and Yahoo/FMP normalization regressions continue to pass. Synthetic balance-sheet pairs prove implementation behavior, not Finviz numerical accuracy.

The synthetic unsorted-column fixture includes March debt/equity 10/100, June 20/100 and future December 999/100. For October7 the selected ratio is June 0.2 regardless of column order. A missing June component does not permit silently using March. A two-component SEC pair with matched quarter/accession yields 0.2 only in a missing output row; an existing 0.8 remains 0.8. These are generic tests, never production overrides.

Existing saved broad comparison evidence remains Quick Ratio 67/269, Total Debt/Equity 212/253 and LT Debt/Equity 8/24 within previously recorded tolerances. No identical study was rerun and no new numeric acceptance is claimed. The broader definitions/period/provider differences stay parked. Yahoo was rate limited in batch6; this batch made no new live retry attempts.

Latest true full output is still October7. Do not overwrite it. Next new evening output checks ratio metadata, eligible LT periods, field-only cache migration and available SEC fallback coverage alongside the already saved archive/insider/institutional/digest checks. Process and source/status coverage are not numerical acceptance.

## Primary references and definitions

- Finviz Quick Ratio uses current assets less inventory over current liabilities; LT debt/equity uses long-term debt over equity: https://elite.finviz.com/help/screener
- TradingView distinguishes total debt (long plus short) from other obligations: https://www.tradingview.com/support/solutions/43000553622-total-debt/
- SEC API supplies standardized company facts with reporting/filing metadata: https://www.sec.gov/search-filings/edgar-application-programming-interfaces

Provider equity, lease and debt/liability scopes can differ. A formula label alone is not sufficient to replace retained numeric fields.

## Next

Add Maximum Drawdown (20D), (63D), (126D) from already collected daily closes. These describe past within-window peak-to-trough declines, distinct from existing distance-from-high columns. Keep existing hard source/accuracy tasks in FIELD_WORK_QUEUE.md and use the next new scheduled file for live validation; do not repeat closed process batches.


Post-save verification: implementation fd219ee30328cbbcaba7c31b74adc3844c6f7cd3 is applied on main. Daily Automated Screener [37775072767](https://github.com/thedukeryan/AI-Screener-/actions/runs/37775072767) and Quick Enrichment Verification [37775072660](https://github.com/thedukeryan/AI-Screener-/actions/runs/37775072660) both succeeded. Daily logs confirm 210 tests and 22 subtests passed in 8.88 seconds, eight frozen prompts verified, and immutable Oct7 evening snapshot skipped. Eight changed/new files read back exactly. These checks establish code/integration, not next-session live population or broad numeric acceptance.
