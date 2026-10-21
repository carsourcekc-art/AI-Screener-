# Screener recovery and access

## Current update — October21

Read RESEARCH_SOURCE_QUALITY.md. Local Python execution is now available;
139 focused tests passed. All378 remaining news entries were actually rechecked
by five explicit Luna low workers, and80 wrongly unsupported earnings entries
were also rechecked. The coordinator can import locally and publish/verify the
saved CSVs through the working connector. Older execution-unavailable notes
below are historical. GitHub's job-start failure itself remains unexplained;
it no longer needs to block researched CSV delivery. Gemini's key is unavailable
locally; missing summaries are an explicit optional gap.

For a contents read returning empty content on a large file, fetch its exact blob
SHA through github_fetch_blob and verify source hashes before importing.
Latest authoritative merge: chatgpt/news_coverage_repair/merged_evidence.json
and merged_research_log.json under the saved source directory. New reviewed
files are saved under chatgpt/reviewed-001/. Consult actual state and receipt.

Updated 2026-10-20. Read with AGENTS.md, FULL_RUN_PROCEDURE.md,
PARALLEL_RESEARCH_PROCEDURE.md and the current SCREENER_STATE.json.
This replaces older recovery notes; original audit history remains saved.

## Current run and authorization

Mike authorized independent agents to repair the system and finish saved run
39392576802. Source directory: outputs/research/2026-10-19/39392576802.
The 500 source rows are saved. Do not collect again. Daily schedules remain off.
Five explicit Luna low research workers, a repair engineer and coordinator are
authorized when the platform has those tools/slots. A stronger parent can
coordinate while bulk research uses explicitly selected Luna low workers.

## What is actually working

GitHub reads and file writes work. Request-file commits create Actions runs.
The latest synthetic check, 39484731640, failed before its first step; none of
the newly saved code/tests ran. Its check output is empty and its two detailed
error annotations cannot be read through the current connection.
Do not guess billing, storage, permissions or Gemini as the cause.
No local code-running service or browser control is currently available.
Plugin discovery found the existing installed GitHub connection, not a
different proved execution route. Do not ask Mike to reconnect this working
file connection or click a button that the request route already replaces.

Diagnostics:
- diagnostics/AUTONOMOUS_COMPLETION_2026-10-20.json
- diagnostics/RESEARCH_AUDIT_39392576802.md
- diagnostics/RESEARCH_AUDIT_39392576802_REPAIRS.json

Code saved and exact file read-back verified does NOT mean runtime tests passed.
The full unattended path and live Gemini retry are not yet proved.

## Completion without a manual button

If dispatch is exposed, use it. Otherwise create ONE uniquely named file:
outputs/research/requests/REQUEST_ID.json with the following JSON structure:

```json
{
  "enabled": true,
  "request_id": "39392576802-review-001",
  "action": "finish",
  "run_id": "39392576802",
  "source_directory": "outputs/research/2026-10-19/39392576802",
  "evidence_path": "outputs/research/2026-10-19/39392576802/chatgpt/approved_evidence.json",
  "research_log_path": "outputs/research/2026-10-19/39392576802/chatgpt/research_log.json",
  "output_directory": "outputs/research/2026-10-19/39392576802/chatgpt/reviewed-001",
  "skip_gemini": false
}
```

The filename stem MUST equal request_id. Choose a new output revision if it
already exists. Do not create a duplicate request if a matching one is active.
This workflow cannot collect stocks. It validates immutable inputs, runs
focused tests, imports valid evidence, attempts Gemini in bounded five-row
batches, saves outputs and successful-summary checkpoints, fetches files from
their exact GitHub commit, checks hashes, then saves the receipt and state.
Imported requests can resume verification without repeating summaries.
A partial research receipt remains partial. Authentication/quota/server errors
leave summaries missing and visible rather than discarding CSVs.

For a synthetic check only, use action=self_test, enabled=true, request_id,
run_id and source_directory. Do not launch repeated identical checks while
GitHub execution remains unchanged. First inspect actual new error details or
evidence that jobs can execute. No further identical probes were launched after
the failed current test.

## Starting a genuinely new authorized run

Only when no unfinished run or user hold exists, the source-start request is:
outputs/research/source_requests/REQUEST_ID.json

```json
{
  "enabled": true,
  "request_id": "unique-new-run-id",
  "action": "collect",
  "authorization": "new_collection",
  "target": 500
}
```

This is a separate implemented but UNEXECUTED route. It commits dispatch intent
before one source-workflow dispatch and matches the exact request title to its
real run ID. It rejects arbitrary flags, duplicate/ambiguous requests, existing
unfinished runs and holds. It does not enable daily schedules. Do not use it to
finish 39392576802. If a network response is ambiguous, inspect saved intent and
matching Actions runs; never blindly dispatch a second collection.

## Research audit and durability

The old 430/430 figure was recorded terminal coverage, not proof that 430
individual searches were independently verified. The audit found 18 invalid
news entries, 12 wrongly typed earnings candidates, financial date-precision
rejections, two out-of-queue log entries and impossible observation times.
The 18 news entries were genuinely retried by an explicitly selected Luna low
agent. Source facts and publication dates for accepted candidates were rechecked;
unverified candidates were moved outside approved items. Useful results survive.

Original logs/evidence are preserved under chatgpt/audit-history/. Unknown old
observation times are null with observation_time_status=unknown_historical,
the original claimed time and a separately identified saved_at_utc. A save
time is never relabeled as a check time. The final report must disclose remaining
uncertainty and missing historical raw receipts. New checks use actual clocks.
Per-call historical plugin totals remain recorded claims, not an independent
certification; genuine recent worker actions are recorded separately.

Current authoritative files:
- chatgpt_work_queue.json (813 fields, 430 tickers)
- chatgpt/approved_evidence.json
- chatgpt/research_log.json
- chatgpt/repairs/news_batch17_repair.json
- chatgpt/evidence_reverification.json

All relative paths above belong to the saved source directory. Current hashes,
commits, counters and next actions are in SCREENER_STATE.json. Resolve stale
nested state against committed evidence/log; never trust one remembered cursor.

## Continue despite independent failures

Workers save isolated progress every <=20 tickers; coordinator merges after
reading the saved commits. Track pending, attempted, accepted and populated
counts separately. A broad query list or unsupported financial boilerplate
cannot stand in for a company-specific news check. Do not repeat a restricted
plugin on every batch; use working public sources and share source quotas.
Repair actual failures while other workers continue, then retry affected fields
once. Keep exhausted optional failures as gaps. Keep genuinely pending/audited
work partial, but save useful files. Never discard useful rows for minor
candidate/date/summary/artifact problems.

A prompt cannot grant account execution access or force the availability/model
of future agents. If platform execution still fails, preserve every result and
the exact blocker. Do not claim the complete unattended process is ready.

