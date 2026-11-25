# Screener interface update, November 25, 2026

Use SCREENER_START_HERE.md to launch and screener_results/README.md for past results.
The only active workflow definition is streamlined-screener.yml, displayed as Run Screener.
Seventeen legacy workflow definitions are preserved under docs/archived_workflows.
GitHub may retain their historical entries and logs; they have no active launch definitions.
The original README is preserved under docs/archived_workflows/LEGACY_README.md.

Manual launches use saved config defaults with no raw filter inputs or sample size options.
No collection source, filter, calculation or schedule was changed. No live run was started.
Each new run publishes one dated gitwiz.xlsx workbook, five data tabs and readable
settings below the Finviz table, outside its sort/filter range. Internal checkpoints
and provider snapshots remain recovery diagnostics. Status and errors remain visible.
Stopped runs can export the last atomic checkpoint to Excel without recollection.
Same day runs add 2, 3, etc.; retries with the same run ID do not duplicate exports.
The prior November 24 workbook is retained; its older sidecar files are preserved in
docs/archived_results instead of being displayed alongside current Excel downloads.
New workbooks include embedded settings; the old workbook retains its original format.

Offline validation: 47 streamlined screener tests passed, including workbook contents,
settings placement, one workbook exports, duplicate prevention and interrupted recovery.
