# Screener checkpoint — October 16, 2026

Mike's goal is roughly 500 useful daily micro/small/some mid-cap stock records, retaining useful incomplete rows for 1–7 day and 3–12 month research. Stability matters more than speed. No new full live collection or daily schedule was started for these changes.

## Changes implemented

| Item | New behavior | What still needs a live test |
|---|---|---|
| News time | Local allowance increases from 7 to 45 minutes. Research checks all retained stocks rather than only old filter matches. Requests have spacing, bounded waits, a saved fair cursor, article caches and CSV checkpoints. | Actual visited/verified/pending counts across repeated sessions. More time does not guarantee an article exists. |
| Overall time | Collector allowance 110 minutes; optional extras 15 minutes; GitHub job 140 minutes including setup/save. A stalled individual source still times out; completed data is preserved. | End-to-end completion and provider pacing under the larger allowance. |
| Keyed providers | NewsData local request cap stays 20; Alpaca news stays 8. Public HTTP cap is 3,000 with 0.5-second spacing. Configured caps are passed to the actual client. | Provider credits/reset state remain unknown until provider responses/account evidence establish them. Caps count requests, not necessarily billable credits. |
| Five-year extremes | Fixed a compact-mode condition that disabled uncached five-year downloads in research. Five-symbol batches save completed histories. Explicit `5-Year High`, `5-Year Low`, `From 5-Year High %`, `From 5-Year Low %` complement legacy names. | Coverage in a newly completed file. The accepted rolling split-adjusted definition is unchanged; these are not lifetime extremes. |
| Four-hour performance | Preserves the accepted completed-bar calculation. Downloads five symbols at a time in research and checkpoints each batch. | Coverage on the next current-session run. No formula redesign. |
| Daily Digest | Research now invokes the existing Gemini headline-summary step. It receives dated saved headlines and links, not full article bodies. At most four existing bounded batch calls; statuses show missing key, input limit and API failures. | Valid current Gemini key/quota and successful summaries for this research path. |
| Market report | Separate short dated file: SPY/QQQ/IWM daily and last-five-session price moves, sample breadth, strongest/weakest sectors, up to two independently verified market headlines. One Alpaca daily batch with Yahoo fallback for missing benchmarks. | Actual benchmark/headline coverage. Sample breadth is not whole-market breadth. Returns exclude dividends. |
| Sector strength | Adds sector ETF plus daily/weekly percentage-point relative strength using a fixed eleven-sector mapping. Unknown sectors or invalid histories remain blank. | Fresh-data coverage and consistency with each stock's return basis. |
| Field guide | Saves every exact field title, its type and populated-row count beside each new research dataset. | This avoids guessing from column counts. Blank strings do not count as populated; zeros do. |

Budgets live in `config/research.json` under `research_runtime`. Per-request watchdogs, provider circuit breakers and historical snapshot rules remain in force. Longer waits are allowed for useful work; artificial log messages do not substitute for actual progress.

## GPT web and plugin strategy

A GPT-6 Luna agent using low reasoning completed a six-ticker source spot check: SHOO, GRC, NGVT, JOE, VIR and STGW. This is small research evidence, not an overall coverage ranking. [Source review](diagnostics/SOURCE_SUPPLEMENT_REVIEW_2026-10-16.md).

Issuer newsrooms and SEC filings provide the best audited foundation. The Fly and TipRanks surfaced relevant candidates, but direct historical archival use is not established or is explicitly restricted. Zacks is a lead for licensed consensus/earnings data; current broad unattended access and costs are unknown. Alpha Vantage news returned an access/quota error. No new subscriptions or credits were purchased. Bigdata is excluded because its one-time credits do not reset.

Implemented optional automated pilot:

