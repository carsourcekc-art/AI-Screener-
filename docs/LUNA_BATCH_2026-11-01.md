# Luna reporting batch handoff

Date: November 1, 2026  
Working branch: `planning/api-improvements-20261029-oul8h6`  
Status: code and documentation prepared; no screener run or provider call started.

## Completed

1. Added [the source inventory](SOURCE_INVENTORY_2026-11-01.md). It separates
   code that exists, sources tried in the latest saved run, and fields that
   actually received values. It records observed limits and errors without
   showing secret values.
2. Added saved run metrics. New source runs will record stage times, per-field
   coverage, values added after the initial snapshot, only those new fills
   explicitly named in provider receipts, request and failure counts, observed
   cache status labels, and key gaps.
3. Improved the GitHub completion note. It will link the real Actions run, the
   saved CSV download, and the metrics report. It will also show saved row
   count, key gaps, and the slowest stages when their times were recorded.
4. Updated the current operating pages with the working branch, latest known
   run, CSV link, manual-start rule, and future news-summary note.

Code changed: `src/screener/compact.py`, `src/screener/run_metrics.py`,
`scripts/run_research.py`, `scripts/preserve_research_outputs.py`, and
`scripts/publish_research_outputs.py`.

## Limits kept clear

The added report does not turn a cached value into a fresh API result. It
compares final values with the initial basic snapshot, and separately counts
only accepted fills that a provider receipt explicitly names. If a route does
not save request counts, retry counts, cache lookups or field fills, the report
will label that part missing instead of guessing. Its request total is marked
as a lower bound when a source route has no run receipt.

The latest saved run remains the October 30, 2026 market session, run
41245900496. No new live check was authorized here, so the added reporting code
has not been proven by another GitHub run. No tests were run in this batch.

## Sol review items

- Review the new metrics code and its report output format before a future
  manual test.
- Add saved request and timing receipts for TradingView and SEC, then improve
  cache and retry counts where collectors can report them safely.
- Correct the Finviz path so eligible missing fields on every retained selected
  ticker are visited, including rows without accepted price history.
- Keep Groq and NVIDIA out of production until their credentials, limits and
  bounded data inputs have an explicit implementation and test plan.
- Propose one manual comparison run after the review. Do not start it
  automatically.
