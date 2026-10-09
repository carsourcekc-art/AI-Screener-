# Batch 18: Daily Trades field decision (October 9, 2026)

## Decision

Close daily **Trades** as low value for current strategies and remove it from the active implementation queue. Leave the output blank until a strategy explicitly needs a defined trade-count measure. Keep the field and existing strategy semantics available for future use. This is a backlog decision only; no collector, prompts, configuration, production files, or shared documents were changed.

## Why

The exact frozen-prompt scan (`rg -n -i 'Trades|trade count|transactions|ownership|insider|headline|average dollar|volume|rvol|ATR' archive_batch/prompts`) found no use of daily Trades in the four active strategies. V3R18-0213 uses the distinct **Insider Transactions** feature; it must not be mistaken for daily market trade count. The other prompts use raw volume, average volume, relative volume, average dollar volume, price movement, and ATR/volatility. Current configuration also filters on average volume and relative volume. The recently implemented Average Dollar Volume (20D) and ATR % add liquidity and volatility context without introducing another provider field. A daily transaction count has no demonstrated ranking, veto, or display role in the frozen prompts.

The previous Alpaca proposal remains rejected. New official-source evidence now establishes technical feasibility elsewhere: Massive documents `n` on stock aggregate bars as the number of transactions in the aggregate window; its grouped daily endpoint covers all US tickers that traded that day. Massive says its US stock data comes from SIPs and other venues, and its current Stocks Basic plan is $0/month with 100% market coverage and end-of-day data. Thus a free source appears to meet the price and broad-coverage gate. But the count is optional, and Massive constructs aggregates from qualifying trades with sale-condition rules. It is therefore an eligible aggregate transaction count, not necessarily every tape print or a count proven equivalent to any vendor's “Trades” field. That limitation and the absence of prompt demand make implementation unjustified now.

## Evidence checked

- Frozen prompt manifest: `archive_batch/config/frozen_prompt_manifest.json`; prompts under `archive_batch/prompts/`.
- Current strategy config: `archive_batch/config/system.json` lists V3R18-0213, V3R17-0313, V3R8-1073, and MECHANICAL_BULL_V6_BUY as active primary strategies.
- Existing backlog note: `archive_batch/docs/FIELD_WORK_QUEUE.md` lists Average Dollar Volume (20D), ATR %, and Trades.
- [Massive stock custom bars documentation](https://massive.com/docs/rest/stocks/aggregates/custom-bars) defines optional `n` as the number of transactions in the aggregate window.
- [Massive grouped daily market summary documentation](https://massive.com/docs/rest/stocks/aggregates/daily-market-summary) exposes the same count on daily aggregates.
- [Massive aggregate FAQ](https://massive.com/knowledge-base/categories/aggregates) explains bars are built from eligible trades under sale-condition rules.
- [Massive market coverage and pricing](https://massive.com/stocks) states US coverage through SIPs and other venues; Stocks Basic is $0/month, with 100% market coverage and end-of-day data.

## Reopen only if

A frozen strategy or another approved consumer names a specific use for daily transaction count, and a bounded validation confirms the selected source's count definition, presence, and coverage on the actual target universe. Until then, keep Trades blank and excluded from the active backlog; do not change frozen prompts or strategy behavior.
