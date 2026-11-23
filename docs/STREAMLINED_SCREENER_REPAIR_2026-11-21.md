# Streamlined screener corrections

Mike authorized the researched suggestions with “Proceed with suggestions.”
This revision applies them to the separate streamlined screener. No live
collection, request file, schedule, production collector or old result changed.

## Behavior

Broad TradingView discovery now filters only US country, Nasdaq/NYSE exchanges,
stock type and cap up to $10 billion. Existing three cap groups and four view
layout are preserved. The base discovery limit is 2,000; supplementation can
add Finviz qualified stocks outside the first capped discovery page set.

Finviz itself now applies the exact supplied original filter string. Its
ordered screener pages determine the selected list and values, up to 500.
The old local weekly maximum of minus 1 percent and all substitute TradingView
selection thresholds are removed. Each Finviz page supplies membership and
fields together; no redundant ticker enrichment pass is needed. Fewer matches
are reported as a shortfall, not padded or silently relaxed.

Missing TradingView extras are requested explicitly in batches. Failure to
return one never deletes its Finviz selected row. Supplementary stocks are
marked in broad views, preserving source geography and cap data. Data that
cannot be mapped remains NA with source coverage status.

Alpaca historical SIP five minute collection is the primary intraday path,
paginated in 100 symbol batches with an at least 16 minute delayed cutoff.
A single Yahoo SPY chart supplies actual session bounds. The completed regular
close reference comes from the same date's Finviz Price value. The last
15:55 interval price is not substituted as the official close.

Yahoo remains a bounded fallback and news source. Irregular terminal quote
updates and zero volume closing quotes are not treated as extended trades.
Its after hours volume remains NA because saved responses demonstrated an
unreliable close boundary concentration. Independent sources keep going when
one fails. Partial files and raw responses remain available.

Daily SIP trade count, rolling four hour performance and closing boundary
volume treatment are not verified Finviz equivalents. These limitations are
visible in field statuses and manifest warnings. SIP extended volume is a
qualified source window sum, not a claim that closing auctions are excluded.
A lone boundary candle leaves extended measures unverified and unavailable.
No scaling or guessed data is used to force agreement.

Default CLI and workflow sizes are now full 2000/500. Smaller sizes require
an explicit request, correcting the previous default that caused an unwanted
small launch. This code update does not itself launch any collection.

## Validation

32 offline tests passed. The tests include saved public Yahoo response
regressions from November 20, the ALGT official close denominator example,
rejecting boundary-only extended data, bulk SIP pagination and calculations,
Finviz filter parameters and page offsets, independent membership despite
TV provider differences, supplemental symbol recovery, partial result
preservation and the four sheet workbook. Python and workflow YAML parse.
Workflow defaults are verified as full size.

No live provider request was made in this revision. The new direct Finviz
filter path and primary SIP intraday path still need a live run before their
current coverage or equivalence can be claimed. The previous run's 99.98%
Finviz value match does not establish exact new intraday field equivalence.

See streamlined_screener/README.md, FIELD_NOTES.md and BUILD_RECEIPT.json for
current operation, cautions and reproducible offline receipt. This document
supersedes earlier prototype selection and Yahoo intraday descriptions.
