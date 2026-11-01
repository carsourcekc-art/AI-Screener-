# Automated Screener Conversation Setup

## Sol implementation update

Sol reviewed and corrected the Luna reporting changes, fixed final Finviz
coverage and news digest handling, and added optional TradingView discovery.
Read [the Sol review and proposed manual comparison](SOL_BATCH_REVIEW_20261031.md).
Local checks passed. A new live screener run still needs Mike's explicit start.


## Current project pointer — November 1, 2026

The working screener is on `planning/api-improvements-20261029-oul8h6`. The
latest saved source validation is [run 41339682868](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/41339682868),
with its [pinned CSV download](https://github.com/carsourcekc-art/AI-Screener-/raw/a86b2a074304fb0d33b60dc1b8464ecaa78ba549/outputs/research/2026-10-30/41339682868/screener.csv).
It completed with 25 rows and partial optional-field coverage. See the
[fresh source validation report](FRESH_SOURCE_VALIDATION_2026-11-01.md), [the
source inventory](SOURCE_INVENTORY_2026-11-01.md), [the Luna and Sol
work plan](NEXT_BATCH_PLAN_2026-10-31.md), and [the saved future news summary
idea](FUTURE_NEWS_SUMMARY_IDEA_2026-10-31.md).

Luna's reporting and documentation work is now in the working branch. It has
not been checked by a new screener run. Groq and NVIDIA are not yet connected
to the production workflow. Automatic schedules stay off. Mike manually starts
each future data run; code work and documentation do not start one.

For a future explicitly authorized launch, give the user the actual source
Actions run link as soon as dispatch is confirmed. The request launcher now
also places the link in its Actions summary. After delivering the link, do not
continuously poll or reread logs; the user can monitor it and ask for a status
check. Do bounded checks only when requested or when needed to test a concrete
repair. Saved instructions cannot wake ChatGPT after the active session ends.
This supersedes older progress-update and monitoring cadence below.

The project has two data levels: a broad basic ticker snapshot, then extra
research for the selected tickers. The latest run saved 2,622 basic rows and
researched 25. The broad snapshot is filtered by the current discovery settings,
so it is not a list of every US-listed stock.

## New screener and original backup

Use `planning/api-improvements-20261029-oul8h6` for all new screener development and future authorized runs. This is the one working version. The original is saved at `backup/pre-api-main-20261029-oul8h6` (`bafe375b294ba1c9780820838095f4acae5ece50`); do not modify it or `main`.

Run the existing `research-screener.yml` workflow on the working branch. Its display name there is New Screener. Every launch, state lookup, completion and save must use the same working branch. Do not switch to the default branch while dispatching or publishing. GitHub's workflow list may retain the original display name from `main`; the workflow file and selected branch identify the new version.

The user approved the version setup repair and continued development. No live run is currently authorized and automatic schedules remain off. Read the working version section of AGENTS.md before the historical instructions below.

## Batch 1 execution policy — 2026-10-30

Batch 1 approval covers instruction/code work and offline checks only. It does not authorize a ticker run, API or Gemini calls, workflow dispatch, schedule changes, or resuming a prior run.

For a future run, require the user's explicit start request and a fresh request ID. Keep API collection, GPT missing-field research, and Gemini Daily Digest as separate choices; disabling GPT research must not disable Gemini. Before dispatch, inspect saved state and look for a matching or queued/running workflow. If dispatch delivery is uncertain, check for that exact run before considering a retry. Allow at most three launch attempts within five minutes; correct invalid arguments first, count capacity waits, and never repeat unsupported model controls unchanged.

Use the actually selected Luna model and report it honestly. A prompt or child agent cannot change the parent model. Never silently use Sol; if Luna control is unavailable, save state and report before starting dependent work. During an active session, send a very brief progress update about every 15 minutes plus completion or action-required blockers, while avoiding repeated polling. Exact update timing is not guaranteed. Prefer event-driven completion and keep machine checkpoints independent of model calls.

These rules override older cadence and automatic-model-fallback wording below. All schedules remain off.



## Current execution rule — 2026-10-27

The current authorization is code and documentation revisions only; do not
run the screener, call APIs, dispatch workflows or change schedules. For a
future authorized run, send user-facing updates no more than once every 30
minutes, plus immediate handoff, completion or action-required blocker updates.
Keep deterministic logs/checkpoints frequent. Wait for actual agent completion
events rather than polling. For Actions, use completion events when possible;
otherwise read status no more than once every 30 minutes and avoid repeated log
reads. Use available actual model controls: up to five Luna low research
workers and request Luna medium coordinator. Record actual models, worker IDs
and attempts; prompts cannot force absent controls. Research only unresolved
fields, source data first; batch evidence with at most 300 words of article
text, preserving title, URL and original date. Never auto-resume an ended run;
resume requires an explicit run ID. Pending is never NOT_FOUND or complete.
Frozen strategy prompts, definitions and history remain unchanged.

## Shared notes used across chats — 2026-10-23

Read docs/shared/START_HERE.md first. Use docs/shared/catalog.csv to find the one dated note you need; do not load every note. After a meaningful test, source check, decision, or handoff, save a dated note in its category and update the catalog. Record the conversation title/date, model, status, evidence path, and next step. This record is documentation and does not authorize a live run, schedule change, or screener change.


## Current status and entry flow — 2026-10-21

Saved run `39392576802` is `COMPLETE_WITH_GAPS`: 500 rows, 79 additions, 146
current-news rows, 429 earnings dates, 8 source errors and 146 missing digests.
Files were verified at `ef34716e66703a20b5b2fd26f224fcbc76a9846e`; historical
certification is incomplete (314 observation times unknown). Daily schedules
are paused. Repairs are implemented and verified offline; no new live run is
authorized. State, latest receipt and committed outputs override older dated
notes below, which remain historical.

Use `RUN_FULL_SCREENER.txt`: “run my github screener” authorizes one new
collection only when state has no unfinished run or hold. “Continue” or
“finish” resumes the saved run at its next incomplete step only when the exact
run ID is provided; it never repeats stock collection or auto-resumes an ended
run. Do not ask the user to repeat authorization already given.

New news uses the saved America/New_York cutoff: News Title, News Date (MM/DD/YY)
and News Days Old (Nd) cover 0–7 days; News 2w/3w/4w cover 8–14, 15–21 and
22–28 days. Each has a separate headline, matching Date and Days Old columns
(e.g. News 2w Date, News 2w Days Old); dates are MM/DD/YY, ages Nd. A genuine
28-day query can serve several buckets, with findings classified by original
date and no duplicated stories or fabricated calls. Evidence URLs stay in
history. Old four-day contracts are unchanged.

Actions run 39484731640 failed before its first step. The signed-in UI reported
recent failed account payments or a spending limit; which is the cause is not
established. Do not repeat an identical launch while unchanged or alter
billing/payment settings automatically. Local finish/import plus connector
saving works when inputs are present. A future Actions source run requires
account resolution; offline tests do not establish live readiness.

The digest interface now supports `--digest-provider auto|gemini|chatgpt|skip`,
`--digest-evidence PATH`, and `--digest-template PATH`. The template option
prepares a run-bound input offline only. `auto` prefers reviewed ChatGPT
evidence, then Gemini if available, else records ChatGPT evidence needed. These
capabilities passed offline validation; see NEWS_HISTORY_AND_FINISH_REPAIR_2026-10-21.md.
Live provider/Actions and unattended execution remain unproved.

## Required full-run process — October 20, 2026 (historical procedure)

Use [RUN_FULL_SCREENER.txt](RUN_FULL_SCREENER.txt) to start or resume the
complete test. Read [FULL_RUN_PROCEDURE.md](FULL_RUN_PROCEDURE.md).
The required sequence is GitHub sources/APIs, ChatGPT web/plugins, reviewed
missing-field import, Gemini follow-up, and verified final files in GitHub.
A successful source workflow is only the first phase. Do not call it the
finished test or start another source run to finish the ChatGPT phase.
The saved queue covers all selected stocks; batches of 20 are checkpoints.
The completion workflow finishes the same explicitly identified active run without repeating collection.
Current state and per-run completion receipts are authoritative over older
optional-handoff, source-only or pilot descriptions below.
Do not repeat old source/model pilots or reopen completed field reviews before
this full test unless a concrete new failure requires it.
Automatic schedules remain paused; setup changes do not authorize a run.

**Historical hold note:** Automatic GitHub runs were paused to conserve Actions minutes. Current schedule status is governed by the state above. The process uses ChatGPT web/plugins followed by verified GitHub updates; the earlier GPT API route was a misunderstanding.

## Current screener goal — read first

Read [SCREENER_GOALS.md](SCREENER_GOALS.md) before changing collection or filters.
Mike updated the goal on 2026-10-15: replace Finviz, aim for roughly 500 useful
micro/small/some mid-cap ticker records daily, retain useful incomplete data,
and support 1–7 day and 3–12 month research. Old Finviz file-size filters and
complete-row-only assumptions are superseded. Finviz paid access is excluded.
The actual GitHub test saved 500 selected stocks and all 2,574 basic records. It retained incomplete rows: 498 current prices, 459 technical rows and 28 headlines. One optional company-data request stalled; the saved file is correctly marked partial. See [actual run review](RESEARCH_RUN_REVIEW_2026-10-15.md). The optional-request repair passed 712 GitHub tests, 48 subtests and all eight frozen prompts. The same path needs another completed-session run before daily scheduling.

Read SCREENER_STATE.json and the latest SCREENER_PROGRESS.jsonl entries for
actual results. Keep historical test failures as history, not current blockers.

October 16 continuation: read [reliability and enrichment checkpoint](RELIABILITY_AND_ENRICHMENT_2026-10-16.md).
Mike accepts roughly 1–2 hours for reliability. Research news now has 90 minutes,
Gemini is connected to the 500-stock path, five-year downloads are enabled in
research, and four-hour requests are batched. A short market report is implemented, pending live coverage measurements.
The October17 matched20 ChatGPT test is saved in CHATGPT_SUPPLEMENT_TEST_2026-10-17.md.
ChatGPT handoff/import is implemented and the mistaken automatic GPT API is disabled.
Bigdata is excluded. Complete weak-field review before the next full live run;
do not restore scheduling yet. Use extended.csv for full data; the 72-column
file is a compatibility subset of the same stocks.


All conversations stay inside the same ChatGPT project and use this repository
as the durable source of truth. Production strategies remain frozen until a
challenger passes backtest, holdback, and forward-validation gates.

| Conversation | Recommended model | Role |
|---|---|---|
| System Build | Luna Medium requested | Coordination and status; use the actual available model and report it |
| Daily Evening Screener | GPT-6 Luna Medium | Evening picks and short run summary |
| Daily Morning Screener | GPT-6 Luna Medium | Morning picks and short run summary |
| Daily Performance | Actual available model | Score completed runs and compare with QQQ |
| Alpha Lab | Actual available model | Weekly challenger research; never edit production directly |
| Backtest Audit | Actual available model | Leakage checks, holdbacks, and consistency metrics |
| Weekly System Review | Actual available model | Review the complete system and propose prioritized improvements |

## Automation ownership

- GitHub Actions collects data, freezes picks, scores results, and stores ledgers.
- The full-run ChatGPT phase researches missing fields and saves reviewed
  supplements; routine pick-reporting tasks summarize saved completed outputs.
- Weekly research may create challengers in separate research outputs.
- Only an audited promotion changes the frozen production strategy list.
- Brokerage execution remains approval-only until explicitly enabled after
  sufficient forward validation.

## Shared operating rules

- Evening and morning snapshots remain separate.
- Never use outcome data when selecting picks.
- Never insert current float, news, earnings, insider, or extended-hours data
  into an older date.
- Keep Finviz and GitHub source results separate during the transition.
- Report missing fields and failed runs instead of silently filling values.


