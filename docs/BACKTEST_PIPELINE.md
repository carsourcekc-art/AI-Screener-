# GitHub 12-Week Backtest Plan

## Goal

Build a GitHub backtest over roughly 60 trading dates (12 weeks) while the live
screener continues to run each trading day. The historical work must not delay
the live picks.

## What the system does today

- The evening job collects one current screener and saves its dated CSV.
- The next run scores yesterday's picks against the next session and QQQ.
- A cache keeps up to 400 calendar days of price history for technical
  indicators. That cache is not a historical screener archive.
- There is no 12-week historical collection or replay job in GitHub yet.

## Intended work split

1. **Live scan:** collect and save today's complete screener, then publish its
   picks as soon as that run completes.
2. **Light history:** separately prepare historical weekday slices, with up to
   12 dates for that weekday. Reuse available OHLCV history; do not rerun the
   full current-data collector once for every past date. Save each completed
   date so failed work can resume.
3. **Extended history:** use only fields that were actually saved for that
   historical date. Run this slower pass separately and only after the light
   pass. It must not hold up live picks.
4. **Report:** keep the Finviz comparison, GitHub light results, and GitHub
   extended results labeled separately. A missing date or field stays marked
   missing; it is never filled with a current value.

## What “light” and “extended” can mean

- **Light:** historical prices, volume, and technical values that a market-data
  source can return for the exact date. Historical outcomes (next-session open
  and close, plus QQQ) can also be calculated from price history.
- **Extended:** sector and industry, float, earnings, insider transactions,
  after-hours, four-hour performance, and dated news/digests. These values are
  usable only when they were captured for that date or come from a source with
  a verifiable historical record.
- AI may summarize or label saved, dated headlines after the ticker list has
  been narrowed. AI cannot recreate missing historical news or turn current
  fundamentals into past values.

## Data needed before a valid 12-week replay

A historical date needs the actual ticker universe and the fields used by its
strategy. Recalculating old prices for today's ticker list is a useful price
study, but it is not an exact replay of the old screener universe. The current
repository does not contain the 60 historical screener files. Seed dates can
come from the user's dated Finviz/Colab CSV archive; GitHub snapshots then add
new dates as they are collected. Without a dated source for a field, that field
must be excluded from the relevant comparison or reported as missing.

## Start conditions for the historical workflow

Before enabling a scheduled backfill, verify that it:

- reads dated input files and checks their data date and required columns;
- processes a bounded weekday batch and checkpoints each date;
- retries failed dates without repeating successful ones;
- does not write into the live-picks ledgers or alter frozen prompts;
- labels a partial result as partial and blocks a full-strategy claim when
  required fields or dates are absent.

The current GitHub workflow does not meet these start conditions yet, so the
backfill must not be described as running. First priority remains completing a
reliable live scan; historical processing can run as a separate, resumable job
afterward.
