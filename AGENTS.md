# Screener operating instructions

Read docs/RESEARCH_SOURCE_QUALITY.md for current source receipts, safe schema
repairs, required version2 research checks and local completion fallback.
The coordinator supplies workers the exact assigned rows, source window,
schema and available file/tool paths. Specialists need the relevant procedure
and assignment; do not reread unrelated full-run history in every20-row turn.
Automatically continue the next saved chunk without asking the user.

For any full screener run, start or resume docs/RUN_FULL_SCREENER.txt and read
docs/FULL_RUN_PROCEDURE.md, docs/SCREENER_GOALS.md and docs/SCREENER_STATE.json.

The full run requires GitHub sources/APIs, ChatGPT web/eligible installed
plugins, reviewed missing-field imports, Gemini follow-up for new news, and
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

## Parallel run and recovery rules — 2026-10-20

Read docs/PARALLEL_RESEARCH_PROCEDURE.md for full runs. When agent tools support
explicit model selection, use five gpt-6-luna low research workers, one repair
engineer and a coordinator within the actual slot limit. The parent may remain
on a stronger model for coordination and coding; bulk research goes to the
explicit Luna workers. If unavailable, use fewer workers or the actual Luna
conversation and record the limitation. Never pretend model switching occurred.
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

