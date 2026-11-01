# Fresh source validation: November 1, 2026

Run [41339682868](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/41339682868) completed successfully on `planning/api-improvements-20261029-oul8h6`. GitHub reports success; the screener's health is `PARTIAL` because some optional fields and source checks remain incomplete. The run took 650 seconds, retained all 25 selected rows, and selected the same 25 tickers as the comparison run.

## Fresh cache verification

The run's `health.json` records `source_cache.mode` as `FRESH_SOURCES`, with a run-specific data cache at `.cache/research_run/41339682868/fresh_sources`. It records `prior_market_data_reuse_allowed: false`. Both GitHub Actions cache restore steps were skipped, and saving the normal cache was skipped. The shared API usage ledger stayed active; provider quotas were not reset. External provider caches remain outside this option's control.

The main [CSV](https://github.com/carsourcekc-art/AI-Screener-/blob/a86b2a074304fb0d33b60dc1b8464ecaa78ba549/outputs/research/2026-10-30/41339682868/screener.csv) contains 25 rows and 194 columns. Discovery returned 2,622 basic rows. The collector and extras completed. Yahoo made 176 requests, with 175 HTTP 200 responses and one request error. The tested adapter report records TradingView at 1/1 HTTP 200 and Alpaca field enrichment at 3/3 HTTP 200. Keyed news discovery recorded 857 raw records, 108 unique articles and 169 ticker matches. Linkup had no configured credentials and made no requests. The publisher and feed pass visited 24 of 24 companies and reported headlines for 23, but every company had at least one limited or failed source. Across 270 requests it recorded 24 HTTP errors and two timeouts, so this was not complete publisher verification. Gemini used two requests from the eight request cap. The overall request count is only a lower bound of 494 because SEC filing and XBRL requests had no per run receipt.

## Results against run 41277256276

All 25 tickers matched. Across the 72 original screener columns, the fresh run gained seven populated ticker and field pairs and lost one: ABG's `Performance (4 Hours)` is blank in the fresh run. Before the title-quality defect below is accounted for, `News Title` and `Daily Digest` each rise from 22 to 24 filled rows. The four generic quote/profile pages mean those headline totals overstate valid stories. This is a coverage comparison, not proof of accuracy.

Across all common exported columns, 36 populated pairs were gained and 33 lost. The secondary two-week news fields were missing for BOW, QMCO and SB despite appearing in the older output. The fresh run also lacked some cached insider-activity estimates. The missing exact `Insider Transactions` and `Institutional Transactions` fields remain blank for all 25 rows because complete comparable ownership snapshots were not available.

## Defect found and repaired offline

The fresh output exposed a source quality defect: Parallel supplied current dates for generic stock quote or profile pages, and the screener accepted them as news. Examples appeared for CMP (`FinancialContent ... Stock Quote`), QMCO (`Common Stock ... Stock Quote`), SB (`Stock Price, News, Earnings & Company Profile`) and BOW (`Common Stock ... Stock Quote`). Their issuer and date checks passed even though the pages were not individual news stories. These records had `api_supplied_publisher_not_checked` provenance.

`collectors/news_provider_discovery.py` now rejects generic stock quote, share quote and company profile page titles from both the dated story path and the undated publisher-verification candidate path. The raw API receipt remains available and records `generic_instrument_or_profile_page_title` as its rejection reason. Regression tests cover all four examples.

The focused offline suites passed: 42 tests, one warning. This filter has not yet had a second live validation. Any further collection requires a new explicit start from Mike. Automatic schedules remain off.
