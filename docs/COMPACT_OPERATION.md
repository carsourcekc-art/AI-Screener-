# Compact operation and recovery

Workflow: Compact Daily Screener,45min total incl setup/tests. Daily entrypoint python scripts/run_compact.py; no archive/strategy/scoring calls. Fresh discovery90seconds, collector29minutes, stage hardcaps and180second real-progress supervision. No whole-job automatic retry. Failure/cache/evidence artifact is saved by always steps.

Immutable CSV and complete sidecars publish as one staged directory. SHA256, shape and tickeruniqueness must pass before reuse. Repeatedsame session returnsREUSED_IMMUTABLE and never claimsnewcollection. Source failures and zeroverifiedrows areFAILED; PARTIAL reflects retainedfield/completeness limits, not fabricated data. Coldcache remainsresumable, with atomicprice metadata, per-symboldate checks and run_id/run_attempt cache keys. Actual coldcache interruption contract tested locally.

Schedule transition pending a valid actual compact launch: enable cron30 21,22 * * 1-5, with actualNYSEcalendar+17:15–18:15ET gate. Exactlyone dailyUTC alternative fits eitherclockoffset. Holidays/weekends and beforeclose skip. Earlyclose sessions still runafterclose. Disable old DailyAutomatedScreener schedule atthat same checkpoint; keepits push/manualentrypoints/code/old data. No schedule is changed yet and norunning archive job interrupted.

Schedule calendar/DST/holiday/earlyclose fixture is included in test_compact.py and must run in GitHub installeddependency gate. Local13tests:12pass/1calendar-dependency skipped. FullGitHub regression and8frozenchecks passed on21eb21f3214ae42737af2d4315e7a5fb9fd463e8; newestcode checkpending. Three actualdistinct-session reliability runs cannot be claimed until those sessionsoccur.

Recovery: readSCREENER_STATE.json, latest_attempt.json andexactrunURL; inspecthealth/collection counts/cache artifact. Do not restart acceptedfieldaudits or replace priorimmutablefiles. Inspect failedstage before a bounded resume. Stalled orratelimitedsources remainmissing withreason.
