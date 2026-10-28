## Current source-quality and execution update

## Current status and next action — 2026-10-21

Saved run `39392576802` is `COMPLETE_WITH_GAPS` (500 rows; 79 additions; 146
current-news rows; 429 earnings dates; 8 source errors; 146 missing digests),
verified at `ef34716e66703a20b5b2fd26f224fcbc76a9846e`. Historical certification
is incomplete (314 observation times unknown); daily schedules remain paused.
Feature work is offline and no new live run is authorized. State, latest
receipt and committed files override older dated statuses below. “Continue” or
“finish” means resume the saved run's next incomplete step, never recollect.

For new work use 0–7, 8–14, 15–21 and 22–28 calendar-day news buckets against
the saved America/New_York cutoff. Keep each bucket's headline, date and age
separate and do not repeat a story across buckets; preserve evidence URLs in
history. Exact schema names are validated in the importer. Older four-day
contracts stay intact. Exact bucket columns follow `News 2w`, `News 2w Date`,
`News 2w Days Old`, and the analogous 3w/4w names. One actual 28-day query may
cover multiple buckets; classify original dates without duplicated stories
or fabricated query receipts.

Actions run 39484731640 failed before its first step. The signed-in UI reported
recent failed account payments or a spending limit; exact condition unknown.
Do not repeat identical launches while unchanged or modify billing settings.
Local finish/import with connector save works when inputs are present. A new
Actions source run requires account resolution; offline passes do not establish
live readiness. Digest interface options are `--digest-provider
auto|gemini|chatgpt|skip`, `--digest-evidence PATH`, and `--digest-template
PATH` (offline template preparation only). The reviewed ChatGPT fallback passed offline validation; see
NEWS_HISTORY_AND_FINISH_REPAIR_2026-10-21.md. Live execution remains unproved.

Read RESEARCH_SOURCE_QUALITY.md. Its receipt, broad-search, per-source recovery and local-completion rules supersede older execution-unavailable assumptions. Give Luna workers20-ticker chunks and automatically continue their saved ownership. New default contracts require coverage policy2.

# Parallel research and recovery

Updated 2026-10-27. This extends FULL_RUN_PROCEDURE.md. It does not enable daily
schedules, launch source collection, change field definitions, or make installed
ChatGPT tools available inside GitHub.

## Current execution constraints

The current authorization is limited to code and documentation revisions. Do
not launch a screener, make API calls, dispatch workflows or change schedules.
For a later explicitly authorized run, user-facing updates are at most once per
30 minutes, plus immediate handoff, completion or action-required blocker
updates. Keep deterministic checkpoint/log writes frequent. Wait on actual
agent completion events instead of polling. For Actions, use completion events
when available; otherwise read status once per 30 minutes maximum and avoid
repeated log reads.

Use actual model settings only. When available, use up to five Luna low
research workers and request Luna medium for the coordinator. Record actual
worker IDs, model and attempts. A prompt cannot create missing model/effort
controls or change the current model. A default model fallback is allowed only
when permissible and must be reported accurately. Do not retry unsupported
controls unchanged. Make at most three launch attempts for transient errors.

Worker failures affect only pending fields within the same active run. Restart
or reassign them at most twice, validating each checkpoint; after that, the
coordinator may finish serially if tools permit. Never convert PENDING to
NOT_FOUND or claim completion while pending fields remain. Never auto-restart
or resume an ended run; resume requires an explicit run ID.


When the user authorizes a full run, use up to seven active agents:

| Role | Work |
|---|---|
| Coordinator | Read saved state; assign work; merge checkpoints; import; verify final files; give the short report. Only this role writes cumulative evidence, cumulative research log, shared state and completion receipts. |
| Research workers 1–5 | Each researches its own assigned tickers with Luna low and the actual available web/plugin tools. Each owns a separate checkpoint file. |
| Repair engineer | Diagnose source, Gemini, GitHub and import failures while independent workers continue. Change only assigned code/files; report the exact repair and test. |

The coordinator is one of the seven active agents. After workers finish, reuse
their slots for focused evidence review or retry work; do not create overlapping
owners for the same ticker/field. Five workers improve wall-clock time only
while provider quotas, tool capacity and verification work allow. Measure
elapsed time, actual source calls and useful additions; do not promise five
times the speed or claim a credit saving without billing data.

Bulk research should use actual Luna low workers when available. Record the
actual model setting, including unknowns; never infer a model from a prompt. If
model or agent controls are unavailable, use a default model only when
permissible and state the limitation. The requested coordinator model is Luna
medium; record the actual model if it cannot be set.

## Immutable assignment

Use the original saved queue, evidence template, baseline hashes and cutoff.
Never repeat stock collection when finishing an existing run. Create the plan:

