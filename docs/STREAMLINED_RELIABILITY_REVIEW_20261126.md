# Reliability and provider field review

User priority: accurate, complete, useful fields and reliable operation. Matching the Finviz ticker list or making different providers return identical numbers is not required. No ticker filters or membership were changed in this repair.

## Error reporting

Include connection errors, stopped sources, rejected symbols, collection failures and market report errors in saved summaries and the Coverage and Errors worksheet. Report missing key values separately from source failures. Successful retries do not imply an incomplete collection, while a source stopped by its circuit must remain explicit. Preserve all raw provider data and partial outputs.

## Market report sectors

The November 26 saved Finviz Groups response has header cells directly inside the table head without a row element. The old parser lost these headers. Recognize that layout and retain support for ordinary table rows. Offline replay produces 33 sector values: daily, weekly and monthly values for eleven sectors, without extra requests. No news source or market report redesign is part of this repair.

## Remaining Finviz differences

The ten Insider Transactions differences are direct provider numbers, not values substituted from TradingView. Preserve them and their observation times; the CSV alone does not prove whether a provider update or a calculation revision caused the differences.

Correction to the earlier comparison: LLYVK has August 6, 2026 and FULC has August 5, 2026 in both files. The CSV omits the times; the returned Finviz values include noon. These are date matches with unavailable time comparison, not two incorrect calendar dates. Do not manufacture time precision in future comparisons.

## Verification limits

Saved response replay and automated tests verify parsing, definitions and error propagation. They do not establish current provider availability or Finviz equivalence. No new live run or scheduled collection was authorized or started for these revisions.

Offline validation: 58 automated tests passed, including the saved sector table, source stop reporting, reference session guards, workbook export and partial output recovery. No live collection was started.
