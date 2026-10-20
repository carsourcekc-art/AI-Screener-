# Screener goals and data-saving rules

## October 20 required full-run clarification

One complete run includes GitHub source/API collection, followed by required
ChatGPT web/plugin research of remaining news and important fields, reviewed
imports, Gemini follow-up on new news, and final GitHub save/read-back.
Use docs/RUN_FULL_SCREENER.txt and docs/FULL_RUN_PROCEDURE.md across
conversations. The GitHub source workflow alone does not test the full process.
No source run or daily schedule is started by saving these changes.
Current research settings are 90 minutes for news, 120 for the collector,
NewsData cap 100 with 30.1-second pacing and Alpaca cap 16.
Older limits and optional-handoff wording below are historical.

Updated: 2026-10-20, UTC.
Authority: Mike's confirmed goal and subsequent reliability/source instructions in this conversation.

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
- Actual source trials returned 500 TradingView scanner rows quickly and working Nasdaq listing files; this proves one-time access, not repeat daily reliability. Yahoo's filtered query remains the working baseline. See docs/diagnostics/SOURCE_OPTIONS_2026-10-15.json.

## Preserve records for honest backtests

Save the collection date/time, source and available field dates with each daily dataset. Preserve original publication dates for news. Keep older snapshots rather than rewriting them with newer company information.

Do not fill old snapshots with today's news, ownership, earnings or other facts that were unavailable then. Record each day's ticker list. Preserve past records when a company declines, leaves the current list or stops trading. A 3–12 month backtest cannot be claimed until the necessary historical records and later outcomes exist.

## What is proven and what remains

Latest saved 500-stock live test: [run 38827008172](https://github.com/thedukeryan/AI-Screener-/actions/runs/38827008172), session 2026-10-15. It retained all 500 selected stocks plus 2,574 basic records: 498 prices, 459 technical rows and 28 headlines. Collector completion was partial. The 480 Yahoo requests with zero rate limits belonged to the older 200-stock run 38701607876, not this 500-stock run.

## Reliability and source decisions — October 16

- Results and stability matter more than speed; roughly 1–2 hours, delays and divided work are acceptable. Keep individual request watchdogs and save completed batches.
- Research news has a 90-minute local allowance, 0.5-second public-request spacing, and resumable cursor/checkpoints. The collector has 120 minutes plus a separate 15-minute extras allowance. These local limits do not enlarge provider account quotas.
- Current keyed-provider caps are NewsData 100 / Alpaca news 16, with NewsData paced at 30.1 seconds. Save requests/errors and label remaining account credits unknown.
- Exclude Bigdata completely from new source work because its credits do not reset. Do not reopen billing investigations or consume its credits.
- Gemini Daily Digest is now connected to the 500-stock research path, summarizing already saved dated headlines. A configured valid key and a live run are required to establish current success.
- ChatGPT in this conversation researches the saved missing-fields list and writes reviewed supplements back into GitHub. Automatic GPT API searches are disabled by default and the research workflow no longer passes OPENAI_API_KEY. The matched20 test supports Luna low as the initial discovery option with selective verification/escalation; other numerical fields remain candidates until their definitions/dates are validated. See CHATGPT_SUPPLEMENT_TEST_2026-10-17.md.
- Plugins were spot-checked for discovery. No installed plugin has been promoted to a bulk historical feed. TipRanks archive restrictions and unconfirmed The Fly storage rights rule out direct archival imports by default.
- Add a short daily/last-five-sessions market report, sector comparisons and an exact field guide. Preserve the 72-column compatibility export and use extended.csv for the full research dataset.
- Five-year history had been disabled by the compact-mode branch even in research mode. This is corrected; the four-hour calculation is retained and intraday requests are now batched/checkpointed. New coverage is still unmeasured.

## Next work

1. Finish code checks and save implementation, definitions and source-review evidence in GitHub.
2. Review weak fields before launching another full live run. Keep the next comparison at 500; 700 is a later scale test.
3. Run the actual GitHub workflow when that review is complete; measure coverage, source outcomes, runtime and API usage. Keep useful partial data.
4. Validate repeated completed sessions before restoring automatic daily scheduling. Optional missing news alone must not discard results.

See [current implementation checkpoint](RELIABILITY_AND_ENRICHMENT_2026-10-16.md) for settings, limitations and the small test plan.

## Continuity

Future conversations must read this file before proposing changes. Also read:
- [Conversation setup](CONVERSATION_SETUP.md)
- [Current state](SCREENER_STATE.json)
- [Progress and test history](SCREENER_PROGRESS.jsonl)
- [Operation and recovery](COMPACT_OPERATION.md)

Record confirmed changes, rationale, suggestions, tests, run links, request usage and remaining issues in the repository. Distinguish agreed, implemented, tested and still-pending work. Do not report an idea or documentation change as a completed code change.

## October 17 verified supplement

The 20-stock comparison and second-pass trials are complete. A new copy of the historical500file retains all rows, adds9 verified news records and4 confirmed earnings-event dates. Original file unchanged; news28→37 and earnings231→235 are supplement counts, not a new live run. Date-only evidence is labeled without invented clocks. New Gemini summaries remain pending. All12 workflows stay manual-only; next is one deliberate500stock live validation. Read [trial and next step](CHATGPT_SUPPLEMENT_TEST_2026-10-17.md).
