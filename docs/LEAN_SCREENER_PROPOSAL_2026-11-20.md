# Proposed lean screener design

Recorded 2026-11-20. User wants this design saved for review before implementation or a test run.

1. Use TradingView bulk screening to discover a large US universe and collect available fields. Keep a dated large-universe snapshot.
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
7. Finviz returned 403 after 1000 stocks once and on page one another time; a 1000-ticker limit or daily reset is not established. Test actual access and honor blocks.
8. Treat this as a proposed plan, not built or validated. No new run is authorized by this note.
