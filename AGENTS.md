# Screener operating instructions

## Current execution policy — 2026-10-27

The current user authorized code and documentation revisions only. Do not run
the screener, call its APIs, dispatch workflows, or create/change schedules.
This dated rule overrides older run authorization prose below for this task.
For any later live run, act only on a new explicit user request and follow the
current source, run-state and handoff rules.

During an authorized future run, send user-facing progress at most once every
30 minutes, plus an immediate handoff, completion, or action-required blocker
update. Keep deterministic logs and checkpoints frequent. Use actual
event-driven agent completion/wait events; do not poll agents. For GitHub
Actions, use a completion event when available; otherwise read status no more
than once per 30 minutes and do not repeatedly fetch logs.

Use actual model controls only. When available, use up to five Luna low
research workers and request Luna medium for the coordinator; record actual
model, worker IDs and attempts. Call agent controls directly when exposed; they may be outside the plugin registry.
Prompts cannot create missing controls or
change the current model. Fall back to the default model only when permitted,
and report what actually ran. Make at most three launch attempts for transient
launch errors; do not repeat unsupported controls unchanged. For worker
failures, restart/reassign only pending fields in the same active run, at most
twice, and validate the checkpoint. Never turn PENDING into NOT_FOUND or claim
completion while pending work remains. After bounded worker retries, the
coordinator may finish serially if tools permit. Never auto-restart or resume
an ended run; resuming requires an explicit run ID.

Use source data first. Research only unresolved fields, batch clean evidence
with no more than 300 words of article text, and retain title, URL and original
publication date. Do not repeat searches redundantly by weekly bucket. Frozen
strategy prompts, definitions and history remain unchanged.

## Current setup authorization and execution scope — 2026-10-25

The user authorized a verified source backup, bounded source samples and code
repairs. This does not authorize a new full 500-row run, a paid API, a new
credential or any schedule. Use the current dated setup report and
docs/RUN_FULL_SCREENER.txt for the repaired launch and completion procedure.

The old account pre-step error in run 39484731640 is historical evidence from
the former owner. It does not establish that the current owner's Actions
execution is blocked. Current Actions, provider and secret-backed Gemini
execution remain unverified until an authorized bounded test proves them.
Never retrieve or print secret values. Code backups contain Git history and
files, not account settings or GitHub secrets.

The active ChatGPT coordinator owns the whole authorized run: inspect state,
start or resume one source job, supervise separate Luna low research chunks,
merge verified evidence, request Gemini summaries of all supplied verified
news, publish and read back both CSVs, then deliver a download and measured
counts. Do not require routine user continuation between chunks. Persist each
phase and each <=20-ticker chunk. A saved prompt cannot guarantee a replacement
conversation after a chat limit; saved checkpoints define the next action.

Gemini summarizes supplied evidence only. Preserve valid existing summaries;
for missing summaries, auto prefers available Gemini and then verified
ChatGPT/Luna evidence bound after restoring valid same-run digest checkpoints. Neither Gemini nor a fallback may invent a source or
perform unrecorded research. Research/source failure, not researched,
no qualifying result and unresolved candidate remain distinct.

## Current status and precedence — 2026-10-21

For status and next action, trust `docs/SCREENER_STATE.json`, the latest saved
run receipt and committed outputs, then the current dated sections of these
instructions. Undated or earlier dated execution statements below are
historical context and must not override newer verified state. Run
39392576802 is `COMPLETE_WITH_GAPS` (500 rows; 79 accepted additions; 146
current-news rows; 429 earnings dates; 8 source errors; 146 missing digests),
verified at `ef34716e66703a20b5b2fd26f224fcbc76a9846e`. Historical certification
is incomplete (314 observation times unknown). Daily schedules are paused.
News/history and reviewed-digest repairs are implemented and verified offline; no new live run is authorized.