1. Select at most five retained stocks missing news, plus one market query. Use Luna, low reasoning and low web-search context. Each request permits at most two hosted web-tool calls. This is a bounded cost trial, not a 500-stock model search.
2. Requires GitHub secret `OPENAI_API_KEY` with API quota. ChatGPT's installed plugins/subscription do not supply an Actions API key. Missing key produces an explicit status and no paid calls. Token/search usage is saved for pricing after a real trial; no invented per-500 cost estimate.
3. Save completed discovery responses and reuse them. Rotate unqueried missing stocks first on reruns; retain independently verified stories within the original four-day window. Account/access/quota failures stop further paid requests that run.
4. Accept only a URL actually cited by hosted web search; independently fetch the publisher page and verify issuer and original publication time. Reject undated, future, wrong-company, mismatched canonical and excluded-vendor pages. A model's claimed date is insufficient. Do not use Bigdata, TipRanks or The Fly as automatic archival inputs.
5. Keep suggested earnings/ratio/estimate/insider values in the evidence report only. They never overwrite numeric stock fields. Consensus definitions and transaction classification need deterministic validation, not model guesses.
6. Interactive plugin candidates may be supplied to the same verifier through `SCREENER_PLUGIN_NEWS_CANDIDATES`, a JSON file with `target_session` and `articles` (`ticker`, `url`; optional discovery details). Import is opt-in and bounded; independently verify the original permitted publisher, not restricted provider copies.

The web adapter uses OpenAI's Responses API, not a background ChatGPT conversation. Official references: [web search](https://developers.openai.com/api/docs/guides/tools-web-search), [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna). A configured key does not mean this pilot has already been live-tested.

## TradingView and Yahoo

TradingView returned 500 filtered rows in 0.224 seconds during one actual GitHub probe. That is promising initial-list evidence. The public scanner route has not demonstrated repeated unattended reliability; TradingView's [support page](https://www.tradingview.com/support/solutions/43000474413-i-need-access-to-your-api-in-order-to-get-data-or-indicator-values/) does not offer a public market-data API for this purpose. Access or format can change. Yahoo has more working evidence in this project, so remains the initial-list baseline, with no guarantee of permanent availability. A dated weekly manual list remains an acceptable backup.

## 72 versus 292 columns

Both October 15 files contain the same 500 selected stocks. A column is a field. `screener.csv` contains the fixed 72-field compatibility selection. `extended.csv` retains 292 columns, including extra measures, source URLs, dates, calculation bases, statuses and quality notes. This does not mean 292 distinct technical indicators or a second larger stock universe. New fields will increase that historical count. Use `extended.csv` for future prompt development; keep the smaller file for existing prompt compatibility.

Daily performance already exists as `Change` versus the previous close and `Change from Open`; no duplicate is needed. Accepted Quick Ratio, LT Debt/Equity and insider methods stay closed; source research must not reopen their definitions merely because a partial run is blank.

## Validation and next decision

Focused checks passed for real-session benchmark dates, missing histories, source verification, quota circuit breaking, cached web progress, row preservation, Gemini continuation after other failures, and the actual five-year research gate. The frozen strategy files remain unchanged. Full test result is recorded in `SCREENER_STATE.json` and the progress log when complete.

Next review priorities: verify population of already accepted four-hour/five-year/ratio/insider methods first; measure news visits and Gemini statuses; keep forward consensus fields lower priority unless a reliable dated estimate feed is available. Keep the next live comparison at 500. A 700-stock run adds 40% more work and could add usable rows, but does not itself improve per-stock completeness. Mike requested weak-field review before that run; do not silently launch it or enable scheduling.

## Actual GitHub validation result

Implementation commit `e0ece6345d85dfc5484c4de4f67b4db74a2add9a` passed all four triggered workflows. Research run [38873782889](https://github.com/thedukeryan/AI-Screener-/actions/runs/38873782889) passed **725 tests, 48 subtests and 8 frozen prompt files**; full live collection was skipped. Local fixture startup timing failures were corrected without changing production watchdogs.

Existing push verification also ran small live probes. The isolated public-news test visited all 30 names, found verified news for 1, left 0 unvisited, and marked all 30 source outcomes limited/failed. Its 100 HTTP attempts included 9 HTTP errors and 2 worker errors; missing news is not proof of no news. This was a different sample/cutoff, not the new 45-minute research run or GPT pilot. More time alone did not bind this small test; broader discovery still needs validation. SEC requests completed and a separate 60-stock TradingView field probe returned values, but its historical benchmark timing prevents claiming same-time accuracy.

See [machine-readable validation](diagnostics/RELIABILITY_VALIDATION_2026-10-16.json). GPT web and Gemini on the full research path still need their own live outcomes.
