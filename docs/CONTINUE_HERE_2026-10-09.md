# Continue here — October9,2026

Process fixes are saved and verified. Do not restart accepted fields or patch
individual tickers. Preserve all working columns, frozen prompts and filters.

## Saved code and successful checks

- Batches23/24: be52c9874358cebb586d980bf69dc7c4d98ea95f.
- Batch25: 5480b1a506347a3dce02563f4c794c59a2ccc0ca.
- Daily: https://github.com/thedukeryan/AI-Screener-/actions/runs/37965210118
- Quick: https://github.com/thedukeryan/AI-Screener-/actions/runs/37965210141
- Both:574 tests+31subtests. SEC runner indices/XML:3/3 verifiedHTTP200.
- All9 published batch25 blobs verified;3 exact critical file readbacks.
- Daily used actual5480b1a checkout and reused immutable October8 output.
  Reuse validates save/race behavior, not new field population.

Implemented: shared SEC request pacing; cache validation/retry and clearer
failure flags; verified late XML retained before time-budget failure; bounded
late current five-year recovery; queued checkout refresh before collection.
No daily AI calls or individual ticker corrections were added.

## Accepted and set aside

Quick Ratio and LT Debt/Equity practical accuracy accepted with documented
source exceptions. Prior accepted fields remain closed; five-year replaces
all-time semantics. Trades and Institutional Transactions estimate precision
are out of active work; their existing columns and values remain.
See FIELD_STATUS_CURRENT.md for the authoritative short status.

## Real source evidence and limits

October8 final file:375 rows. Five-year current histories all hit logged Yahoo
rate limits;3297 wider archive tickers succeeded. Subsequent25-symbol live
retry recovered0. Availability remains open despite the accepted definition.

Actual cold insider collector saved9 verified XMLs across3 current issuers.
All3 histories remained incomplete; no partial numerical totals were released.
Local and GitHub SEC probes succeeded, so do not claim universal SEC blocking
or that pacing explains every original generic failure. Partial corrections,
complex amendment chains and complete ownership estimates remain limited.

## Next batch

1. Inspect the next genuinely new saved collection and its actual code SHA,
   coverage report and logs. Never alter October7/October8 immutable snapshots.
2. Check five-year high/low/date population; insider totals and explicit failure
   flags; news recovery; Total Debt/Equity coverage (October8:241/375).
3. Group remaining work by shared cause. Resolve easy coverage/process problems
   first, preserving accepted values and incomplete-history honesty.
4. Insider/Institutional Ownership accuracy and broader news completeness stay
   active. Low-value precision work stays set aside unless strategy use changes.

## Evidence

- evidence/batch25_github_verification_2026-10-09.json
- evidence/batch23_insider_live_process_2026-10-09.json
- evidence/batch23_sec_access_github_2026-10-09.json
- evidence/batch23_runtime_rate_limits_2026-10-09.json
- evidence/batch23_five_year_live_recovery_2026-10-09.json
- BATCH_25_SHARED_SEC_PACING_2026-10-09.md

Latest automated health-only commits may follow the code commit; build on latest
main and preserve them. Documentation-only checkpoint commits do not retrigger
collection. The next new daily file supplies population evidence still missing.
