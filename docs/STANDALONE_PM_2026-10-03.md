# Standalone PM verification — October 3, 2026

Production needs no Finviz account or CSV. This run collected October 2 market data independently.

- Successful run: https://github.com/thedukeryan/AI-Screener-/actions/runs/37153705558
- Output artifact: https://github.com/thedukeryan/AI-Screener-/actions/runs/37153705558/artifacts/11284937928
- New CSV: `data/snapshots/evening/2026-10-02_evening_full.csv`
- 331 tickers; 233 columns; market-data date October 2.
- Collector and mechanical PM strategies finished in about 3 minutes 28 seconds with reused same-session cache. This is not a cold-start runtime guarantee.
- 56 tests and 19 subtests passed.
- Strategy report: `outputs/latest/evening_picks.md`, signal October 2, entry October 5.
- Strategy results are mechanical Python executions, not AI interpretation or AI research.

## Runtime changes

- `collectors/smcolab_extended.py`: save full price-cache checkpoints every 20 batches rather than every five; lossless gzip level 1. Price collection decreased from approximately 11 minutes to under three in the second run.
- SEC Form 4 checks have a shared 90-second budget, per-issuer 20-second budget and request timeouts capped at five seconds.
- Incomplete filing histories, request failures and issuers exceeding the filing limit stay unverified. They produce neither a partial ownership-change percentage nor a false zero.
- The insider function no longer repeats an unbounded Yahoo ownership request; existing collected ownership remains available.
- `tests/test_price_cache.py`: confirms the actual collector saves and reloads identical prices.
- `tests/test_insider_budget.py`: confirms expired time, too many filings and failed requests leave estimates missing.
- Normal workflow schedules and frozen strategy prompts were not changed.

## Exact coverage

Filled values are not a new accuracy comparison. Some missing values mean unavailable data or a metric that does not apply.

| Field | Filled / 331 | Missing / 331 |
|---|---:|---:|
| Market Cap | 331 | 0 |
| Shares Outstanding | 331 | 0 |
| Shares Float | 330 | 1 |
| Float % | 330 | 1 |
| EPS (ttm) | 326 | 5 |
| EPS Growth Quarter Over Quarter | 269 | 62 |
| EPS Next Q | 312 | 19 |
| EPS Growth This Year | 306 | 25 |
| EPS Surprise | 313 | 18 |
| Revenue Surprise % | 301 | 30 |
| Insider Ownership | 241 | 90 |
| Insider Transactions % Est | 0 | 331 |
| Institutional Ownership | 241 | 90 |
| Institutional Transactions % Est | 330 | 1 |
| Trades | 0 | 331 |
| After-Hours Close | 327 | 4 |
| After-Hours Change | 327 | 4 |
| After-Hours Volume | 300 | 31 |
| Short Interest | 330 | 1 |
| Short Interest Previous Month | 330 | 1 |
| Short Interest Change % | 330 | 1 |
| Quick Ratio | 312 | 19 |
| LT Debt/Equity | 294 | 37 |
| Gross Margin | 331 | 0 |
| Operating Margin | 331 | 0 |
| EV/EBITDA | 283 | 48 |
| Beta | 331 | 0 |
| Analyst Recom | 306 | 25 |
| News Title | 127 | 204 |
| News URL | 127 | 204 |
| News Published At | 127 | 204 |
| Daily Digest | 127 | 204 |

## Still unresolved

- `Trades`: daily executed trade counts missing on all 331.
- `Insider Transactions % Est`: missing on all 331; independent ownership-change calculation unresolved.
- `Insider Ownership` and `Institutional Ownership`: each filled on 241, missing on 90; prior accuracy differences unresolved.
- `Institutional Transactions % Est`: filled on 330 but remains an estimate with accuracy differences.
- `Float %`: seven values above 100 need correction: BATRK 110.43%, INDV 102.54%, XMTR 110.58%, BELFB 110.69%, SDGR 100.51%, DXYZ 152.49%, SG 104.63%. Their correct share denominator/effective date is unresolved.
- `News Title`, `News URL`, `News Published At` and `Daily Digest`: filled on 127, missing on 204. Digest is collected news/headline text. Automatic AI search and AI summaries are not deployed.
- `EPS (ttm)`, `EPS Growth Quarter Over Quarter`, `Quick Ratio` and `LT Debt/Equity`: prior ticker accuracy exceptions remain alongside the missing counts above.
- `All-Time High`, `All-Time Low` and `Performance (4 Hours)`: populated but prior definition/history differences remain. Five-year high/low replacement not implemented.
- `Gross Margin`, `Operating Margin`, `EV/EBITDA`, `Beta`, `Analyst Recom` and EPS/revenue estimate and surprise fields retain previously documented ticker exceptions. This run verifies execution/coverage, not Finviz parity.
- Accepted market-cap differences remain accepted. Reviewed WTTR/CRCT share-class fixes and LFCR fiscal EPS correction appear in this output.
- October 3 collection is not a reconstruction of everything known on October 2; financial/news ingestion timestamps remain important for backtests.

## Confirmed output examples

- WTTR: market cap $2.572B; listed shares 128,942,892; float 92.8912%.
- CRCT: issuer market cap $1.366B; listed Class A shares 54,662,100; float 82.2949%.
- LFCR: quarterly EPS growth -242.917%, correcting the prior positive value.
- After-hours close/change filled 327/331; after-hours volume 300/331.
- Previous-month short interest and short-interest change filled 330/331.

Two preceding runs timed out. Their older CSVs are not fresh PM results. Only the successful run above produced the verified October 2 output.
