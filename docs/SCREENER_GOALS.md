# Screener goals and data-saving rules

Updated: 2026-10-15, America/Chicago.
Authority: Mike's instructions in this conversation, confirmed at 15:51 and expanded at 18:15 local time.

## Read this first

This is the current product description. It supersedes older requirements to reproduce the exact Finviz ticker list, enforce every old Finviz filter, or discard useful rows because fields are missing. Preserve earlier test reports as historical evidence.

These are agreed requirements. The research path has produced a real 500-stock GitHub dataset, retaining useful incomplete rows. See [actual run review](RESEARCH_RUN_REVIEW_2026-10-15.md) and [implementation decisions](SCREENER_DECISIONS_2026-10-15.md). The collector was partial after an optional request stalled. Check its repair and repeated-session reliability before claiming the daily system is proven.

## Purpose

Replace Finviz so Mike can cancel that subscription. Finviz API or another dependency on a Finviz subscription is not an acceptable solution.

Create daily data files useful for running existing prompts, building new strategies, and future backtests:
- Short term: 1–7 days.
- Long term: 3–12 months.
- Focus on micro, small and some mid-cap companies.
- Aim for roughly 500 tickers per daily file. This is a planning target, not a hard count that triggers failure or requires throwing away useful collected rows.
- Keep enough variety for momentum, rebound and longer-term ideas. Do not require every company to look bullish today.

Many original Finviz filters existed to make CSV files small enough for older free AI models. That file-size restriction no longer defines the product. Old market-cap, price, float, volume and performance cutoffs are historical settings to review, not newly locked requirements. Exact replacements remain to be selected and tested.

## Keep useful data already collected

- Save useful ticker records even when some fields are blank, including fields used by today's prompts.
- Save populated fields even if no current prompt uses them; future strategies may need them.
- Do not spend extra requests, credits or time chasing a few missing fields for a few tickers merely to make every row complete.
- Do not discard useful records that have already consumed collection resources.
- Example: if 600 useful tickers have been collected and 200 lack a few fields, retain the useful data for all 600. Do not reduce the saved dataset to 400 just for completeness.
- Keep useful basic rows returned by bulk sources even if only a smaller list receives more lookups. Record what was and was not collected.
- A particular prompt may skip a row when its required fields are unavailable. That must not delete the row from the saved data.
- Stocks excluded from a particular screen can still have research value; retain useful already-collected records with the reason for exclusion.
- Keep failed requests and invalid/duplicate records in the run report without presenting them as usable, complete stock records.
- Report blanks honestly. Missing values are not zeros, estimated facts or proof that no news exists.

The size of the collected dataset and the number a particular prompt can use are different measures. Record both rather than treating incomplete rows as failed collection.

## News and extra fields

News, insider information and other extra fields are a large bonus. Their absence alone must not remove an otherwise useful record or stop the entire run.

Prioritize relevant company news with original publication dates and sources. Recent news is not expected for every ticker. Earlier roughly one-third coverage was promising, not a required minimum or evidence of complete source coverage.

Retain existing bounded collection and cache improvements unless evidence shows a defect. Test new sources in small, recorded trials before expanding usage. Record requests, provider errors, known reset timing and prior usage; do not confuse a local request cap with the provider's account quota or a quoted credit value with a billed charge. Do not require unlimited attempts or paid top-ups to fill optional fields.

## Source plan

Preferred approach: obtain a useful starting list and basic fields in bulk, then use GitHub Actions and other sources to add data within measured time and request budgets.

- Test TradingView for automatic retrieval and research other automatic screener/data sources.
- A weekly manual CSV or ticker-list download is an acceptable backup. Daily data could then be refreshed for that list; companies added between list updates would wait until the next update.
- Manual weekly updates must be labeled with their source and list date.
- ChatGPT-installed plugins and manual web searches are not automatically available inside GitHub Actions. Establish a working automatic connection before claiming they power the daily run.
- The implemented source-options probe will measure TradingView, Nasdaq directory downloads and configured FMP access in GitHub. Yahoo remains the initial validation source; inspect the actual probe report before claiming another source works.

## Preserve records for honest backtests

Save the collection date/time, source and available field dates with each daily dataset. Preserve original publication dates for news. Keep older snapshots rather than rewriting them with newer company information.

Do not fill old snapshots with today's news, ownership, earnings or other facts that were unavailable then. Record each day's ticker list. Preserve past records when a company declines, leaves the current list or stops trading. A 3–12 month backtest cannot be claimed until the necessary historical records and later outcomes exist.

## What is proven and what remains

Latest verified live test: [GitHub run 38701607876](https://github.com/thedukeryan/AI-Screener-/actions/runs/38701607876), session 2026-10-14.

- Required code checks passed; the live test completed in 12m51s.
- Yahoo returned 2,573 basic rows; the test sampled 200 before price-history work.
- 199 had technical rows, 31 reached later lookups, and 22 reached the old final CSV.
- Nine of the 31 were excluded by final float/country checks. This reflects the old rules and is not the new retention standard.
- Yahoo recorded 480 requests, all HTTP 200, and zero rate-limit responses.
- Seven of 31 had headlines; six of the 22 exported rows had headlines. Source coverage was partial.
- Some extra fields remained blank. Populated does not by itself mean every value has been independently validated.
- This was a small test, not a proven automatic daily 500-ticker run. The production schedule remains paused.

Working collection, caching, request limits and completed field fixes should be preserved. Full partial-row retention, revised universe selection, automatic source alternatives and the approximately 500-ticker daily run still require implementation/testing.

## Next work

1. Review existing tests and preserve the working version and evidence.
2. Measure TradingView and other practical automatic starting-list sources; record results and limits.
3. Select a broader, useful universe near the target size without reimposing old file-size filters.
4. Implement saving useful partial rows and already-returned basic data; keep prompt-specific requirements separate from data retention.
5. Run a bounded real-data test, then a roughly 500-ticker test. Measure saved rows, field coverage, runtime, requests, failures and prior account usage.
6. Enable reliable daily collection after actual output has been checked. News or other optional-field gaps alone are not a reason to withhold useful saved results.

## Continuity

Future conversations must read this file before proposing changes. Also read:
- [Conversation setup](CONVERSATION_SETUP.md)
- [Current state](SCREENER_STATE.json)
- [Progress and test history](SCREENER_PROGRESS.jsonl)
- [Operation and recovery](COMPACT_OPERATION.md)

Record confirmed changes, rationale, suggestions, tests, run links, request usage and remaining issues in the repository. Distinguish agreed, implemented, tested and still-pending work. Do not report an idea or documentation change as a completed code change.
