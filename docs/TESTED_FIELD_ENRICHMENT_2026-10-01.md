# Tested field enrichment — October 1, 2026

The daily collector now uses TradingView primary US listings for float shares, annual forecast EPS growth, next-quarter EPS estimates, reported quarterly EPS growth (year over year), EPS/revenue surprises, TTM margins and EV/EBITDA. Float is applied before the existing selection filter. Financial fields are applied after legacy retries so they are not overwritten by older cached data.

Official published FINRA files supply short-interest shares. Short Float uses the same selected float-share denominator. Short Ratio uses 63 completed Alpaca SIP daily volume sessions. Existing GitHub Alpaca secrets are passed to the scheduled collector. Partial pagination, incomplete regular sessions and insufficient history cannot produce a replacement ratio. No IEX fallback or fabricated zero is used.

The yearly price-return window uses the inclusive 252-session baseline verified on LTRX, FEIM and SAIC. Other price-window and after-hours definitions remain unchanged pending broader validation.

## Validation

The 60-ticker source tests found: float shares 60/60; revenue surprise 58/58 comparable; annual EPS growth 55/58; EPS surprise 54/58 within the original stricter tolerance. Follow-up tests found Short Float 60/60, Short Ratio 59/60 within 5%, EPS Next Q 56/58, quarterly EPS growth 51/52, gross margin 56/56, operating margin 58/60, and EV/EBITDA 42/45. Two bank operating-margin replacements are withheld because they failed comparison. Provider disagreements are recorded, not scaled to force a match.

The new integration tests replay actual saved source responses and Finviz exports; they test filtering, units, missing data, conflicts, FINRA parsing, complete volume windows, pagination failures and the three yearly-return examples. The separate Quick Enrichment Verification workflow runs the full existing test suite plus one bounded 60-ticker live check of the actual production module. It saves a sample CSV, comparison report and source evidence without executing the full-universe collector or backtests.

## Evidence and limits

The existing screen CSV gains compact Enrichment Conflict Fields, Enrichment Source Status and Field Provenance File columns. Field provenance records selected and prior values, selected and candidate sources, retrieval time, known effective dates, period, definition version, missing values and conflicts. Unknown source dates and next-quarter fiscal-period alignment remain explicitly unverified. Current TradingView snapshots are not historical consensus data.

The evening collector saves raw response snapshots and field provenance under data/source_snapshots. Responses and shared FINRA files are compressed losslessly; the scheduled output commit includes them. A source failure retains available previous values and records the missing candidate. Existing immutable evening snapshots are not rewritten. Morning overlays inherit the prior evening fundamentals and source references; this change does not create a fresh morning fundamental collection or scheduled AI prompt calls.

Share-class market cap, float percentage, insider and institutional changes, beta, trade counts and after-hours definitions remain flagged as unresolved. No Finviz stock data is scraped. Frozen strategy code and selection rules are unchanged; updated inputs may produce different future picks.
