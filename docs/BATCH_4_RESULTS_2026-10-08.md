# Field batch 4 — shares and ownership, 2026-10-08

## Result

Reviewed five existing fields: Shares Outstanding, Float %, Insider Ownership, Insider Ownership Source and Institutional Ownership. Repaired three shared processes rather than named tickers. Source attribution is completed/tested; numeric source-comparison acceptance for the other four is parked with evidence. Working Market Cap, Shares Float, prices and ownership values are preserved. No new accuracy locks are claimed.

## Changes

1. **Instant share counts:** SEC fallback now chooses only positive finite EntityCommonStockSharesOutstanding / CommonStockSharesOutstanding instant facts, filed and ended by the target date and no more than 200 days old. Duration, EPS weighted-average, future, invalid and conflicting latest facts are rejected. Basis, reported date, filing date and status are stored. Unidentified old SEC share-cache values stay missing, while other cached facts remain reusable; no full cache purge or extra cache-refetch loop.
2. **Matched denominator:** add TradingView total_shares_outstanding_current to the existing bounded scanner request. Pair it with the already accepted float only when that exact float matches the same response and 0 ≤ float ≤ total. Existing reviewed SEC class rules remain intact, without adding ticker rules. Invalid/unavailable/mismatched candidates preserve the working share value. Float % records its explicit denominator/source; reviewed quarter-end denominator is preserved. Repeated application retains original conflict evidence.
3. **Ownership source:** attribute values matching their actual saved fundamental input; source, definition and retrieval time are independent of SEC insider-transaction availability. Holder-report date is explicitly unavailable when not supplied. Institutional Ownership Source/Basis/Retrieved At are added too. Percentages are unchanged, including institutional values above 100; do not arbitrarily clamp them.
4. **Related cache safeguard:** insider cache schema 4 adds normalized ownership/shares input basis. Same-day estimates cannot be reused after either input changes. Schema 3 is rejected; missing inputs normalize consistently. This is necessary when shares sourcing changes.

Frozen prompt files, strategies, selection thresholds and immutable outputs are unchanged. Shares sourcing occurs after existing market-cap calculation, so the accepted screening cap is retained. The original float input and its filter are preserved. New code makes no extra HTTP calls: one extra field in the existing scanner batches.

## Saved evidence

Preserved Oct7 full file: 289 rows; Shares Outstanding, Insider Ownership and Institutional Ownership all 289/289; Insider Ownership Source Yahoo 289/289. Original Float %: 286 valid / 3 float-greater-than-outstanding conflicts.

Oct7 Finviz upload: 283 common tickers. Insider Ownership 106/283 within 0.5 percentage point (139 within 1 pp), median absolute difference 1.051 pp; Institutional Ownership 23/283 within 0.5 pp (58 within 1 pp), median 2.252 pp. Large exceptions remain, so full population does not justify a value-accuracy lock. Source/value definitions and reporting dates may differ; no single cause asserted.

Bounded **research-only** TradingView probe captured Oct8 UTC, compared with preserved Oct7 inputs; not inserted into historical production data:
- Two scanner calls, 286 unique provider rows.
- Actual new helper promotes 286 supported pairs in the saved replay; valid Float % improves to 288/289, with one impossible pair still missing/flagged.
- Actual replay versus upload: 282 comparable float percentages; 238 within 0.5 pp, 260 within 1 pp; median absolute difference 0.0311 pp, largest 43.4553 pp. Majority close, material minority gaps remain.
- Separate provider-only ratio comparison: 238/281 within 0.5 pp. Do not confuse this with the actual helper's 282-row replay.
- Indirect shares estimate from uploaded Float Shares / Float %: 252/281 provider counts within 1%. This is an **indirect** benchmark, not an independent Shares Outstanding column.
- Eighteen bounded public Finviz quote requests did not produce usable direct share-count references (HTTP failures/timeouts). No retry cascade or daily Finviz dependency added.
- Complete raw probe, preserved selected input columns and benchmark columns saved in tests/fixtures/share_basis_comparison_2026-10-08.json. Research replay proves preservation of Market Cap, Shares Float, Price, Insider Ownership and Institutional Ownership.

Primary definitions: [TradingView scanner field registry](https://github.com/tradingview/scanner_data/blob/master/scanner.qf.json); [listed shares versus company-level capitalization](https://www.tradingview.com/support/solutions/43000597015-market-capitalization/); [SEC API instant/entity fact context](https://www.sec.gov/search-filings/edgar-application-programming-interfaces); [Finviz ownership definitions](https://elite.finviz.com/help/screener). Listed-security shares are not assumed equivalent to issuer-wide nontraded share classes. No market-cap source replacement is made.

## Validation and next step

Full local suite passed 118 tests and 22 subtests; added saved-probe regression then passed separately, for 119 checked tests. Changed modules compile; eight frozen prompt files verified. Checks cover actual pre-filter integration, strict instant shares, legacy cache sanitation, source/missing rules, same-response base, unavailable/invalid pairs, reviewed denominators, unchanged working values, first conflict preservation, and actual collector cache-queue invalidation after denominator changes.

No new evening snapshot exists yet; latest remains Oct7. First new evening output still must validate broad archive/expanded/current saves, digests, new technical fields, ownership/share metadata and insider population with schema 4. Passing tests or duplicate-skipping CI do not prove that live result.

Continue the existing-field workstream with a bounded insider/history/aggregation and institutional-change review. Parked numerical comparisons need fresh process evidence; do not reprint or rerun the same broad discrepancy list.

Post-save verification: implementation cc907b30a347fcc71e0eba0b4387a3a55cae531a is applied on main. Daily Automated Screener [37739963751](https://github.com/thedukeryan/AI-Screener-/actions/runs/37739963751) and Quick Enrichment Verification [37739963990](https://github.com/thedukeryan/AI-Screener-/actions/runs/37739963990) both succeeded. Daily logs confirm 119 tests and 22 subtests passed in 8.32 seconds, eight frozen prompts verified, and immutable Oct7 evening file skipped. Nine files read back exactly. This confirms code/integration checks, not next-session live population.
