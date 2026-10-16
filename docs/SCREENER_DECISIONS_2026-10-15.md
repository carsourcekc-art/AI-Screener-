# Research screener implementation decisions — 2026-10-15

Current requirements: [SCREENER_GOALS.md](SCREENER_GOALS.md).

## Chosen combination for the real GitHub validation

1. Use the working Yahoo filtered bulk query for a starting pool. Downloading the pool is inexpensive; the repeated per-company history work was the main delay.
2. Select roughly 500 tickers before per-company history work. Use the existing stable SHA-256 sample, rather than selecting today's winners or the first alphabetical names. This creates a repeatable research cohort; it is not a screen of every listed stock.
3. Remove float, relative-volume, weekly and monthly performance requirements from this research collection path. Keep missing/foreign-country flags for later analysis instead of deleting already-collected rows.
4. Reuse the working price, company, news, insider and bulk field adapters and their budgets/cache. Keep the original compact mode available separately.
5. Save all returned basic rows immediately, then save completed batches and stages. A stopped later stage produces a clearly labeled partial dataset with its actual error, rather than losing earlier work.
6. Save datasets in the repository, not only a 30-day Actions artifact. Additional raw request evidence remains in the artifact.

Initial test settings retain NASDAQ/NYSE listings, market cap $100M–$10B, price above $2, and average volume above 100,000. These broad settings already returned over 2,500 rows in the prior test and include micro, small and mid caps. They are practical test settings, not a new requirement to reproduce the Finviz list. All useful basic rows are saved even though only the selected cohort gets further requests.

## Options compared

| Option | What is known | Decision for this validation |
|---|---|---|
| Yahoo filtered query | Prior live test returned 2,573 rows; its source query is already working | Primary starting source; keep its timing/request report |
| TradingView | Existing field adapter has saved responses; official documentation does not offer a supported unattended data API | Measure a single public-scanner response, retain existing adapter, and keep manual CSV as a possible backup; do not make the entire run depend on it |
| Nasdaq Trader directory | Official free automatic listing files; no cap/price/volume data | Measure downloads; fallback list only, since it does not eliminate per-ticker work |
| FMP screener | Documented company-screener endpoint; configured free-account eligibility is unproved | One request using the existing key, without upgrades; record actual response |
| EODHD | Documentation lists 20 free daily credits and a 5-credit screener request; account/endpoint access not established here | Research candidate only; do not add accounts or use welcome credits to claim sustainable operation |
| Weekly manual list | User accepts a periodic manual download | Useful backup; record list date and refresh daily fields separately |
| Finviz API | Conflicts with canceling Finviz | Rejected |

No new paid subscription or Bigdata request is introduced. Prior account usage is unknown unless exposed by the provider and must not be assumed zero. Probe failures are recorded without retrying or preventing the working Yahoo route.

Official references checked:
- https://www.tradingview.com/support/solutions/43000474413-i-need-access-to-your-api-in-order-to-get-data-or-indicator-values/
- https://www.tradingview.com/support/solutions/43000795699-mcp-server-connect-your-ai-assistant-to-tradingview/
- https://www.tradingview.com/support/solutions/43000474432-how-to-export-screener-data/
- https://www.nasdaqtrader.com/Trader.aspx?id=help
- https://site.financialmodelingprep.com/developer/docs/stable/search-company-screener
- https://eodhd.com/financial-apis/api-limits

## Implementation and evidence

- New entry point: `python scripts/run_research.py --target 500`.
- New workflow: `Research Screener Validation`, manual live launch; pushes run code checks only.
- Independent research settings: `config/research.json`.
- Saved under `outputs/research/<session>/<run_id>/`: all basic rows, selected basic rows, 72-column screener CSV, full extended CSV, health report, selection/settings and digest manifest.
- Source-option probe reports: `outputs/research/source_trials/<run_id>/`.
- Tests include retaining 600 rows with only 400 enriched, keeping zeros/false values, preserving extra fields across batches, retaining rows outside old filters, not labeling old quotes current, and publishing partial data after an interrupted collector.
- Local focused suite: 71 tests and 17 subtests passed. The full local pass initially had 704 passing and two missing-fixture errors; the missing reference files were restored and both affected cases passed. All eight frozen prompt hashes verified. Actual combined-path GitHub checks passed 710 tests, 48 subtests and all eight frozen files. The live result saved 500 records but the collector was partial after an optional advanced request stalled. See [actual review](RESEARCH_RUN_REVIEW_2026-10-15.md).
- Working pre-change version preserved on `recovery/working-before-research-2026-10-15` at commit `01904bfb3d0d72c0ff3799219565177d219b9e4e`.

