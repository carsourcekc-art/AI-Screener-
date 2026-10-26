# Screener recovery and access

## Launch and digest recovery — 2026-10-25 (America/Chicago)

The request workflows accept a single newly added JSON request file on main:
`outputs/research/source_requests/REQUEST_ID.json` for a new collection, or
`outputs/research/requests/REQUEST_ID.json` for completing an existing run.
The commit must add only that one request file. Existing dispatch inputs remain
available. The validators require the exact filename, enabled flag, action,
run binding and authorization, check prior results and refuse a duplicate
collection when state or active jobs show an unfinished run. A code edit,
result-file save or modified old request cannot start a run. Confirm the
resulting Actions run ID; a successful file write alone is not execution.
Keep daily schedules paused and never add a live request for setup/testing.

For missing current-news digests, `auto` prefers Gemini when a usable key is
available in the actual finish runtime. It sees verified saved headlines from
both the source stage and ChatGPT research. Existing valid digests are kept.
If Gemini leaves gaps, save its CSV/checkpoint. The template command restages
the same source plus approved research, restores matching successful Gemini
digests from the checkpoint, then binds a **new** review artifact for the
remaining headlines. Have Luna review those records and import the artifact
with `--digest-provider chatgpt`; the finisher restores the same successes
before validation, preserving them in both final CSVs. A ChatGPT artifact
bound before the checkpoint successes were restored must not be reused.
If the key is unavailable, `auto` can use a supplied reviewed artifact whose
source hashes still match. Missing summaries do not invalidate the CSVs.

The October 20 Actions billing/spending message and local key availability
below describe that historical run. Check current Actions status and runtime
access before claiming a current account blocker or key state.

## Current status and next action — 2026-10-21

Run `39392576802` is saved `COMPLETE_WITH_GAPS`: 500 rows, 79 additions, 146
current-news rows, 429 earnings dates, 8 source-error fields and 146 missing
digests. The final files were verified at commit
`ef34716e66703a20b5b2fd26f224fcbc76a9846e`; historical certification remains
incomplete (314 observation times unknown). Daily schedules are paused. Current
repairs are implemented and verified offline; no new live run is authorized.

Use `RUN_FULL_SCREENER.txt` for the entry flow. “Run my github screener” starts
one new collection only when there is no unfinished run or hold. “Continue” or
“finish” resumes the saved run and never recollects stocks. State, latest
receipt and committed files take precedence over older statuses below; those
remain historical evidence. Continue routine saved work without asking the
user to repeat authorization.

New-run news rules use the saved America/New_York cutoff: News Title is 0–7
calendar days; News 2w is 8–14, News 3w is 15–21, News 4w is 22–28. Keep each
bucket's headline, MM/DD/YY date and Nd age separate, do not duplicate a story,
and retain evidence URLs in history. Exact schema names follow the importer
contract under validation. Existing four-day run contracts remain unchanged.
The reviewed ChatGPT digest fallback passed later offline tests; live provider
access remains unproved. Exact columns are `News 2w`,
`News 2w Date`, `News 2w Days Old`, and corresponding `News 3w`/`News 4w`
headline, Date and Days Old columns. A single genuine 28-day query can feed
several weekly buckets; classify by original publication date without
duplicating stories or fabricating calls. Existing four-day contracts remain.

Historical Actions run `39484731640` failed before its first step under the
former account. The signed-in UI
reported recent failed account payments or a spending limit; the exact cause
is not determined. Do not repeat identical launches while unchanged or change
billing/payment settings automatically. Local finish/import and saving through
the working file connector remain available when inputs are present. Future
500-row Actions collection required resolving that former-account issue at the
time; its status under the current owner needs a fresh check. Offline checks
do not prove live or unattended readiness.

## Current execution and research update — October 21

Read RESEARCH_SOURCE_QUALITY.md. Local Python execution is available;
139 focused tests passed. All378 remaining news entries were actually rechecked
by five explicit Luna low workers, and80 wrongly unsupported earnings entries
were also rechecked. The coordinator can import locally and publish/verify the
saved CSVs through the working connector. Older execution-unavailable notes
below are historical. The account payment/spending-limit issue above blocks
Actions launches; it does not prevent local finish/import and connector saves.
Gemini's key is unavailable locally; missing summaries are an explicit gap.

For a contents read returning empty content on a large file, fetch its exact blob
SHA through github_fetch_blob and verify source hashes before importing.
Latest authoritative merge: chatgpt/news_coverage_repair/merged_evidence.json
and merged_research_log.json under the saved source directory. New reviewed
files from that historical update were under chatgpt/reviewed-001/. The later
verified saved result is chatgpt/reviewed-002/. Consult actual state and receipt.

Historical update, 2026-10-20. Read with AGENTS.md, FULL_RUN_PROCEDURE.md,
PARALLEL_RESEARCH_PROCEDURE.md and the current SCREENER_STATE.json.
This replaces older recovery notes; original audit history remains saved.

## Current run and authorization

Historical authorization for the repair/finish work on run 39392576802. The
source directory is outputs/research/2026-10-19/39392576802. The 500 source
rows are saved. Do not collect again. Daily schedules remain off.
Five explicit Luna low research workers, a repair engineer and coordinator are
authorized when the platform has those tools/slots. A stronger parent can
coordinate while bulk research uses explicitly selected Luna low workers.

## What is actually working

GitHub reads and file writes work. The narrow request-file push triggers above
create Actions runs only for a single newly added, validated request.
Historical diagnostic for run 39484731640: it failed before its first step, so
the newly saved code/tests did not run. The signed-in UI later identified the
reported cause as recent failed account payments or a spending limit; which
condition applies is not determined. Local Python execution is now available.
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

This is a separate implemented route not established by a fresh live run. It commits dispatch intent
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

