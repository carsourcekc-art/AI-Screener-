## Current source-quality and execution update

## Current status and next action — 2026-10-21

Run `39392576802` is `COMPLETE_WITH_GAPS`: 500 rows, 79 accepted additions,
146 current-news rows, 429 earnings dates, 8 source-error fields and 146
missing digests. Files were verified at commit
`ef34716e66703a20b5b2fd26f224fcbc76a9846e`; historical certification is
incomplete (314 observation times unknown). Daily schedules are paused. Current
repairs are implemented and verified offline; no new live run is authorized. Use the saved
queue and receipt to decide what remains; `continue`/`finish` never repeats
stock collection. The state, latest receipt and committed outputs override
older dated status claims below, which are historical context.

For new runs, use the America/New_York cutoff and calendar-day buckets:
News Title and News Date (MM/DD/YY) and News Days Old (Nd) for 0–7 days;
News 2w, News 3w and News 4w for 8–14, 15–21 and 22–28 days, each with matching
Date and Days Old columns. One genuine 28-day query may feed multiple buckets;
classify by original publication date without duplicating stories or inventing
calls. Keep source URLs in history. Do not change old saved four-day contracts.

Actions run 39484731640 failed before its first step. The signed-in UI reported
recent failed account payments or a spending limit; which applies is unknown.
Do not repeat identical launches while unchanged or alter billing/payment
settings automatically. Local finish/import and save through the working file
connector remain available when saved inputs are present. Future 500-row
Actions collection requires account resolution; offline checks are not live
readiness.

Digest options are `--digest-provider auto|gemini|chatgpt|skip`,
`--digest-evidence PATH`, and `--digest-template PATH`. The template command
prepares a run-bound artifact offline only. `auto` prefers reviewed ChatGPT
evidence, then Gemini when available, otherwise records ChatGPT evidence needed.
News/history, reviewed digests and finish selection passed 941 offline tests and
125 subtests; eight frozen strategy prompts are unchanged. The current
implementation report is NEWS_HISTORY_AND_FINISH_REPAIR_2026-10-21.md.
Live provider/Actions/unattended execution remains unproved.

Read RESEARCH_SOURCE_QUALITY.md. Its actual-receipt, broad-search, source-breaker and local-completion rules supersede older execution-unavailable and issuer-only interpretations below. New default contracts require policy2; existing legacy runs retain explicit uncertainty. Workers receive20-ticker chunks and the coordinator automatically continues their saved assignments.

# Required combined screener run

## Current parallel continuation update — 2026-10-20

Read PARALLEL_RESEARCH_PROCEDURE.md and SCREENER_RECOVERY.md first for current
agent roles and job-launch routes. This update supersedes older single-worker,
manual-dispatch and parent-model-only wording below. Explicit Luna low worker
agents may do bulk research while a stronger parent coordinates. Use five
isolated assignments, checkpoint <=20 tickers per worker, coordinator-only
shared writes, an independent repair role and a bounded repair retry pass.
The completion request workflow saves outputs, fetches the committed files and
writes its receipt without requiring a user button click when execution works.
The latest real synthetic job failed before code execution; implementation is
saved, runtime validation pending. Do not claim unattended readiness yet.
All original dates, baseline hashes, units and source retention rules apply.
Financial as_of/consensus_as_of may retain date-only precision: compare the full
New York calendar-day bound conservatively; do not fabricate a clock time.
Audit/retry markers keep affected work pending while partial CSVs still save.
Use a real observed time; an unknown historical check time stays unknown, with
the old claim preserved in history. No terminal count can erase audit gaps.


Updated 2026-10-20. This is the current operating procedure for a full test or
manual real run. It supersedes older language treating the ChatGPT supplement
as an optional afterthought. Start/resume with [RUN_FULL_SCREENER.txt](RUN_FULL_SCREENER.txt).

## What one run means

1. Research Screener Validation collects the roughly 500 selected stocks using
   the real GitHub sources/APIs and preserves all useful returned basic records.
2. This ChatGPT conversation researches the remaining news and important fields
   using previously tested websites and eligible connected plugins.
3. The finish step imports verified findings, fills eligible missing digests
   with reviewed ChatGPT evidence or available Gemini, and saves both combined
   files. It includes eligible original source news, not only new imports.
4. ChatGPT fetches the committed files, checks their hashes and saves the final
   receipt. Only then is the combined run complete.

There are two manual Actions workflows but ONE logical run and ONE stock
collection. The finishing job does not repeat the expensive source run.
The source collection step allows 145 minutes and its job 160, so the 120-minute
collector plus 15-minute extras stage, discovery and saving fit their outer limits.
GitHub cannot execute this conversation's installed tools by itself. The saved
prompt coordinates both environments. It is not an unattended daily plugin
service. Reading/preparing this procedure never authorizes launching a run.
An interrupted conversation resumes from the saved queue and log.

