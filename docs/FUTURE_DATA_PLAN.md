# Future screener data plan — proposed, October 7, 2026 (Chicago)

Status: read-only design recommendations. No collector, strategy, schema, filters, schedules or snapshot data were changed for this review. Current active-strategy and upstream dependencies were checked; this is not a guarantee about unspecified future prompts. The newly mentioned Finviz attachment was not available: latest CSV uploads found remain the previously supplied October 2/5 files. A new comparable export is still needed for the pending accuracy comparison.

## Recommendation

Maintain a broad, dated research archive and derive a compact daily strategy view from it. Stop making difficult optional fields a condition of launching the current strategies. Preserve existing working values and raw evidence rather than deleting potential research inputs. Future eligibility changes cannot recover tickers or news never captured in older files.

## Current production dependencies

Active production strategies are V3R18-0213, V3R17-0313, V3R8-1073 and Mechanical Bull V6 BUY, with frozen component prompts. Inspect src/screener/strategies/active.py, alpha_components.py, mechanical_bull.py, canonical.py and schema.py before changing headers.

Keep core identity (Ticker, Company, Sector, Industry), price/volume/liquidity, market cap and float shares, Week/Month/Quarter/4 Hours returns, 52-Week High, Gap, Sales, Earnings Date, News Title and Daily Digest, After-Hours Change/Volume, and date metadata. Average True Range is required by schema and remains valuable for risk/future research even though the current selectors do not read it.

Insider Transactions is a direct V3R18 rank input, mapped from Insider Transactions % Est when its native column is absent. All-missing values can cause that strategy to produce no picks. It cannot be discarded as an optional difficult field without separately redesigning/revalidating that strategy. Source-definition equivalence must be verified; an arbitrary substitute is not a fix.

Shares Outstanding is not a direct selector input, but it supports the existing Market Cap fallback and Float % calculation/guard. Do not remove it merely because selectors don't read it. News dates/URLs/evidence/status and share/source metadata support data integrity even when not scored directly.

## Optional fields and repair priorities

| Group | Recommendation |
|---|---|
| Trades | Hide from compact daily view and stop treating a free dependable trade count as a launch blocker. Retain blank/status in archive if needed for compatibility. Price, volume, average volume and Dollar Volume are more practical existing liquidity inputs for current workflows. |
| Institutional Transactions % Est | Park accuracy/aggregation work; not consumed by current selectors. Keep available dated source evidence for future research rather than extending ticker-specific exceptions. |
| Latest insider name/relation and detailed buy/sell share/value breakdowns | Optional daily view; preserve source records when available. This does not remove required Insider Transactions or its estimator dependency. |
| Quick Ratio, Total Debt/Equity, LT Debt/Equity, ownership percentages, Float % | Optional current selection inputs: preserve values/conflicts and park perfection work instead of blocking launch. They may matter to future fundamental/risk research. Float % consistency must not be confused with validated share classes. |
| Already working EPS/margin/valuation/Beta/longer-performance values | Keep in archive: deleting inexpensive existing values yields little collection savings and sacrifices research options. A compact view may omit them. |
| Dates, source/period/status fields and raw evidence | Retain in archive and automated audits. They distinguish unavailable values, stale data and values actually known at the decision time. |

No destructive column deletion is recommended in this review. A narrower exported view is separate from the full schema/archive; unchanged production validators and strategies must continue receiving their required headers.

## Future-useful data

Already collected: Dollar Volume, Relative Strength vs QQQ (Day/Week/Month), Average True Range, Volatility (Week/Month), moving averages, 52-week ranges and Days to Earnings. Preserve and test these rather than adding duplicate indicators.

Prioritized proposed additions, when justified by source availability:

