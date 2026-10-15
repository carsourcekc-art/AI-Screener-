# Compact operation and recovery

Workflow: Compact Daily Screener. Code pushes run checks only and do not call company-data providers. Manual dispatch offers checks-only, a small live test capped at 150 later-stage candidates, or a full live run. Small-test files are kept under outputs/compact/tests and are never published as the daily CSV. Entry point: python scripts/run_compact.py. No archive/strategy/scoring calls. Fresh discovery90seconds, collector29minutes, stage hardcaps and180second real-progress supervision. No whole-job automatic retry. Live run cache and evidence are saved as artifacts.

Immutable CSV and complete sidecars publish as one staged directory. SHA256, shape and tickeruniqueness must pass before reuse. Repeatedsame session returnsREUSED_IMMUTABLE and never claimsnewcollection. Source failures and zeroverifiedrows areFAILED; PARTIAL reflects retainedfield/completeness limits, not fabricated data. Coldcache remainsresumable, with atomicprice metadata, per-symboldate checks and run_id/run_attempt cache keys. Actual coldcache interruption contract tested locally.

Schedule transition pending a valid actual compact launch and repeated-session reliability: enable one after-close run with the actual NYSE calendar and 17:15–18:15 ET gate. Holidays/weekends and before-close runs skip. Disable the old broad daily schedule only at that checkpoint; keep its manual entrypoint and data. No daily schedule is enabled yet.

Schedule calendar/DST/holiday/earlyclose fixture is included in test_compact.py and must run in GitHub installeddependency gate. Local13tests:12pass/1calendar-dependency skipped. FullGitHub regression and8frozenchecks passed on21eb21f3214ae42737af2d4315e7a5fb9fd463e8; newestcode checkpending. Three actualdistinct-session reliability runs cannot be claimed until those sessionsoccur.

Recovery: readSCREENER_STATE.json, latest_attempt.json andexactrunURL; inspecthealth/collection counts/cache artifact. Do not restart acceptedfieldaudits or replace priorimmutablefiles. Inspect failedstage before a bounded resume. Stalled orratelimitedsources remainmissing withreason.
