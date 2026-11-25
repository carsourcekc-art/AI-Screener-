# Automated Screener

## Current status and how to continue — 2026-10-21

The latest saved combined run is `39392576802`, `COMPLETE_WITH_GAPS`: 500 rows,
79 accepted additions, 146 current-news rows, 429 earnings dates, 8
source-error fields and 146 missing digests. Its outputs were verified at
`ef34716e66703a20b5b2fd26f224fcbc76a9846e`; historical certification remains
incomplete (314 old observation times unknown). Daily schedules are paused.
News/history and reviewed-digest repairs are implemented and verified offline; no new live run is authorized.

Use [the entry prompt](docs/RUN_FULL_SCREENER.txt): “run my github screener”
starts one new collection only when state has no unfinished run or hold;
“continue” or “finish” resumes the saved run without recollecting stocks.
State, latest receipt and committed files override older status statements
below, which are retained as historical notes.

The reviewed ChatGPT digest fallback and new news buckets passed offline
validation (943 tests, 125 subtests); live execution remains unproved. New news uses News Title for 0–7 calendar days, then News 2w 8–14,
News 3w 15–21 and News 4w 22–28. Exact columns include `News 2w`, `News 2w
Date`, `News 2w Days Old`, and analogous 3w/4w columns. Each bucket keeps its
own headline, date and age; one genuine 28-day query may serve multiple buckets
by original publication date, without duplicate stories or fabricated calls.
Use the saved America/New_York cutoff and retain evidence URLs in history. The legacy schedule and strategy
descriptions below are historical and do not enable schedules or authorize a
run. Frozen prompts and config hashes remain unchanged.

## Start or resume the FULL run

Use [the complete starting prompt](docs/RUN_FULL_SCREENER.txt) and
[saved procedure](docs/FULL_RUN_PROCEDURE.md).
The required phases are GitHub sources/APIs, ChatGPT web/plugins, reviewed
missing-field imports, Gemini follow-up and final GitHub save/read-back.
The first workflow creates the work queue and marks the combined run incomplete.
The short completion workflow finishes the same run without repeating stock
collection. Final files, per-field counts and a completion receipt are saved.
All automatic schedules remain paused. The historical schedule description
below does not enable them. The first combined live validation is still pending.

## Historical collection goal and status — 2026-10-15

Read [the current goals and saving rules](docs/SCREENER_GOALS.md) first.
Replace Finviz; collect roughly 500 useful micro/small/some mid-cap records
daily; retain useful incomplete rows and all valuable fields already obtained;
support 1–7 day and 3–12 month research. Old filters used to shrink files are
not mandatory new requirements.

The actual GitHub test saved 500 selected stocks and all 2,574 basic records. It retained incomplete rows: 498 current prices, 459 technical rows and 28 headlines. One optional company-data request stalled; the saved file is correctly marked partial. See [actual run review](docs/RESEARCH_RUN_REVIEW_2026-10-15.md). The optional-request repair passed 712 GitHub tests, 48 subtests and all eight frozen prompts. The same path needs another completed-session run before daily scheduling.

The sections below describe the earlier combined strategy architecture and
must not be read as confirmation that its schedules are currently enabled.
See [current state](docs/SCREENER_STATE.json) and
[progress history](docs/SCREENER_PROGRESS.jsonl) for actual evidence.


Automated U.S. small/mid-cap aggressive-momentum system built from the frozen
Run List 620 Alpha and Mechanical Bull rules.

## What runs

- Evening snapshot after the completed session for next-session open entry.
- Morning snapshot near 9:55 a.m. Eastern for snapshot-price-to-close tracking.
- Frozen strategies: `V3R18-0213`, `V3R17-0313`, `V3R8-1073`.
- Mechanical Bull V6 tiers tracked separately: BUY, HOLD, MICRO, COMBINED.
- Frozen immutable picks, QQQ comparison, and incomplete-price protection.
- Separate evening and morning results. They are never blended silently.

## Automatic schedule

GitHub Actions runs two UTC alternatives for each Eastern-time schedule so DST
does not shift the actual run. The dispatcher exits unless the current Eastern
time is inside the correct window.

The evening collection starts in the first after-close window, around 4:30 p.m.
Central time. The 7:00 p.m. Central ChatGPT message only reports what GitHub has
already saved; it does not start the stock scan.

## Collection, retries, and backtests

- The first run downloads roughly 400 calendar days of prices to calculate
  200-day and 52-week indicators. Later runs reuse cached history and add new
  daily prices.
- Price downloads are split into batches and run with four workers by default.
  The batches are joined before strategies rank stocks, so each strategy still
  sees the complete stock list.
- If a scan fails, GitHub retries it once and saves the collector cache after
  the attempt. A retry in the same run can reuse completed cache files.
- Daily outcome scoring checks yesterday's picks against the next session and
  QQQ. It is not the planned 12-week backtest.
- The agreed backtest target is about 60 trading dates (12 weeks). Historical
  work was meant to be split by weekday, alongside the normal live run.
- That historical collection is not implemented or running yet. The current
  repository saves full dated snapshots going forward, but only has one live
  bootstrap snapshot; it cannot report a 12-week GitHub backtest today.
- Keep historical work out of the time-critical live scan. Reuse cached daily
  price history and save progress by date so a retry resumes instead of
  repeating the whole 12-week job. See `docs/BACKTEST_PIPELINE.md` for the
  staged plan and limits on historical fields.

## Manual commands

```bash
pip install -e .
python scripts/run_evening.py --force
python scripts/run_morning.py --force
python scripts/score_due.py
pytest
```

## Data rules

- Picks are saved before outcomes are available.
- A repeated identical run is a no-op; changed picks under the same run ID fail.
- Missing outcome prices remain incomplete and are never changed to zero.
- Genuine zero-pick strategy runs score `0.00%`.
- Evening return: next regular-session open to close.
- Morning return: saved snapshot price to the same session close.
- QQQ uses the matching entry method and session.
- Strategy tiers are never pooled merely because they share a prompt.

The large collector in `collectors/smcolab_extended.py` is the latest Run List
620 multi-source collector. The smaller package around it owns validation,
snapshot separation, frozen execution, ledgers, and scoring.
