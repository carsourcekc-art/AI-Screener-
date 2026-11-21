# Proposed lean screener design

Recorded 2026-11-20. User wants this design saved for review before implementation or a test run.

1. Use TradingView bulk screening to discover a large US universe and collect all available bulk fields, including useful extra fields beyond the reference CSV whenever obtainable at minimal additional request and processing cost. Retain the source values and definitions, observation dates, and a dated large-universe snapshot for future research; do not silently discard unmapped fields. Identify provider restrictions, unsupported columns, and missing values rather than inventing coverage. Collect all available Finviz screener fields as well for the candidate list, preserving distinct source values where definitions or capture times differ.
2. Apply the user's selected filters and derive a list of up to 500 candidates. Support micro, small and mid cap views. Preserve both lists.
3. For candidates, retrieve available Finviz screener fields in bulk, including the available news headline, URL, time and Finviz Daily Digest when available. Avoid generating AI digests. Keep source and observation time; do not claim a missing value was checked if it was not.
4. For fields not available on Finviz's bulk screener, the user reports the existing screener uses:
   - Performance (4 Hours): Yahoo five-minute prices, percentage change over four hours.
   - Trades: Alpaca historical SIP data, daily trade count. Confirm access and coverage, including plan and timing, before relying on it.
   - After Hours Close: last available Yahoo after-hours five-minute close.
   - After Hours Change: that close versus regular session close.
   - After Hours Volume: Yahoo after-hours five-minute volume.
   Verify time windows, units, coverage and source availability when implementing.
5. Save partial results at each stage; mark incomplete runs and missing data honestly. Keep schedules off. Preserve the existing full screener.
6. Preserve dates, provider attribution, and actual field definitions for historical snapshots. News is titles, URLs and dates; no article summaries to generate.
7. The user reports multiple past stops at about 1,000 tickers, which suggests a possible limit. One documented run returned 403 at 1,001 and a later run at page one. The actual limit and any reset period remain unverified; record outcomes, test access within the approved scope, and honor blocks.
8. Treat this as a proposed plan, not built or validated. No new run is authorized by this note.

## Locked output layout

Three separate dated universe CSVs: micro below $300M, small $300M to below $2B, and mid $2B to $10B inclusive. One additional Finviz-style selected CSV contains up to 500 screened tickers, with Finviz enrichment and the other requested fields. No duplicate combined universe CSV. Keep a separate Other CSV only when stocks have unknown market caps or caps outside these ranges, so they are not lost. Preserve TradingView bulk fields and Finviz source values, partial outputs and source timestamps. These are output groups, not separate independent collection runs. Build a separate test screener; keep the existing full screener unchanged and scheduled runs off. Do not start a full production run under this request.
