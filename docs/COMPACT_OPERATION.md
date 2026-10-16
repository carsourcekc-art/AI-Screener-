# Compact operation and recovery

## Current goal and retention policy — 2026-10-15

Read [SCREENER_GOALS.md](SCREENER_GOALS.md) first. Target roughly 500 useful
micro/small/some mid-cap rows daily for 1–7 day and 3–12 month research. Save
useful already-collected records and populated fields even when other fields
are blank. A prompt's field requirements must not delete archived data. Do not
spend excessive requests chasing isolated missing fields.

This supersedes exact Finviz list/filter replication and complete-row-only
requirements. Finviz subscription/API access is excluded. The working research path uses Yahoo discovery, Alpaca bulk histories and Yahoo fallback. TradingView and Nasdaq source trials are documented; a weekly manual starting list remains a backup.

The actual GitHub test saved 500 selected stocks and all 2,574 basic records. It retained incomplete rows: 498 current prices, 459 technical rows and 28 headlines. One optional company-data request stalled; the saved file is correctly marked partial. See [actual run review](RESEARCH_RUN_REVIEW_2026-10-15.md). The optional-request repair passed 712 GitHub tests, 48 subtests and all eight frozen prompts. The same path needs another completed-session run before daily scheduling.


Workflow: Compact Daily Screener. Code pushes run checks only and do not call company-data providers. Manual dispatch offers checks-only, a small live test, or a full live run. Small test discovery still pages the full Yahoo-filtered result, then samples 200 before price-history work and caps detailed candidates at 150. Small-test files are kept under outputs/compact/tests and are never published as the daily CSV. Entry point: python scripts/run_compact.py. No archive/strategy/scoring calls. Fresh discovery90seconds, collector29minutes, stage hardcaps and180second real-progress supervision. No whole-job automatic retry. Live run cache and evidence are saved as artifacts. Run 38699882794 passed required checks, then was canceled during price updates: 1 of 66 batches completed in 3½ minutes on run 38699882794; the 1,200-name capped retry completed only 1 of 30 batches after 2½ minutes and was canceled. Run 38701607876 passed required checks and completed the 200-name test in 12m51s: Yahoo reported 2,573 quote rows; 200 sampled; 199 price rows; 31 daily candidates; 22 CSV rows; status PARTIAL. Yahoo reported 480 HTTP 200 requests and zero rate limits. NewsData had 5 discovery requests and Alpaca 1; 7/31 candidates had headlines (22.6%), 6/22 final rows. News source scope is partial/observed only. SEC Form 4 coverage 54.8%; Insider Transactions output remains blank. This is test-only, not a production universe reduction.

Immutable CSV and complete sidecars publish as one staged directory. SHA256, shape and tickeruniqueness must pass before reuse. Repeatedsame session returnsREUSED_IMMUTABLE and never claimsnewcollection. Source failures and zeroverifiedrows areFAILED; PARTIAL reflects retainedfield/completeness limits, not fabricated data. Coldcache remainsresumable, with atomicprice metadata, per-symboldate checks and run_id/run_attempt cache keys. Actual coldcache interruption contract tested locally.

Schedule transition pending a valid actual compact launch and repeated-session reliability: enable one after-close run with the actual NYSE calendar and 17:15–18:15 ET gate. Holidays/weekends and before-close runs skip. Disable the old broad daily schedule only at that checkpoint; keep its manual entrypoint and data. No daily schedule is enabled yet.

Schedule calendar/DST/holiday/earlyclose fixture is included in test_compact.py and must run in GitHub installeddependency gate. Local13tests:12pass/1calendar-dependency skipped. FullGitHub regression and8frozenchecks passed on21eb21f3214ae42737af2d4315e7a5fb9fd463e8; newestcode checkpending. Three actualdistinct-session reliability runs cannot be claimed until those sessionsoccur.

Recovery: readSCREENER_STATE.json, latest_attempt.json andexactrunURL; inspecthealth/collection counts/cache artifact. Do not restart acceptedfieldaudits or replace priorimmutablefiles. Inspect failedstage before a bounded resume. Stalled orratelimitedsources remainmissing withreason.