1. Effective collection profile + filter/strategy version, data/schema version, exact capture time, session date, source/retrieval/effective/filing dates and missing-value statuses. Declared source dates may remain unknown; never invent them.
2. Broad daily OHLCV with explicit adjusted/unadjusted price basis, dividends/splits and ticker/security identifiers/history. Preserve delisted/renamed securities and report missing outcomes rather than dropping failed names.
3. Benchmark and sector context: QQQ already exists; optional SPY/IWM returns and sector strength/breadth computed on a declared fixed universe. These are challenger inputs, not an unvalidated production change.
4. Convenient derived features: average Dollar Volume (20D), ATR as percent of Price, 20/60-session returns and drawdown. Most can be derived from archived prices, so data preservation matters more than adding every computed column today.
5. Four-hour endpoint/baseline prices alongside existing timestamps for reproducible audits. More granular intraday history is optional and costs more storage/collection.
6. Dated headline records and digest model/prompt/version/status; optional source-backed catalyst type (earnings, contract, regulatory event, financing, etc.) and event date. Keep supporting evidence; do not invent catalyst labels or summarize facts not in the captured headlines.
7. Share-count/float source, effective date and economic share-class basis where available, to support later general reconciliation rather than per-ticker value fixes.

## Universe expansion and easy settings

Current config/system.json describes settings but the collector does not consume it: thresholds remain constants in collectors/smcolab_extended.py. The collector also requires positive monthly performance, absent from config. Workflow enables a Yahoo prefilter with a 7-day universe cache; profile changes need cache invalidation and source/config versioning. Merely editing system.json does not safely change collection.

First wire one validated/versioned effective settings profile into every prefilter/final filter and cache key. Save that profile and exclusion reasons with each dated dataset. Parameters should cover exchanges, security/country types, cap/price/float bounds, volume/liquidity/RVOL, performance filters and explicit missing-data policies.

Use separate profiles: broad research capture spanning desired micro-/small-/mid-cap ranges, and the current frozen strategy view. For the research capture, relax or move RVOL and positive Month / Week cutoffs into later strategy-specific screening; otherwise weak, quiet or falling stocks cannot be studied later. Float ceilings and cap/price boundaries also constrain future universes. Set broader thresholds only after a bounded row-count/runtime/source-coverage check; this review does not select or apply new numerical thresholds.

Changing the active input universe changes percentiles, sector ranks and picks even when formulas are unchanged. Compare expanded challengers separately; preserve original current-view inputs/picks until testing supports a change. Larger files can be processed with code; model sophistication alone is not a reason to assume more rows improve results.

## Backtest archive requirements

Existing full.csv files are saved after universe/performance filtering; they are not an all-eligible-stock archive. The rolling 320-bar cache is not a durable dated research dataset. Current scorer captures next-session results, not multi-week/month outcomes.

- Save the broad eligible/security list and cheap daily price/volume inputs before strategy-specific filters. Store separate immutable strategy-view exports and picks.
- Keep fundamentals/news as actually captured/available at the time, with publication and retrieval timestamps. Today's financials/float/news must not be inserted into earlier snapshots. If only selected stocks receive news enrichment, later strategies selecting other stocks will lack that historical news; explicitly record this coverage limit.
- Preserve raw available sources separately from summary views. Full-universe AI summaries are unnecessary: produce summaries for the daily shortlist while keeping available dated headlines for broader research when practical.
- Keep entry/outcome data in separate tables. Record horizon, calendar-vs-trading-day convention, next-session entry rule, benchmark return, interim path, costs assumptions, missing/delisting status, and pending/mature labels. Future 7–90-day returns cannot be known now; compute from the continuing daily price archive when the horizon matures.
- Split development/validation/holdback by dates and prevent overlapping long-horizon outcomes from leaking into training. Do not reuse blind future outcomes when selecting prompts.
- Use compressed durable storage for a growing broad archive; keep code, configuration, checkpoints and manageable reports in GitHub. Backups must preserve the datasets, not just narrative status.

## Suggested next build batch, if approved

1. Wire effective settings and invalidate stale universe caches when they change.
2. Add broad pre-filter daily archive and security/exclusion metadata.
3. Keep current strategy views/percentile populations unchanged.
4. Add dated field/source metadata and raw headline preservation where available.
5. Add separate multi-horizon outcome tracking and basic archive-completeness checks.

Remaining insider-transaction input and the next live large-news-batch verification stay tracked independently. Do not delay these on optional financial-field perfection.
