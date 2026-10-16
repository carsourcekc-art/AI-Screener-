# Actual GitHub screener test — October 15, 2026

The run saved **500 useful stock records**. Every selected ticker survived, including incomplete records. It also saved all **2,574 basic records** returned by the inexpensive starting query. The collector stopped at one optional company-data request, so this is a useful partial result, not proof of an entirely completed daily run.

[GitHub run 38827008172](https://github.com/thedukeryan/AI-Screener-/actions/runs/38827008172) · [500-stock CSV](../outputs/research/2026-10-15/38827008172/screener.csv) · [All saved fields](../outputs/research/2026-10-15/38827008172/extended.csv) · [Health report](../outputs/research/2026-10-15/38827008172/health.json)

## What is locked in

- Yahoo's working filtered query supplies the starting list. Repeated company requests caused the slow run; downloading the initial list was not the main problem.
- Select roughly 500 before requesting histories. Keep the broader basic list too.
- Alpaca multi-stock daily history first, with Yahoo for missing/conflicting histories. This used the actual GitHub API key, not the ChatGPT plugin.
- Preserve useful incomplete rows and extra fields. Save completed batches, then commit datasets into GitHub durably.
- Keep the broad research path separate from the old strict screen. Code pushes run checks; large collection and live research remain manual.

The broad test settings were NASDAQ/NYSE, $100M–$10B market cap, price above $2 and average volume above 100,000. Float, relative volume and recent gains are not admission requirements. A stable ticker sample limits requests without selecting only current winners. This is a research cohort, not a claim to screen every listed stock.

## Actual saved results

| Data | Stocks out of 500 |
|---|---:|
| Company and market cap | 500 |
| Current price and daily OHLC | 498 |
| Weekly/monthly performance, RSI and ATR | 459 |
| Float shares | 451 |
| Sector and industry | 440 |
| Sales | 355 |
| Insider and institutional ownership | 237 |
| Earnings date | 231 |
| Current and quick ratio | 227 |
| Beta | 211 |
| Recent news headline | 28 |

The regular CSV contains 72 columns. The extended file preserves 292 columns, including source/status/date information and additional SEC fields. Populated does not mean independently audited for every stock. Forty-one rows have basic data but no completed technical history. Two stale quotes are retained separately instead of being labeled current prices.

Still empty in the regular CSV: EPS Growth This Year, Revenue Surprise, Insider Transactions, Institutional Transactions, LT Debt/Equity, Performance (4 Hours), All-Time High, All-Time Low, Trades, After-Hours Close, After-Hours Change, After-Hours Volume and Daily Digest. Some are later-stage fields the interrupted collector never reached. Do not infer that all sources lack those values. Saved SEC transaction details are different from a validated Finviz-style transaction percentage.

## News and request use

News attempted 153 of 358 eligible records and saved headlines for 28. Another 205 were pending when the seven-minute news budget ended. That is **28/500 overall (5.6%)**, or **28/153 attempted (18.3%)**. The remaining records cannot be labeled “no news.” All attempted records had limited/failed source coverage. The lookback stayed at four days in this test.

The log records 20 NewsData discovery requests and eight Alpaca news discovery requests. Those calls returned 121 and 140 possible links respectively, before issuer/date/relevance checks. Possible links are not validated headlines and may overlap. Provider account usage before the test was not exposed, so neither remaining credit balance nor a quota failure can be inferred from headline counts. Request counts are not a dollar charge. Bigdata was not used.

The full collector's final Yahoo request summary was not exported because the optional stage stalled. The saved discovery report records 13 Yahoo HTTP requests, zero 429 rate-limit responses, 12 HTTP 200 responses and one 404. Do not report these as the total Yahoo requests for the entire run.

## Speed and alternatives

Alpaca accepted **423 of 500 histories in 8.562 seconds using 17 requests**, all HTTP 200. Current accepted closes matched Yahoo exactly. Seventy-three histories were rejected for volume disagreement and four for insufficient/stale history. With existing cache, only 47 names needed Yahoo history work. Price calculations finished about three minutes after the collector began. The Yahoo-only comparison was intentionally stopped after it proved much slower; its completed work was recovered separately.

One-call source checks also worked: TradingView returned 500 rows in 0.272 seconds; Nasdaq and other-listed directories returned 5,632 and 7,660 records in 0.187/0.224 seconds. The directories lack the needed size/price filters. TradingView's public response works currently but is not a supported unattended data API. FMP had no configured key and made no request. Finviz paid access remains excluded. No new subscription was purchased.

## Exact stopping point and remaining work

Collection took **1,424 seconds (23 minutes 44 seconds)**. At the advanced company-data stage, one optional Yahoo job produced no progress for four minutes. The supervisor stopped that collector and published the saved data. GitHub's job succeeded because saving/recovery worked; health.json correctly says collector_completed=false. The exact reason inside that provider request is not proven.

The repair keeps validated cached advanced fields but defers new optional advanced requests in research mode. It does not lower source checks, refresh old timestamps, delete tickers or change the legacy strict mode. All 42 focused local tests passed, including actual collector-stage deferral without source calls or refreshed cache dates. Actual [GitHub code checks](https://github.com/thedukeryan/AI-Screener-/actions/runs/38855052679) also passed: 712 tests, 48 subtests and all eight frozen prompt files. All 72 saved CSV coverage counts independently matched the health report. The completed live run predates this repair. The separate storage extension for raw rejected source bars also applies to the next run, not this saved file.

Next: verify the repair, repeat the same working 500-stock path on another completed trading session, and compare actual output before enabling the daily schedule. Improve news throughput separately using saved progress and already-returned links. Do not rebuild the starting-list system or repeat source research without a concrete new problem.

All code, data and this stopping point are saved in GitHub. The credit interruption did not erase the completed work. A recurring daily schedule is still paused.