## Saved state and completion

The source runner now creates, before its output manifest:

- full_run_status.json: AWAITING_CHATGPT_RESEARCH, complete=false.
- chatgpt_work_queue.json: every missing priority field across all selected
  tickers. Batch size 20 is a checkpoint size, with no five/twenty-stock pilot cap.
- chatgpt_evidence_template.json: exact cutoff, legacy four-day window and both
  source file hashes. Preserve this contract for its saved run. New runs use the
  bucket rules above after the importer/schema migration is validated. The older
  extras-stage handoff can be stale; the final queue after all source work is
  the authority.

Save cumulative evidence, research attempts and actual plugin usage under
outputs/research/SESSION/RUN_ID/chatgpt/. Keep active_run, workflow IDs, next
batch and file paths in docs/SCREENER_STATE.json. Update after each batch, not
only at the end. A source workflow's success means source collection finished,
not that the ChatGPT stage happened.

The finishing workflow saves reviewed-NNN/full_run_status.json as READY_TO_SAVE
or PARTIAL_CHATGPT_RESEARCH. It cannot assert remote publication itself.
After fetching all files at their saved commit and verifying manifest.json,
save the completion receipt at outputs/research/full_runs/RUN_ID.json.
COMPLETE_WITH_GAPS means every required research item was attempted, an actual
plugin call was tested, and the reviewed outputs were saved/verified. It does
not mean every field is filled, news coverage is exhaustive, or accuracy/live
reliability has been established by a single run.

## Sources, priorities and budget

Use the tested October 17 matched-20 method and the October 16 source review.
Issuer IR/newsrooms, SEC and original issuer wire releases are the preferred
verification sources. Original reporting is eligible with verified dates.
Yahoo/Zacks/MarketBeat/Simply Wall St and broad web search are discovery leads.
The Fly and Zacks plugins were useful bounded discovery routes; log actual
tool name, calls, success/error and useful additions during the full test.
Do not claim a plugin was tested from reading its documentation alone.
Trace restricted results to public originals before storing facts.
Bigdata is excluded; TipRanks/restricted content is not imported.
An unavailable plugin must be recorded, with web fallback; zero actual plugin
calls leaves the plugin test incomplete rather than silently passing it.

Priorities: News Title, Earnings Date, then opportunistic Revenue Surprise %,
EPS Growth This Year and LT Debt/Equity in the same opened sources.
The short export calls Revenue Surprise % simply Revenue Surprise.
Do not chase every empty auxiliary column. Keep other useful sourced findings
in a candidate ledger until their definitions and dates are validated.
Do not resurrect low-value Trades work or fill incompatible insider/institutional
transaction fields using a different definition. Existing SEC history and
accepted sampled estimates retain their documented limitations.

Use a cheap available model for routine discovery, stronger verification only
for worthwhile unresolved leads. Log the model that actually ran. No automatic
OpenAI API search is part of this procedure. One pass over every missing-news
ticker plus selective verification is the default, not repeated deep research
of all misses. No-news/blocked/unchecked are different outcomes.

## Evidence and research log schemas

Copy chatgpt_evidence_template.json, retain its hashes/cutoff/window unchanged,
and populate items using the validated schema in chatgpt_supplement.py.
Each item requires ticker, kind, URL, source_kind (issuer/sec/issuer_wire/
original_reporting), issuer_evidence, publication_evidence, reviewed=true,
reviewed_by describing the actual verification pass, and checked_at_utc.
Do not claim a separate reviewer if the same conversation performed the check.
Publication requires either timestamp/published_at with timezone, or
date/published_date; a date does not invent a clock time.
News also requires a short factual summary. Upcoming earnings dates require
value (YYYY-MM-DD), confirmation=issuer_confirmed, and event_basis identifying
results_release or earnings_call. Use original publication dates, not search
or quote refresh times. Existing source files and populated data are retained.

Additional field_value items have an exact field title, unit, as_of, basis,
definition_reference to the accepted project method, and inputs:

| Field | Unit | Required source-matched inputs |
|---|---|---|
| LT Debt/Equity | ratio | long_term_debt and stockholders_equity, same currency and period_end. Zero equity is invalid; zero debt and negative equity remain legitimate. |
| Revenue Surprise % | percentage_points | actual_revenue and consensus_revenue, same currency/period_end; consensus_url and consensus_as_of before the original result publication. A post-result estimate is invalid. |
| EPS Growth This Year | percentage_points | annual_eps_estimate and prior_year_eps; same eps_basis (GAAP/adjusted), consecutive fiscal_year/prior_fiscal_year, fiscal_year_start/fiscal_year_end enclosing the cutoff, and estimate_url. Nonpositive prior bases remain unsupported. |

