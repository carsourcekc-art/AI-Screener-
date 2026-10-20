# Screener operating instructions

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
