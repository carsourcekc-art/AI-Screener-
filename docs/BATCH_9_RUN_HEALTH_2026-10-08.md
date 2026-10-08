# Batch 9: scheduled run visibility and bounded retries

## What was found

The root investigation found no October 8 morning schedule trigger in GitHub's schedule history and no October 8 morning snapshot; the morning snapshot directory contained only its placeholder. Recent green runs were push checks, which explicitly use evening mode and can reuse the October 7 immutable evening snapshot. They do not prove a new morning collection occurred.

A prior morning-intended scheduled run, `37681456675`, actually reached the dispatcher on October 7 at `16:22:40` ET. The old dispatcher printed `No scheduled task` and returned success. That made an absent morning result look like a successful collection. These observations do not establish why GitHub failed to deliver today's trigger.

## Changes

- Keep the existing initial targets: morning 09:55 ET and evening 17:30 ET. Add morning retries at 10:05/10:15 and evening retries at 17:40/17:50/18:00/18:10, with cron alternatives for both daylight and standard time.
- Gate actual ET time before dependency installation and provider work. Irrelevant clock-offset triggers save an explicit `outside_window` record and skip collection.
- Recheck time when dispatch starts. Expired collection windows return exit 78, stop retries, and cannot publish partially generated data as a successful collection.
- Save per-attempt JSON in `outputs/run_health/YYYY-MM-DD/`, including actual timestamp, workflow run ID, schedule expression, expected session/file, and `started`, `collected`, `existing`, `outside_window`, `non_trading_day`, `scored`, or `failed` status. Include terminal status in the Actions summary.
- Verify that the expected nonempty snapshot actually exists after the child command succeeds. A missing prior evening input can no longer look like a completed morning collection.
- Finalize interrupted/timeout markers as failed. Always retain artifacts. On collection failure or intentional skip, commit health files only; publish data/state only after collection success.
- Explicit morning mode respects the morning window. Explicit evening/bootstrap behavior remains available, including immutable-output recovery and existing frozen pick processing.

## Validation and limits

22 targeted scheduler tests pass, covering both clock offsets, inclusive unchanged windows, late morning refusal, missing-output failure, child failure propagation, immutable reuse/recovery, holidays, bootstrap session selection, and interrupted-run finalization. The workflow YAML parses; the dispatcher compiles. Root performs full-suite and frozen-prompt verification before publishing.

No morning file or picks were fabricated, and no afternoon prices were labeled as a morning capture. GitHub can still delay or omit scheduled triggers; retries reduce the chance of missing the unchanged window but cannot guarantee delivery. These are schedule/reporting fixes, not additional accepted financial fields. The first real post-change scheduled collection still requires an actual output/health check.