The importer computes these values from inputs; it does not trust an invented
growth/surprise number. Units must match existing definitions. Revenue/equity
periods and all source evidence must precede the snapshot cutoff. Other fields
remain candidates until there is an accepted matching definition and importer.

research_log.json is cumulative:

```json
{
  "run_id": "ACTUAL_RUN_ID",
  "baseline_sha256": "HASH_FROM_TEMPLATE",
  "model": "actual model and reasoning, or unknown if not exposed",
  "attempts": [{
    "ticker": "ACTUAL_TICKER",
    "field": "News Title",
    "outcome": "checked_no_relevant_result",
    "checked_at_utc": "ACTUAL_TIME_WITH_TIMEZONE",
    "queries": ["actual search used"],
    "sources_checked": ["actual opened source URL"],
    "reason": "No eligible item found in the checked source/window"
  }],
  "plugin_checks": [{
    "name": "actual eligible plugin",
    "calls": 1,
    "status": "actual success/error",
    "reason": "Actual observed result; do not copy this example as evidence"
  }]
}
```

Use one cumulative latest attempt per queued ticker/field; keep earlier raw
search notes separately. Terminal outcomes are verified,
checked_no_relevant_result, source_error, unsupported_definition, not_applicable.
Every verified outcome must match an item accepted by the importer.
Pending/blocked/missing work cannot claim completion. A missing data value is
never converted to zero. Keep full original sources and logs in the same run.

## Finishing without repeating collection

After committing the evidence and log, dispatch Complete Research Run After
ChatGPT with source_directory, evidence_path, research_log_path and a new
output_directory under the same source run's chatgpt/reviewed-NNN.
This calls finish_full_screener_run.py, which imports both copies and uses the
available Gemini key or the reviewed ChatGPT evidence path for eligible missing digests. Missing keys/failures stay visible;
there is no claim a digest was generated unless text was actually returned.
Full test checks occur in the source workflow; the finishing job runs its
focused offline completion tests instead of another full collection.

The final directory includes the two reviewed CSVs, approved evidence,
research log, import reports, exact per-field source/combined population counts,
full_run_status.json and manifest.json. Original files/rows/units stay intact;
associated source/status metadata and populated-field counts can update for
the newly filled cells.

Fetch those files from their actual GitHub commit and then run:

```bash
python scripts/full_screener_run.py verify-saved \
  --downloaded-directory PATH_FETCHED_FROM_GITHUB --commit ACTUAL_COMMIT_SHA
```

This verifies local downloaded bytes; it does not fetch GitHub by itself.
Save the returned receipt in outputs/research/full_runs/RUN_ID.json and point
SCREENER_STATE.json to it. Save a short run review and append progress details.
Report the final combined files, not just the source-only export.

## Implementation evidence

The local offline completion/import tests are recorded in
docs/diagnostics/FULL_RUN_SETUP_2026-10-20.json. No source/API, plugin content,
Gemini or GitHub Actions run is authorized by preparing these changes.
The first live test of the whole combined procedure remains pending.


RELIABLE CONTINUATION RULES (2026-10-20)
- Bulk research must use actual Luna low workers when explicit child model
  selection is available; the coordinating parent may use another model. If
  child selection is absent, use the actual Luna low conversation before bulk.
- Gemini is optional for delivering researched CSVs. Retry saved missing
  summaries in small batches. Missing key, server failure or unexpected adapter
  error must leave an honest status and continue imports, saving and web/plugin work.
  SCREENER_SKIP_GEMINI=true explicitly disables summary calls when necessary.
- Reject/flag individual old, ambiguous or unsupported findings; continue with
  accepted findings and preserve all useful ticker rows. Keep exact snapshot dates.
- A GitHub job that fails before its first step is a separate execution problem,
  not evidence of a Gemini error. Inspect its actual error message; do not guess
  billing, storage, or connection failure from an empty runner field.
- If GitHub execution is unavailable during an authorized run, continue independent
  conversation web/plugin research and save checkpoints through the working file
  connection. Never halt all research just because summaries cannot start.
- Save after at most 20 tickers and before any planned handoff; resume from saved
  queue/log and verify counts rather than trusting the previous chat.
- During setup-only authorization, do not research the real queue or call Gemini.
  Synthetic offline tests in a test-only GitHub job are allowed.
- Report code saved, tests passed, execution unavailable, and real-run completion
  separately. Never declare readiness while required checks remain unexecuted.
