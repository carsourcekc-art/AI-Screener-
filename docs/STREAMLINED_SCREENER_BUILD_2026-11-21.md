# Agreed streamlined screener build

This record supersedes the earlier proposal's all available TradingView field
retention plan. Mike approved a useful selected field set, not thousands of
period variants for each stock. It also replaces the prototype's incomplete
26 field collection and missing Yahoo/Alpaca implementations.

Implemented separately in `streamlined_screener/`. Existing production code,
legacy prototype and existing workflows remain unchanged.

## Locked layout and sourcing

* Three broad views: micro below $300M, small $300M to below $2B, mid $2B through $10B.
* Broad TradingView universe up to 2,000 qualifying US stocks. 98 configured data fields plus four identity/provenance columns. Conversions use TradingView values only.
* Fourth view: up to 500 candidates from those groups. Reference fields and mapped additions come directly from the Finviz screener. Missing Finviz values stay missing.
* Fourth view also retains 26 worthwhile TradingView additions that have no mapped Finviz counterparts. It never duplicates the common TradingView fields into this view as substitutes.
* Yahoo supplies four hour performance and the three after hours measures. Existing Alpaca credentials supply date aligned SIP daily trade count, when available. These five fields are never filled from TradingView.
* Excel workbook has exactly four sheets, with four matching CSVs. No duplicate full universe sheet. No digest generation, article download or AI research step.

Broad and selected filters are described explicitly in the README and config.
The stricter supplied profile's weekly maximum of minus 1 percent is restored;
the prototype omitted this bound. TradingView performance and volume windows
remain approximate equivalents. Fewer than 500 eligible stocks are retained
without relaxing filters. Missing float excludes a candidate.

Source responses, observation times, reporting periods and field notes are
saved. Same run comparison diagnostics distinguish arithmetic conversions
from unresolved provider methodology and timing differences. Differences alone
do not establish different underlying data suppliers.

## Build validation

21 offline tests passed on 2026-11-21. These cover selection, source separation,
pagination and Finviz batches, calculations, early closes, incomplete bars,
news buckets, request limits, 403 stop behavior, workbook layout and preserved
partial outputs. Python source and workflow YAML parse. All 99 requested raw
TradingView identifiers are in the previously saved provider catalogue or the
tested prototype identity fields. Counts include configured nullable fields;
they do not promise all fields populated for every stock.

No live provider requests, new GitHub collection runs or schedules were started
during this build. Next step is a separately requested small live test using
100 broad stocks and at most 20 selected stocks. This tests the new combined
workflow; earlier successful source samples do not validate this version.

Manual workflow: `.github/workflows/streamlined-screener.yml`. Full size inputs
are 2000 and 500. Default inputs are 100 and 20. A future authorized ChatGPT run
can use one new request file instead of repeated approval or monitoring.
Always attempt to save partial results and report actual gaps. GitHub artifacts
expire after three days; download any snapshots that must be retained longer.
