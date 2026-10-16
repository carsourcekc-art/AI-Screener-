# Historical field decisions and missed suggestions — 2026-10-16

This audit preserves the earlier screener field decisions found in accessible project conversations, saved project files, and the current repository. Conversation search returns relevant prior messages, not a complete export of every past conversation; conclusions below are cross-checked against repository code, tests, saved output, and the field work queue where available.

## October 16 correction and implementation update

Further code inspection found that compact mode explicitly suppressed uncached five-year downloads even when research mode was enabled. The prior explanation that the October 15 stall alone explained empty high/low fields was incomplete. Research now enables those downloads, saves completed batches, and exposes explicit five-year aliases. Four-hour downloads are also batched and checkpointed; accepted formulas are unchanged. Gemini, a small verified web supplement and the market report are connected in code; none has a new 500-stock live coverage result yet. See [implementation checkpoint](RELIABILITY_AND_ENRICHMENT_2026-10-16.md).

## Decisions recovered

| Item | Decision and evidence | Current test status |
|---|---|---|
| Performance (4 Hours) | Calculate from completed intraday bars, comparing a completed endpoint with a price roughly four trading hours earlier. Require a valid same-session baseline; reject stale/invalid intervals. Later history briefly called this optional/unverified, but the final process was verified in the October 7 output. Commit `7850525152e8f3dd29e5f2b3b463c148e0e306e7` added completed-bar and early-close safeguards. | October 7: 281 valid, 7 baseline-too-old, 1 invalid endpoint. October 15’s partial run shows 0/500 because it stopped before that later collection stage; it does not show that the implementation was removed. |
| High/low range | The accepted replacement for “all-time” extremes is a rolling **five-year** high and low, split-adjusted, with dates/period/source metadata. Keep the old column names for compatibility and preserve “From All-Time High %” / “From All-Time Low %” as distance metrics. The period metadata must make clear that these are five-year values, not literal lifetime records. | Repository record says verified in the October 7 output. October 15’s partial run did not populate the fields. The phrase “5hr high low” in the earlier checkpoint was a typo for five-year, confirmed by the implementation record. |
| Daily performance | No new “daily performance” field is needed. `Change` already gives the daily move from prior close; `Change from Open` gives the move since the opening price. A prior validation reported daily performance matching 275/275, and the October 15 file has `Change` for 498/500. | Already present under current field names. |
| Other historical ideas | Earlier discussions proposed dollar volume, volume acceleration, VWAP, gap hold/fade, benchmark-relative strength, consecutive up/down days, high-volume context, earnings distance, and forward returns. Some were already implemented later; some remain optional candidates. | See below. |

## Already present in the saved 292-column extended file

The October 15 extended file already has these useful derived fields: `Dollar Volume`, `Average Dollar Volume (20D)`, `ATR %`, `Relative Strength vs QQQ (Day/Week/Month)`, `Volume vs 5D Average`, `Highest Volume 20D`, `Days to Earnings`, and 20-day, 50-day, and 52-week highs/lows. Their values are in the extended file even when they are absent from the 72-column screener CSV.

Maximum Drawdown (20D/63D/126D) is also present, but only 34–36 of 500 rows were populated in this particular partial run. Keep it as an optional research field; do not interpret its thin coverage as a market-wide conclusion.

## Remaining useful, low-cost candidates

1. **Distance from VWAP (%)** — useful for intraday position/context. The saved source-bar data may already contain VWAP, so first check whether it can be derived from retained bars without new provider requests. Require a same-session timestamp and preserve missing values when a valid VWAP is unavailable. Alpaca’s official bar schema includes VWAP and trade count: https://docs.alpaca.markets/us/reference/stockbars.
2. **Consecutive up/down sessions** — a simple calculation from the saved daily price history; useful context for continuation versus exhaustion. Use split-adjusted prices and keep it separate from a trade recommendation.
3. **Relative strength versus the stock’s sector ETF** — QQQ-relative day/week/month performance already exists. Sector-relative performance may add context, but should wait until there is a consistent sector-to-ETF mapping and a cheap single-run benchmark download.

Forward returns belong in the archived data/backtest labels, not as a current-day feature: calculate them only after the future sessions occur, to prevent look-ahead leakage. The existing archive and raw-price history are more valuable for this purpose than adding many indicators.

## Priority

- Restore/verify population of the already-working four-hour and five-year fields on the next completed run; do not redesign them based on this partial file.
- Do not add daily performance as a duplicate.
- Keep the already-derived extended fields available for future prompts and backtests.
- If adding one low-cost trader field after the next successful run, test VWAP distance from retained intraday bars first.
- Leave Trades and Institutional Transactions source work parked unless a strategy needs them or a broadly reliable source appears; the existing queue already records these decisions.

## Evidence in repository

- `docs/FIELD_WORK_QUEUE.md`: October 7 verification for four-hour performance and rolling five-year extremes; definitions for average dollar volume and ATR %; planned additions.
- `docs/RESEARCH_RUN_REVIEW_2026-10-15.md`: the 500-stock run was partial and stopped before later optional collection.
- `outputs/research/2026-10-15/38827008172/extended.csv`: 500-row extended output with the derived fields above.
- `outputs/research/2026-10-15/38827008172/screener.csv`: 72-column output; its empty later-stage fields reflect the partial run.
