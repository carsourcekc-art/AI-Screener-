# Automated Screener Conversation Setup

## Required full-run process — October 20, 2026

Use [RUN_FULL_SCREENER.txt](RUN_FULL_SCREENER.txt) to start or resume the
complete test. Read [FULL_RUN_PROCEDURE.md](FULL_RUN_PROCEDURE.md).
The required sequence is GitHub sources/APIs, ChatGPT web/plugins, reviewed
missing-field import, Gemini follow-up, and verified final files in GitHub.
A successful source workflow is only the first phase. Do not call it the
finished test or start another source run to finish the ChatGPT phase.
The saved queue covers all selected stocks; batches of 20 are checkpoints.
The completion workflow finishes the SAME run without repeating collection.
Current state and per-run completion receipts are authoritative over older
optional-handoff, source-only or pilot descriptions below.
Do not repeat old source/model pilots or reopen completed field reviews before
this full test unless a concrete new failure requires it.
Automatic schedules remain paused; setup changes do not authorize a run.

**Current hold:** Mike paused all automatic GitHub runs to conserve remaining Actions minutes. All source and completion workflows are manual-only. Read [pause and next steps](PAUSED_AND_NEXT_STEPS_2026-10-16.md) first. The required process uses ChatGPT web/plugins followed by verified GitHub updates; the earlier GPT API route was a misunderstanding.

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
| System Build | GPT-6 Sol High | Architecture, automation, fixes, and master status |
| Daily Evening Screener | GPT-6 Luna Medium | Evening picks and short run summary |
| Daily Morning Screener | GPT-6 Luna Medium | Morning picks and short run summary |
| Daily Performance | GPT-6 Sol Medium | Score completed runs and compare with QQQ |
| Alpha Lab | GPT-6 Sol High | Weekly challenger research; never edit production directly |
| Backtest Audit | GPT-6 Sol High | Leakage checks, holdbacks, and consistency metrics |
| Weekly System Review | GPT-6 Astra High | Review the complete system and propose prioritized improvements |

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
