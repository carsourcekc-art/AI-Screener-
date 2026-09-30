# Field corrections verified September 30, 2026

These changes were tested on small samples before application. Finviz was used only as the supplied comparison file, not scraped. No full screener, workflow, strategy prompt or backtest was run for this patch.

## Corrected

- YTD uses the last prior-year trading close. SAIC 27.36936%, LTRX 23.20818%, FEIM 56.29644% match Finviz to displayed precision. A missing prior-year baseline stays missing.
- Both Yahoo Debt/Equity paths convert percent units to ratios; FMP ratios remain unchanged. On the 185 paired export values, agreement within 5% or a 0.005 rounding floor improves from 0/185 to 156/185. The 29 residual conflicts are not resolved by a unit conversion. Cache conversion is versioned and runs once; ambiguous legacy mixed-source enrichment ratios are discarded individually.
- SEC Sales fallback now computes trailing-year revenue using prior fiscal year + current YTD - prior comparable YTD from the same reported tag. SAIC $7.402B, WTTR $1.43051B, CRCT $689.79M equal Finviz. Missing components, conflicting filings, future filings or stale periods stay missing. Existing Yahoo TTM values are preserved. SEC period, filing date and source URL are retained; a sales-only gap now triggers the fallback, and legacy SEC caches are rejected.
- News requires a directly named issuer or explicit ticker in the headline, a URL and a timezone-aware publication time. Actual APPS search data included unrelated Similarweb stories even though Yahoo tagged APPS as a related ticker; the conservative filter accepts two Digital Turbine headlines and rejects peer-only stories. News URLs and publication time are retained, future items are excluded, and failed retries cannot crash or misalign headlines/flags/URLs. Conservative matching may miss some relevant stories. Daily Digest remains factual headlines; no AI summarization was added.
- Quarterly EPS growth is no longer mislabeled as annual EPS growth. Yahoo earnings-history index is retained as EPS Fiscal Period End rather than Last Earnings Report Date. Genuine announcement-date retries still fill the latter. Cached labels are migrated.
- Yahoo extended bars containing only zero/missing volumes no longer imply a verified zero-volume session; the volume stays missing with an unavailable note. Positive reported volumes are retained.

## New source trials and remaining gaps

Free issuer RSS feeds for FEIM and APPS and issuer/distributor releases for LTRX returned dated titles and URLs. They were validated as possible enrichment sources; a general issuer-feed registry was not deployed. The LTRX issuer CMS and distributor timestamps conflict, so reconstructed historical times require source-specific provenance.

Nasdaq public after-hours endpoints returned nonzero values for LTRX, FEIM and SAIC in about one second, but volumes were 7,142 / 4,135 / 9,616 versus Finviz 92,020 / 28,870 / 129,888. Price/volume snapshot times and source coverage differ. This replacement was excluded because equivalence was not established.

Float, share-class/market-cap reconciliation, four-hour equivalence, yearly returns, annual EPS growth, revenue surprise, insider transactions and trades remain unresolved. SEC filing cover pages explain WTTR stale shares and CRCT class-total differences; a general reliable share-class parser has not passed deployment tests. Reported revenue alone does not supply analyst-consensus surprise data.

## Verification

Live source requests were bounded to 8–15 seconds and a few representative tickers. Saved responses were replayed through actual collector functions without running its module-level collection. Regression tests use standard unittest, numpy and pandas, require no network and are saved with compact source fixtures.

Final combined regression result: **10 tests passed in 0.338 seconds**, with pandas future warnings treated as errors. Collector syntax also passed.

Run: `python -m unittest discover -s tests -p test_collector_fields.py -v`

The existing collector has startup/collection side effects, so tests extract its actual function definitions and selected merge blocks instead of importing and launching a full collection. A complete GitHub run and broad-universe post-patch accuracy remain unverified. Previously saved snapshots are not rewritten by this patch.
