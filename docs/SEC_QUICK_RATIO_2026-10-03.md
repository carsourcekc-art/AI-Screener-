# SEC Quick Ratio follow-up — 2026-10-03
## Scope
The production collector now calculates Quick Ratio from SEC companyfacts **only for issuers whose facts it already fetches through its existing fallback**. This does not claim universe-wide Quick Ratio coverage. No additional production requests or screener filters were added.

Formula: (AssetsCurrent - InventoryNet) / LiabilitiesCurrent.
Components must come from the same filing and financial period, filed on or before the target session. Reject missing components, mismatched periods, nonpositive liabilities and periods older than 200 days. Financial-sector/real-estate replacements are withheld. Missing inventory is never treated as zero.

## Comparison
Bounded live check: https://github.com/thedukeryan/AI-Screener-/actions/runs/37107634508
20-ticker sample: WTTR/CRCT plus 18 seeded selections among 72 nonfinancial common benchmark tickers with known SEC CIKs. This is not a random sample of the entire screener.
13 usable candidates; all 13 within 5% of the dated Finviz values.
Previous collector values: only 5 of the same 13 within 5%.
Seven missing components were rejected; all 20 companyfacts requests succeeded.
Collection took 8.5 seconds. Raw companyfacts and report were retained in the workflow artifact.
13 comparison facts/source URLs/retrieval timestamps are preserved in tests/fixtures/sec_quick_samples.json.

## Production integration
- collectors/sec_fields.py: tested ratio calculator, application helper and separate candidate share-class extraction.
- collectors/smcolab_extended.py: retain Quick Ratio evidence from already requested SEC companyfacts, apply verified candidates after legacy retries, use SEC cache schema 3.
- collectors/field_enrichment.py: 5% Quick Ratio conflict tolerance.
- Source, period, filing date, component facts and previous value are saved in existing field_provenance.json. CSV gains Quick Ratio Source/Period End/Filed where replaced.
- Existing values remain when an SEC candidate is unavailable or rejected.
- Cache schema bump refreshes existing SEC candidates once; no expanded request universe.
- The separate share parser successfully extracted WTTR and CRCT Class A/B values from filing contexts without ticker-specific patterns. It does not select economic market-cap or float denominators and is not connected to automatic share replacement.

Verification: https://github.com/thedukeryan/AI-Screener-/actions/runs/37108087045
Includes existing suite plus six new test cases: 13 source comparisons, missing/stale/future financials, invalid denominator, class extraction/cutoff, replacement/fallback/provenance behavior, and actual collector SEC fetch path.
No full screener was run for this change.

## Remaining work
Broader Quick Ratio coverage requires additional facts collection or filing parsing; seven missing-inventory cases need explicit filing evidence.
Share-class economic mapping still must be confirmed before fixing Shares Outstanding, Market Cap and Float %.
Other unresolved fields from the prior audit were not changed.