```bash
python scripts/parallel_research.py plan \
  --run-directory outputs/research/SESSION/RUN_ID \
  --output outputs/research/SESSION/RUN_ID/chatgpt/parallel_plan.json
```

The default is five shards. Tickers stay together: original queue positions
0,5,10... go to batch-01; 1,6,11... go to batch-02, and so on. Every queued ticker
and each of its missing fields has exactly one owner. For 430 tickers this gives
86 per worker. The plan records a digest of the queue, evidence metadata and
assignments. Do not edit a plan after work starts; resume it.

Workers save only their own files under
chatgpt/workers/batch-NN/checkpoint.json plus raw notes/candidate ledgers in the
same directory. Every worker saves after no more than 20 ticker rows and before
a handoff, budget limit, or planned interruption. Revisions increase by one.
Do not let workers overwrite the cumulative files or SCREENER_STATE.json.

Each checkpoint is cumulative for that shard. It contains:

```json
{
  "run_id": "ACTUAL_RUN_ID",
  "plan_digest": "COPIED_FROM_THE_PLAN",
  "shard_id": "batch-01",
  "revision": 1,
  "model": "actual model and reasoning, or unknown",
  "attempts": [],
  "items": [],
  "plugin_checks": []
}
```

Attempts, reviewed evidence items and plugin checks use FULL_RUN_PROCEDURE.md
schemas. Keep one latest attempt per assigned ticker/field, including separate
attempts for different fields on the same ticker. Store older raw notes
separately. When resuming, read the current file and blob SHA before updating;
on a conflict fetch the new file and reconcile revisions before retrying.
Never overwrite a newer checkpoint with an older copy.

Existing valid cumulative research can seed a worker checkpoint only for that
worker's assigned fields. Audit its actual search trail and accepted evidence
first. Do not relabel an unchecked inherited entry as a new search. If an
adequately recorded inherited attempt has no reliable observation time, retain
checked_at_utc=null with observation_time_status="unknown_historical" and a
valid saved_at_utc. Preserve its original claimed timestamp in a separate audit
field. The save time is not the observation time. Null terminal timestamps
without this explicit uncertainty metadata fail validation.

## Actual research and truthful status

Start with supplied/source data and investigate only unresolved fields. Use
targeted issuer/company searches for each missing-news ticker, then inspect
relevant original results. Batch evidence cleanly with no more than 300 words
of article text; retain its title, URL and original publication date. Avoid
redundant searches by weekly bucket. Group queries are discovery aids. A grouped query
that produces no result for a particular ticker does not establish that its
news or financial statements were researched. Record the actual query used,
opened URLs and result; do not generate a fictional per-ticker trail from the
batch list. Only describe pages actually opened as sources checked.

No-result means no eligible result in the sources actually checked. It is not
proof that no news exists. Source errors remain source_error, missing work
remains pending, and unsupported calculations remain blank. Preserve raw
source and tool errors so the repair agent can distinguish the causes.
Track actual plugin calls and restrictions; a blocked plugin call counts as
an attempted call, not useful coverage. Use eligible public web alternatives.
Do not use Bigdata or import restricted plugin content.

Keep original publication dates and field units. A few old or ambiguous news
items are flagged in the candidate ledger and excluded from historical fields;
the remaining run continues. Never shift the cutoff or invent a publication
time to accept them. Keep every useful ticker row and all original source
files. Missing values are never zeros.

## Recovery while other work continues

A worker logs a failure, saves its checkpoint, and moves to the next independent
ticker. Pending work remains pending; never label it NOT_FOUND. Send repair work with: failure type, affected ticker/fields, actual
error, original source/run, attempts already made and relevant files. A single
failure must not cancel the other four workers.

The repair engineer uses bounded attempts. Retry a transient request once;
obey provider pacing and Retry-After, and use an eligible alternative when
appropriate. Authentication, quota or platform errors are not repaired by
repeating identical requests indefinitely. Do not disable safeguards, discard
source rows, expose secrets or erase error records to make a status green.

The coordinator allocates shared provider request budgets before parallel
calls. Five agents do not receive five copies of a per-run quota. Stop only
that exhausted source and continue through working sources.

Gemini failure is optional summary failure: save the valid researched CSVs,
record missing digests and continue. Retain completed digests; retry only saved
news with missing/failed digests in the bounded completion routine. A failed
GitHub job before its first step is not evidence that Gemini ran.

GitHub file access and GitHub job execution are separate capabilities. Use the
saved request-file completion trigger when direct dispatch is absent, and
inspect the resulting run. Do not assume file writes prove job execution.
If a platform or account restriction prevents execution, save all progress
and the exact blocker; neither a prompt nor repeated jobs can grant unavailable
account access. Continue independent authorized work.

