# Connected source results — October 13, 2026

Evening source connections are saved and tested. News coverage is still insufficient; insider histories improved substantially. Preserve the existing Yahoo fallback. No new production snapshot or repaired insider percentage is claimed.

## Measured result

| Item | Result |
|---|---|
| Final GitHub tests | 666 passed plus 31 subtests; all eight frozen prompts unchanged |
| Actual collector launch | Verified from its separate working directory before price collection |
| Cold insider sample | Seven of eight histories complete: two quiet, five with transaction activity |
| Unfinished insider history | LYTS requires amendment reconciliation |
| Insider percentage | Compatible ownership inputs remain unresolved; old ownership was not treated as current |
| New public news discovery | Zero verified fresh articles for thirty companies |
| Existing news | Yahoo fallback retained alongside new public sources |
| Fresh daily file | Still needs a genuinely new scheduled run, then three-session reliability validation |

Code commit: d50c886519376185ecc316314b31faccdf0dfab3. Final source check: https://github.com/thedukeryan/AI-Screener-/actions/runs/38365928373 . Quick verification38365928396 and daily window check38365928372 also succeeded. The daily window check skipped overnight collection; green does not mean a new file exists.

The final cold pilot took 83.607 seconds. News made 115 actual hops, with 113 completed, 10 HTTP errors and 2 worker errors. Every company still had incomplete observed-source coverage. SEC made 102 calls, all completed, and warm-up saved 92 XML documents. The final report is saved at docs/evidence/keyless_connection_github_final_2026-10-13.json.

## Connected behavior

- All currently marked evening candidates get issuer/wire/rolling-news checks, including rows with cached valid stories. Research-only names do not spend Yahoo news calls.
- Verified headlines persist across days, expire after four days, keep original publisher URLs/dates, and still allow discovery of newer adverse stories.
- SEC XML/index/manifest checkpoints survive partial runs, rotate unfinished issuer work and reuse the same cutoff-specific index. Complete counts are withheld when history or amendment validation is incomplete.
- Explicit timezone-aware acceptance times exclude later same-day filings; uncertain availability stays missing. Raw retention is210days with512MiB/20000file limits.
- New HTTP requests have eight-second maximum wall limits, process cleanup, request caps, pacing and failure stops. Whole evening collection has30second heartbeats, real progress, a180second stall stop and165minute ceiling. Warning loops do not reset progress.
- The long workflow no longer retries the whole run twice. Code pushes respect actual collection windows.
- Cached expired stories no longer retain expired catalyst flags. Larger existing observed counts survive three-slot display limits, with a minimum-count basis stated.
- Legal suffix normalization preserves Co when it belongs to the company brand.

## Individual new diagnostic fields

| Exact field | Meaning |
|---|---|
| News Keyless Status | Checked, incomplete, failed or unchecked source work |
| News Coverage Scope | Explicitly limited to observed sources |
| News Keyless Pending | Source work not completed within limits |
| News Publication Cutoff UTC | Latest allowed original publication time |
| News Enriched At UTC | Actual enrichment collection time |
| News Count Basis | Minimum observed count; retains larger existing source count |

Morning retains its existing previous-evening detailed-field behavior; no new morning insider polling was added. Frozen selection rules and immutable old files remain intact.

## Remaining work

1. News needs a discovery source returning usable original links. More extractors will not fix zero discovery. Next targeted candidates remain FreeNewsAPI.io/Massive, requiring keys stored securely in GitHub; no account entitlement or vendor adapter is assumed.
2. Reconcile real LYTS-style amendments and separately validate compatible insider ownership/share denominators before releasing the percentage field.
3. Measure a new full scheduled snapshot and three distinct sessions for coverage, elapsed time, failures and continuation. These source tests are not full daily reliability validation.
4. Preserve accepted fields and use the individual field audit for other gaps; do not reopen everything for small Finviz differences.

## Continuity

The workspace disconnected after the first code and evidence were already saved. Final changes were reconstructed from cached source and tested on GitHub, including the real launch path. No unobserved local test result was claimed. The first code was61e965cc58d5a628db85a23050454bf57299a7ea; the final tested code isd50c886519376185ecc316314b31faccdf0dfab3.

Local initial coverage and worker import/DNS failures remain in earlier saved evidence. A local insider-only continuation failed once at its ticker-map request; no successful local resume was claimed. Focused resume tests prove no repeat XML/index pulls, and the cold GitHub run proves real complete recovery.

Read CONTINUATION_BACKUP_2026-10-13.txt for this result plus the complete earlier suggestions, sources, individual field list and plan. All original source ideas remain tracked in NEWS_SOURCE_SHORTLIST_2026-10-12.md. No API key was needed for the completed keyless phase.
