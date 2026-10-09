# Batch 19: delayed evening dispatch — 2026-10-09

## Problem and bounded change

Oct 8 evening schedules reportedly started at 21:17 and 21:31 ET, after the previous 17:15–18:15 ET dispatcher gate. They could not produce the missing Oct 8 snapshot. Multiple schedule retries cannot guarantee GitHub's actual start time.

Only `scripts/scheduled_dispatch.py` and its tests change. Automatic evening dispatch now accepts actual starts from 17:15 through 23:59 ET on an NYSE trading date. Morning remains 09:40–10:15 ET. Automatic dispatch matches the recognized workflow cron's morning/evening intent, so a delayed morning trigger cannot turn into an evening run, and an evening trigger cannot turn into next morning's run. Unknown nonempty cron strings fail closed; future workflow cron changes must update the intent mapping.

The existing current-session calendar check remains, and the latest completed evening session must equal today's session. Weekends, holidays, starts after midnight, and prior-session substitutions are rejected. Eligibility and ET date are checked again after scoring, immediately before evening collection. A normal-window start that reaches collection after 18:15 follows the same validated delayed path. The lightweight gate intentionally remains dependency-free; the dispatcher performs trading-calendar validation before any child command.

## Capture semantics and immutability

The evening child still has its narrow internal window, so the dispatcher passes `--force` only for validated automatic evening collection after 18:15. Existing explicit manual force/bootstrap behavior is unchanged. `run_evening.py` checks for an existing dated snapshot before any provider collection, preserving immutable snapshots and allowing interrupted pick processing to recover.

Health records identify delayed runs as `delayed_evening_actual_capture`, retaining actual `started_at_et` and actual finish time. The unchanged collector/child records actual capture and snapshot timestamps. A late evening capture includes whatever extended-hours fields the sources return at that actual capture time; it is not presented as a 17:30 capture or historical fundamentals. A child that begins before midnight can finish after midnight; its actual timestamps remain visible. The dispatcher does not backdate them.

Frozen morning picks, morning entry times, root configuration, workflow YAML, shared documentation, and GitHub remain untouched. The Oct 7 snapshot is not rewritten. This change does not recreate an Oct 8 historical capture from Oct 9 current fundamentals.

## Verification and follow-through

`archive_batch/.venv/bin/python -m pytest tests/test_scheduled_dispatch.py -q`: **38 passed**. Coverage includes unchanged morning boundaries, extended evening boundaries, both DST and standard-time UTC/ET date conversion, cron-intent mismatch, holidays/weekends, completed-session equality, midnight expiry after scoring, the 18:15 boundary crossing, unchanged manual bootstrap, and existing-snapshot replay.

Next integration step: review and apply the bounded dispatcher/test diff, then let an eligible same-date evening run produce the missing current-session snapshot with its true capture time. Verify the dated immutable snapshot and terminal run-health status before expecting the following morning to consume it. Do not manufacture the missed Oct 8 snapshot or misdate a morning collection. GitHub start delays or delays past midnight can still prevent collection and should remain visible as failures/skips; this gate expansion cannot guarantee scheduling availability.
