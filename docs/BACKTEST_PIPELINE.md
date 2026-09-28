# GitHub Backtest and Strategy Plan

## Historical data found

I found the saved `ALPHA_PACK.zip` from an earlier Alpha Lab conversation.
Its manifest has 68 valid trading dates, April 2 through August 14, 2026:

- 48 discovery dates for building and comparing ideas;
- 10 validation dates for choosing among candidates;
- 10 blind dates for one final test after a candidate is locked.

The pack has separate files for these groups. It also contains a combined
all-dates file with outcomes. Do not put that combined file or blind outcomes
in the normal strategy-building path. Keep the blind results sealed until final
evaluation.

The archive is in saved files, not in the GitHub repository. The current GitHub
code still has only the live snapshot history it has collected.

## Goal

Use the existing historical dates to start testing now, while the live screener
keeps collecting new daily files. New GitHub files then become forward-test
dates. Historical work must never delay live picks.

## What the system does today

- The evening job collects one current screener and saves its dated CSV.
- The next run scores yesterday's picks against the next session and QQQ.
- A cache keeps up to 400 calendar days of price history for technical
  indicators. That cache is not a historical screener archive.
- There is no 12-week historical replay job in GitHub yet.

## Intended work split

1. **Live scan:** collect today's full screener and save picks.
2. **Light history:** process existing dated files in small, checkpointed
   groups. Use OHLCV and technical features saved for that date. Do not run the
   full live collector 12 times for each historical date.
3. **Extended history:** use only fields actually saved for that date. Run
   separately after the light pass; it must not delay live picks.
4. **Report:** keep current benchmarks, retired benchmarks, live upgrades, and
   strategy-building results separate. Missing data stays missing.

## What “light” and “extended” can mean

- **Light:** historical prices, volume, technical values, and next-session
  outcomes that exist in the dated files or can be verified from historical
  OHLC. Use the same entry/exit rules and QQQ comparison for every strategy.
- **Extended:** sector, industry, float, earnings, insider transactions,
  after-hours, four-hour performance, and dated news/digests. Use them only
  when they were captured for the date or come from a verified historical
  source.
- AI may summarize saved headlines and label catalysts after the screener has
  narrowed the candidate list. It cannot recreate missing historical values.

## Using the dates fairly

- Build ideas with the 48 discovery dates.
- Compare and refine candidates on the 10 validation dates.
- Keep the 10 blind dates out of prompts, model context, and routine reports.
  Use them once after one candidate is frozen. After that, they are no longer
  an untouched test; keep collecting new GitHub dates for forward testing.
- Split complete dates, never individual ticker rows from the same date.

The 68 dates are not “used up” when tested. Discovery dates can be reused for
research, but results on dates used to choose a strategy do not count as a fresh
independent test.

## Collection and reliability

Before enabling a scheduled historical workflow, verify that it:

- reads dated files and checks the date and required columns;
- handles a bounded batch and checkpoints each completed date;
- retries failures without repeating successful dates;
- writes research results separately from live-picks ledgers;
- labels partial results clearly and blocks full-strategy claims when key dates
  or fields are missing.

Run the live scan first. Process historical dates as a separate, resumable job
afterward. Reuse cached price history where possible. The 400-day live price
lookback is for indicators like 52-week highs; it does not replace the dated
screener files.