“Run my github screener” authorizes one new 500-row collection only after state
confirms there is no unfinished run or hold. “Continue” or “finish” resumes the
saved run at its next incomplete step and never recollects stocks. Follow
`docs/RUN_FULL_SCREENER.txt`; do not ask again for authorization already given
by the user's explicit start request. If neither request is present, do offline
work only. In all cases, keep moving through the saved research/checkpoint,
reviewed import, optional digest and verification steps without asking for
routine continuation.

The reviewed ChatGPT digest fallback and revised news schema passed offline
validation. See docs/NEWS_HISTORY_AND_FINISH_REPAIR_2026-10-21.md for the
943-test/125-subtest receipt. Live providers and unattended execution remain unproved. New news uses 0–7 days for News Title, then separate
8–14/15–21/22–28 day buckets: `News 2w`, `News 3w`, `News 4w`, each with
matching `Date` and `Days Old` columns (`News 2w Date`, `News 2w Days Old`,
etc.). Dates are MM/DD/YY, ages Nd. Use the saved New York cutoff and keep
evidence URLs in history. One genuine 28-day query may cover multiple buckets;
classify each finding by its original publication date without duplicating
the story or inventing calls. Do not rewrite older four-day run contracts or
frozen strategy prompts/config hashes during migration.

GitHub Actions run `39484731640` failed before its first step. The signed-in UI
reported recent failed account payments or a spending limit; which one is not
established. Do not repeat an identical Actions launch while this blocker is
unchanged, and do not alter billing/payment settings automatically. Local
finish/import plus the working GitHub file connector remains the recovery path
when saved inputs are present. This is a historical failure under the former owner; current account execution
must be checked separately when a run is authorized. Offline passes do not
establish live or unattended readiness.

Read docs/RESEARCH_SOURCE_QUALITY.md for current source receipts, safe schema
repairs, required version2 research checks and local completion fallback.
The coordinator supplies workers the exact assigned rows, source window,
schema and available file/tool paths. Specialists need the relevant procedure
and assignment; do not reread unrelated full-run history in every20-row turn.
Automatically continue the next saved chunk without asking the user.

For any full screener run, start or resume docs/RUN_FULL_SCREENER.txt and read
docs/FULL_RUN_PROCEDURE.md, docs/SCREENER_GOALS.md and docs/SCREENER_STATE.json.

The full run requires GitHub sources/APIs, ChatGPT web/eligible installed
plugins, reviewed missing-field imports, the chosen provider for missing digests, and
verified final files saved in GitHub. A successful source job is only phase one.
Never label that source-only dataset a completed combined test.

Check the active run ID and saved queue/log before starting another source
workflow. Resume interrupted ChatGPT work; do not repeat collection to finish it.
Record batches, evidence, actual plugin calls, next steps and final file paths
in the same run and shared state. Preserve original snapshots, existing useful
values, selected ticker rows, field definitions and frozen strategies.

Preparation/code changes do not authorize a live run. Respect user holds.
Keep automatic schedules disabled unless the user explicitly re-enables them.
Use offline checks for setup changes; distinguish them from a completed live
end-to-end test. Keep user-facing updates short and in plain language.

## Parallel run and recovery rules — 2026-10-27

Read docs/PARALLEL_RESEARCH_PROCEDURE.md for full runs. When available, use up to five Luna low research workers and request Luna
medium for the coordinator within actual slots. Follow the current execution
policy above for unavailable controls and truthful reporting.
Each worker owns separate checkpoint files; only the coordinator writes shared
evidence/log/state. No failure cancels independent work. Use shared source
budgets, genuine per-company searches and actual observation times.
Save every <=20 tickers per worker. Audit/retry markers block completion until
the affected work is genuinely checked. A repaired field gets one bounded retry;
exhausted optional failures are honest gaps.
Use the dedicated request-file launch routes when dispatch/browser access is
absent. File access does not prove GitHub job execution. Preserve working
research and valid CSVs when optional Gemini or artifacts fail. Do not hide
execution failures, claim unexecuted tests passed, or recollect an existing run.
Keep daily schedules paused. Read current recovery diagnostics before claiming
unattended operation is ready.



