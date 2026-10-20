# Screener recovery and access
Updated 2026-10-20T17:19:08.027Z. Read this with AGENTS.md, FULL_RUN_PROCEDURE.md and SCREENER_STATE.json.

## Current authorization
Mike authorized resuming saved run 39392576802 on Luna low. The source data is
already saved; do not recollect stocks. Continue the queued research and save
checkpoints every 20 completed tickers. Keep daily schedules paused.

## Confirmed access
- GitHub is connected as thedukeryan. Repository reads succeeded on October 20.
- ChatGPT's GitHub app permission is already "Allow all actions"; no permission setting was changed.
- Earlier evidence/log/state writes through the GitHub connector succeeded. Verify each new write by reading it back.
- This conversation currently exposes no browser control and no direct workflow-dispatch action.
- The local code-running service returned "No usable execution environment is available".
- These are missing capabilities in this conversation, not proof that GitHub is disconnected.
- A prompt can choose existing capabilities; it cannot restore a missing browser or code-running service.
- Do not ask Mike to reconnect GitHub, provide credentials, install a browser plugin, or do manual work unless the actual required operation proves that is necessary.

## Access checks before authorized work
1. Read current state through the GitHub connector. Check the current tools, rather than assuming old ones are available.
2. Use connector file writes for research checkpoints even when local code execution is unavailable.
3. Use direct workflow dispatch when actually exposed. Otherwise use an authorized signed-in GitHub browser if one exists.
4. If neither exists, do not rerun a failed source job just to obtain a runner. That would duplicate paid collection.
5. Preferred implementation to test after approval: a completion-only GitHub workflow triggered by a dedicated request-file commit. ChatGPT already has file-writing access. GitHub can execute imports, tests, Gemini and final verification without a local code service or browser.
6. The request-file method is a proposal, NOT installed or tested. It needs a narrowly scoped push trigger, validated JSON inputs, run/request IDs, duplicate protection and an explicit enabled request. Checkpoint/doc edits must never launch collection.
7. Confirm an actual Actions run ID before reporting any launch successful. A browser button click, saved request, or tool availability alone is insufficient.
8. Run focused tests in GitHub if local execution is unavailable, only after authorized. Never mark tests passed from reviewing code.

Reference for the proposed trigger: https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow
Authentication can affect whether a commit triggers Actions; test the actual connector path. Do not assume a workflow's own GITHUB_TOKEN commit will start another push workflow.

## Durable checkpoints
GitHub, not the chat transcript or temporary local files, holds the authoritative checkpoint.
- Save cumulative evidence and per-ticker/per-field research attempts under the same source run's chatgpt/ directory after at most 20 tickers, and before a planned stop/model change.
- Save useful partial findings sooner when practical; an abrupt stop can lose findings since the last successful save.
- Record original source URLs, dates, actual model, plugin calls, outcomes and failures.
- Keep pending, attempted and accepted counts distinct. Never advance the cursor based only on an assistant message.
- Save evidence/log before updating the state pointer. Read all written files back from the saved commit.
- If saving fails, stop advancing the cursor, retain findings, retry a bounded number of times and report the unsaved batch.
- State must point to the run ID, source directory, saved evidence/log commit, completed/pending work, exact next action, launches already requested, and latest successful save.
- Resume by comparing queue and committed log; skip completed work, repair incomplete entries, and retain useful earlier results.
- Keep provider retry counts and successful summaries, so interruption does not make successful API work repeat.
- Check current Actions runs before launching anything. Avoid overlapping source/finishing jobs.
- Do not rely on an alert that credits are about to run out: such an alert may not arrive.

## Current run handoff
- Source run: 39392576802.
- Source directory: outputs/research/2026-10-19/39392576802/.
- Saved source rows: 500; queued tickers: 430; queued fields: 813.
- Existing checkpoint claims 20 tickers; its evidence/log still require correction, so that is NOT 20 fully validated completions.
- First repair the existing checkpoint, then continue at the next genuinely pending queue item (nominal next batch starts at ticker 21, ALRS).
- Evidence: outputs/research/2026-10-19/39392576802/chatgpt/approved_evidence.json.
- Research log: outputs/research/2026-10-19/39392576802/chatgpt/research_log.json.
- Evidence/log commit before this recovery change: 734e74b01c36020ffbfaf1301fecf6c1b3d151ca (contains both files).
- The checkpoint log lists 80 GEMINI_ERROR_503 and 35 AI_INPUT_LIMIT existing-news rows; these are separate from the 430-ticker missing-field queue.
- The completion script presently selects new-news tickers only. Extend it to retry existing eligible missing digests using GitHub's existing Gemini secret; direct ChatGPT Gemini access is not required.
- Existing Gemini code allows four calls, including retries. Temporary server failures can consume that budget and leave later batches skipped.
- Reject/flag individual stale or unsupported findings and continue valid work. Do not widen dates silently or insert post-cutoff facts. A few bad items must not prevent delivering the useful 500 rows.
- The original workflow failed its optional artifact upload because artifact storage quota was reached; source collection and repository save succeeded. Do not repeat collection to repair that optional upload.
- Keep source snapshots unchanged and schedules paused.

## Work after approval
1. Test a supported job-launch route without repeating collection.
2. Add completion-only existing-news retries, smaller/recoverable Gemini batches, nonblocking item warnings and optional-upload warning handling.
3. Run focused checks; use Luna low for bulk web/plugin research, with saved batches of 20.
4. Import accepted findings, finish summaries, save both CSVs and reports, fetch and verify the saved files, then save the completion receipt.
5. Deliver a short report and actual downloadable CSVs. Missing optional fields are gaps, not grounds to discard useful rows.
6. After this run, finish streamlining the main prompt/procedure and prove the automatic Sun–Fri evening path, model/tool availability and downloadable-file delivery before claiming it works unattended.
7. The available GitHub ChatGPT event trigger covers pull requests, not Actions completion. A separately authorized scheduled continuation check or another supported event bridge must be tested.
8. Existing morning/evening report automations do not run this complete pipeline; do not confuse reporting with collection/enrichment.

## Simple restart instruction
Use thedukeryan/AI-Screener-. Read AGENTS.md, docs/SCREENER_RECOVERY.md and docs/SCREENER_STATE.json. Resume the saved run and its committed queue/log. Respect the current approval hold; after approval, continue unfinished work without recollecting stocks or enabling schedules.


RELIABLE CONTINUATION RULES (2026-10-20)
- Bulk research must use Luna low. If the conversation is on another model,
  finish setup only and ask Mike to switch manually before starting bulk work.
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


## Latest resumed checkpoint — 2026-10-20
- First 20 queued ticker rows were reconciled: 27/27 queued field attempts have
  terminal outcomes. One valid in-window Aeroméxico item remains; six old
  candidates were excluded and logged.
- Evidence and research log were read back from GitHub after saving.
- Actual Zacks plugin calls: 7. The Fly was called twice and returned restricted
  access. Do not count restricted output as accepted research.
- Second batch (ALRS through AVNT) has been started but is not complete.
- Gemini and import/final verification have not run. The recovery workflow test
  still fails before its first step, so do not report it as passing.
- Current research log: outputs/research/2026-10-19/39392576802/chatgpt/research_log.json
  at commit 6834ebf00cf1ba7e5d8495f234852e3e73c92453.
