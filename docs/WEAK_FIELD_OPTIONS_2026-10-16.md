# Weak fields and next additions — October 16, 2026

This is the earlier weak-field review, updated with October 16 implementation status. No full live screener was started. A separate six-ticker plugin/source spot check was completed; see the current implementation checkpoint.

## What was added or already existed

- **Four-hour performance:** the completed-bar calculation is already in the collector and was verified in the October 7 file (281 valid, 7 baselines too old, 1 invalid endpoint). The October 15 run stopped before that step. A later code check added bounded handling for optional requests; the next live run still needs to confirm the field populates.
- **Five-year highs and lows:** accepted rolling, split-adjusted five-year definition retained. Correction to the earlier explanation: research inherited a compact-mode branch that suppressed uncached downloads, in addition to the October 15 run stopping early. That branch is fixed for research. Five-symbol downloads checkpoint completed ranges. Explicit 5-Year High/Low aliases complement legacy names in extended.csv; live population is still pending.
- **Daily performance:** already represented by `Change` (versus previous close) and `Change from Open`. No duplicate field is needed.
- **Other prior suggestions already in the 292-column extended file:** consecutive up/down days; QQQ-relative daily, weekly and monthly performance; dollar volume; 20-day average dollar volume; ATR%; volume versus five-day average; highest volume in 20 days; days to earnings; 20-day ranges.
- **Added in code:** `VWAP`, `VWAP Distance %`, `VWAP Source`, `VWAP Session`, and `VWAP Status` are derived from the saved Alpaca daily bar only when the stock passed the existing source comparison. No extra provider request is made. These fields will appear in the extended research file, not the 72-column Finviz-style export. GitHub code checks passed in [run 38866147591](https://github.com/thedukeryan/AI-Screener-/actions/runs/38866147591); its live collection step was skipped. The next live run is still needed to measure coverage.

## News and daily summary

**Current implementation supersedes the earlier recommendations below:** see [reliability/enrichment checkpoint](RELIABILITY_AND_ENRICHMENT_2026-10-16.md). Research news has 45 minutes; the bounded Luna web pilot, Gemini, market report and sector comparisons are connected in code. Bigdata is excluded. The following bullets explain the pre-change gap; they are not evidence of current live coverage.

- The earlier 44/132 news result was a promising partial run, not proof of exhausted credits. The October 15 500-stock run found 28 headlines among 500 rows; it attempted 153 of 358 eligible rows and left 205 pending when the news time budget ended. The zero rate-limit result across 480 Yahoo requests belongs to the older 200-stock run 38701607876; it is not a quota measurement for the latest 500-stock run. Provider credit balances are not exposed, so remaining credits cannot be confirmed from these logs.
- The automated path already uses bounded news feeds and tracks found, no-match, failed and incomplete states. It does not need a headline for every stock.
- **Before this change, ChatGPT/plugin news collection was not wired into GitHub Actions.** The previous five-stock plugin check found relevant results for 3/5 with Bigdata and 2/5 with The Fly; combined coverage remained 3/5. Automatic import, date verification at scale and cost/reliability were not proven. Keep any follow-up as a small, separately reviewed source-import test; Bigdata is now excluded because its credits do not reset.
- **Gemini Daily Digest code exists in the scheduled evening workflow.** The workflow passes the Gemini key to `run_evening.py`, which summarizes saved dated headlines. The October 15 research validation script did not call that Gemini step, so its blank Daily Digest does not show Gemini failed. The key's live availability and a recent successful digest for the selected 500 rows still need a status check; never print the key.
- A short daily/weekly market report is worth adding as a separate date-stamped file: SPY/QQQ/IWM day and week moves, market breadth, strongest/weakest sectors, and up to two verified market headlines. Numeric moves can be collected in one small benchmark batch. Headlines should use the existing verified news path; avoid another broad web/API search until budget and source coverage are measured.

## Universe and TradingView

- The 500-row run has two outputs: a 72-column Finviz-style CSV and a 292-column extended CSV for future prompts/backtests. The extended fields are not missing from the 500-stock universe; they are excluded from the shorter export.
- The initial Yahoo query returned 2,574 inexpensive basic records; only the selected 500 received the slower, deeper enrichment. Those broad discovery rows are saved too, but do not all receive the same detail requests.
- TradingView returned 500 rows in 0.224 seconds in a one-time public-scanner probe, with a reported total of 3,015. This shows the route can return a filtered list, but it is not a supported unattended data API and repeated reliability/filter matching are unproven. Keep the working Yahoo filtered query as the production start for now. Nasdaq listing files do not include price/cap filters; no FMP screener key is configured.

## Recommended order

1. Keep the next live test at **500** so it can verify the latest bounded-request fix and populate four-hour/five-year fields against the previous saved run. Changing to 700 would add 40% more tickers and work; it may increase the absolute number of populated rows, but it is not likely to improve each ticker’s coverage and could lengthen the run.
2. Check field coverage and statuses after the run, including VWAP and Gemini digest. Do not infer credit exhaustion without provider quota evidence.
3. If the 500 run completes, compare a later 700-row run against it. Add the separate market report after choosing the final short layout and headline source.
4. Treat sector-relative performance as a later optional field. QQQ-relative performance already exists; sector ETF mapping and coverage need a clear, repeatable rule.

## Evidence

- Latest 500-stock run and exact field counts: `docs/RESEARCH_RUN_REVIEW_2026-10-15.md`.
- Field-by-field October 15 checkpoint: `docs/SCREENER_FIELD_REVIEW_CHECKPOINT_2026-10-16.md`.
- Starting-list results: `docs/diagnostics/SOURCE_OPTIONS_2026-10-15.json`.
- Code change for VWAP: commits `ecf0624`, `2163a6f`, `233fbad`, `9d51199`,  `b5a372f` and `73f72ba`.