## Success criteria for the real run

Inspect actual CSVs, not just a green job: source/basic/selected/saved ticker counts; no loss of selected rows; populated field counts; collector completion versus early partial recovery; runtime and source/request errors. Optional missing news/ownership fields do not fail data retention. Do not call a basic-only recovered file a fully enriched 500-ticker success.

Enable a daily schedule only after actual output and repeated-session reliability are checked. The validation workflow itself is not a recurring schedule.

## Measured bulk-history improvement

GitHub pilot [38826405882](https://github.com/thedukeryan/AI-Screener-/actions/runs/38826405882) on commit 290a859e18f0f6622a0434801ee521c95d307f92 fetched completed-session SIP history for the same type of 500-name sample. It accepted 419 names in 8.374 seconds using 17 HTTP requests, with zero HTTP errors and exact current-close matches on every accepted name. It rejected 76 for volume disagreement above 15% and five for insufficient/stale history. Detailed proof is in diagnostics/BULK_PRICE_PILOT_2026-10-15.json; raw histories are in artifact 12015471132. The Alpaca plugin call separately failed internally; this successful result came from the actual GitHub key/API, not that plugin.

Adopt bulk Alpaca history first for the research validation, with Yahoo retained for missing/conflicting names. Keep pagination completion, current-session checks, original source labels and the conflict rejection rules. The source seed is applied before deciding which names still need Yahoo history. Do not quietly accept conflicting volume or downgrade to IEX. The first Yahoo-only 500-name run remains a baseline measurement, with all completed work retained. The actual combined-path run accepted 423 histories and saved 500 useful rows; the later optional-request stall and field coverage are recorded in the actual review.

Official bulk/history access references:
- https://docs.alpaca.markets/us/reference/stockbars
- https://docs.alpaca.markets/us/docs/market-data-faq

## Retain returned source fields even when a comparison fails

The next capture also retains compressed raw SIP responses in the run evidence and saves current-session source bars (including provider VWAP and trade counts) with the daily dataset. Rejected histories remain excluded from normal calculations, while their original returned fields are available separately for future research. This storage-only extension makes no additional requests and does not lower the source checks. Ten bulk/retention tests passed locally, including preserving a rejected symbol's source bar.

## Finite follow-up queue

1. Repeat the same working roughly 500-ticker workflow on the next completed trading session before enabling its daily schedule.
2. Improve news throughput using the already-returned API candidates and saved progress; do not require headlines for every stock.
3. Investigate SIP/Yahoo volume disagreements with retained source evidence. Do not silently lower comparison checks or delete useful rows because one field differs.
4. Keep exact insider/institutional transaction changes, lifetime ranges and other optional empty fields separate from the working daily capture.

The old broad workflow's push trigger has been removed, so broad collection is manual only. Forty scheduling/startup tests passed after this change. Do not restore automatic thousands-ticker collection on code pushes.

## Optional advanced requests after the actual run

One advanced Yahoo detail job stalled for four minutes. In research mode, reuse validated cached advanced fields and defer new slow advanced requests. Do not refresh their retrieval dates or carry fields needing revalidation. Keep the strict legacy mode unchanged. The completed live run predates this repair; its check results and remaining live validation are recorded in the actual review/state.

Forty-two focused local tests passed after the optional-request repair, including actual collector-stage behavior and the row-retention/bulk-price checks. A new full live run has not yet exercised that repair.

Actual GitHub checks for the repair completed successfully in run 38855052679: 712 tests, 48 subtests, eight frozen prompt files. This was code validation and did not repeat the live market-data pull. All 72 saved coverage counts matched the CSV independently.