## Merge, repair pass and delivery

The coordinator fetches the latest committed checkpoint from each worker,
preferably at explicit commit SHAs. Then run:

```bash
python scripts/parallel_research.py merge \
  --plan PATH_TO_PLAN --template PATH_TO_ORIGINAL_TEMPLATE \
  --checkpoint PATH_TO_BATCH_01 --checkpoint PATH_TO_BATCH_02 \
  --checkpoint PATH_TO_BATCH_03 --checkpoint PATH_TO_BATCH_04 \
  --checkpoint PATH_TO_BATCH_05 --output NEW_MERGE_DIRECTORY
```

Merge outputs are approved_evidence.json, research_log.json and merge_report.json.
The merge rejects changed provenance, unknown/duplicate shard files, ownership
conflicts, duplicate field attempts and unsupported evidence. Invalid individual
evidence is flagged and excluded while valid evidence survives. Verified
attempts without accepted evidence become source_error with retry_required=true
on the first rejection. This remains pending and cannot make ready_for_import
true. Either audit_requires_retry=true or retry_required=true also keeps any
otherwise terminal attempt pending. Unknown evidence kinds are rejected per
item; foreign ticker/field ownership still fails safely.
Missing worker checkpoints leave pending fields; they do not fabricate success.
The merge report always sets complete=false and verified_import=false.

A merge is offline validation, not proof that a human/model performed the
logged searches. The importer remains authoritative. Inspect both the merge
report and the actual import report. For each source_error or import rejection:

1. Repair the actual cause or find an eligible alternative.
2. Assign the affected fields to their original owner or explicitly transfer
   ownership after that worker stops (the replacement agent takes over the
   original shard ID and file; do not change the immutable plan).
3. Retry once after the repair, saving the real new outcome and previous notes.
4. Merge/import again. If still unsupported or unavailable, deliver blanks
   with the final failure reason; do not repeat forever. Record the actual
   repair retry as retry_after_repair_completed=true and clear audit_requires_retry
   and retry_required only after that retry. A terminal source_error may then
   remain as an honest exhausted gap. A missing or rejected first-pass finding
   cannot skip its required repair retry just by changing its outcome.

The helper repaired_retry_plan selects only explicitly repaired fields that
have not already used their repair retry. It does not automatically execute
searches or claim that a repair happened.

Use a new reviewed-NNN directory for each import; never overwrite the source.
Fetch the saved combined files from their actual commit, verify manifest bytes,
ticker count/order, source preservation and field counts, then write the
completion receipt. Missing optional fields/summaries remain visible. Pending
research or unverified saved files must not be called complete.

Never claim completion while any work remains pending. The final user reply should contain: short status; tickers processed; useful
additions; remaining failures; and the combined CSV download. Do not make the
user review routine recovery details or press a button when an available
authorized mechanism can finish the work.

## Verification of this implementation

Added offline planner/merge code and sixteen focused unittest cases in
tests/test_parallel_research.py. Run:

```bash
PYTHONPATH=src python -m unittest discover -s tests -p test_parallel_research.py
```

Code and tests being saved is not a passing test result. Record actual execution
results in the current diagnostics before describing the implementation as
tested. No source collection, live research, Gemini call, schedule or automatic
daily agent service is started by these files.


DETERMINISTIC RECOVERY AND QUIET STATUS
- New worker plans carry execution_policy (Luna medium coordinator, Luna low
  research, Luna max major repair, 1800-second user status interval).
- Persist worker_control_state.json beside the active run's checkpoints with
  run_id, plan_digest, run_active, agent_controls_available and workers keyed
  by shard_id. Each worker records actual agent_id/status/model,
  launch_attempts and worker_failures. Increment counters before a retry;
  do not manufacture successful control calls or clear counters.
- After merge, run scripts/parallel_research.py recover --plan PLAN --report
  MERGE_REPORT --state WORKER_STATE --output NEW_RECOVERY_FILE. It rejects
  foreign plans, preserves completed fields, caps chunks at20, waits for live
  workers and selects bounded pending-only replacement or coordinator fallback.
  This helper generates instructions; the conversation must execute its actual
  agent controls. It cannot provision controls or change the parent model.
- Before ending any active run with PENDING work, execute available recovery
  or serial fallback within the remaining budget. If a session/tool limit ends
  it, set run_active=false and report exact unfinished steps and run ID.
- Frequent machine heartbeats/checkpoints protect process watchdogs and do not
  invoke GPT. Do not poll/read/relay them through GPT between scheduled status
  checks. Higher-priority platform communication requirements still apply.
