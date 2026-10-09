# Current field status — October 9, 2026

This short file is the recovery starting point. It supersedes older unresolved lists. Preserve all previously accepted fields, every working column, frozen prompts and strategy filters. Correct the shared process; never patch ticker values.

## Closed in this pass

- **Quick Ratio:** accepted for daily screening with source exceptions. Current 402-row Finviz comparison: 356 eligible dated candidates, all 356 within the reference's two-decimal rounding. These cover 95.4% of finite reference values. Prefer validated TradingView values; retain existing providers for ineligible candidates.
- **LT Debt/Equity:** accepted for daily screening with source exceptions. 359 eligible dated candidates; 357 match rounding, all 359 within max(0.01, 5%). The two exceptions differ by less than 0.1%. Eligible coverage is 96.0% of finite reference values. All 373 available source ratios match debt/shareholders-equity components. Preserve fallback values when eligibility fails.
- **Trades:** closed from the active backlog as low value. Current strategies do not use it. Preserve the column and behavior; revisit only for a specific strategy use.

The ratio source acceptance is based on a current, date-aligned capture. New production-file population is a separate operational check, not an unresolved source search. Total Debt/Equity and other accepted fields remain unchanged.

## Still active

- **Insider Ownership:** current alternatives do not demonstrate adequate accuracy. Preserve existing values; do not relabel the nonfloat complement as insiders.
- **Institutional Ownership:** tested Nasdaq and Zacks aggregates disagree materially. Complete holdings, dates and denominator scope remain needed; another mismatching provider is not a solution.
- **Insider Transactions % Est:** preserve the existing R18 input and its explicit estimate basis. Exact total ownership-change equivalence remains unverified.
- **Insider amendments / complete histories:** the prefetch rejection above20 filings is now fixed. A complete history may contain up to150 filings, while each pass remains limited to20 new XML requests,20 seconds per issuer and90 seconds per stage. Validated cached documents do not spend the download allowance. A25-document actual-collector test completes over20+5 new requests, then zero; incomplete passes release no totals. A live22-filing index verifies the larger planning path. Batch21 now integrates strictly verified full restatements only after complete whole-window resolution, with no continuation pages. Real filing-family linkage is proved at a historical cutoff; actual current/whole-issuer coverage remains unverified. Partial corrections, amendment chains, histories above150, evictions/access failures and broad daily population remain limits. See batch20.
- **News headline completeness:** deterministic public-feed and issuer-RSS recovery is implemented and live tested from corporate websites. It recovered dated JOE/DSGR releases, with no ticker mappings or daily AI calls. Budget is two shared requests plus at most30 issuer requests, reserved for missing final selections. Existing selected-company enrichment now retains its already returned website for legacy fundamental-cache gaps (batch22), with no extra information calls. Coverage remains limited; next fresh output measures actual recovery.

**Institutional Transactions % Est** is retained as the existing dated holder-sample estimate but moved out of active precision work. No frozen strategy uses it, and tested sources cannot reconstruct complete current/prior aggregate ownership. Reopen when a strategy needs it or a verified general source becomes available. Its values, metadata and column are preserved.

## Latest runtime repair — batches23/24

The October8 daily file was genuinely collected and saved:375 rows. Quick Ratio
has358 values; LT Debt/Equity345. Maximum Drawdown20D/63D, Average Dollar Volume20D
and ATR% have375 values; Drawdown126D has372. These are population checks, not
new accuracy claims. Insider aggregates and all six five-year outputs were blank.

Every current ticker appears in the original job's Yahoo rate-limit failures;
3297 archive tickers succeeded later. Batch23 adds one limited late retry for
missing current five-year histories, preserving exact dates and existing values.
The actual collector→archive→daily CSV process passes offline verification. A
new25-symbol live check was still rate-limited and recovered zero; availability
and next-new-file coverage remain open. Definitions stay accepted.

Batch23 also rejects malformed fresh CIK caches, retries unknown/failed insider
aggregates, preserves verified data and promotes fresh statuses over old failed
placeholders. Mapping, HTTP, JSON and processing failures have distinct flags.
The original375 generic insider failures were not enough to identify their root
cause. Three bounded SEC checks succeeded locally; a new GitHub-runner probe
will distinguish actual runner access. No numerical insider fill is claimed.

Queued run37903551470 failed while saving a second October8 capture from an old
checkout; the first saved outputs remain intact. Batch24 fast-forwards to latest
saved main before gating/collection, records the actual source SHA and reuses
published immutable outputs. Startup divergence and final conflicts remain
refused. No archived snapshot is overwritten.

Full local validation:550 tests+31subtests, changed Python compiles and all eight
frozen prompts unchanged. Save/remote verification checkpoints follow. A replay
of October8 cannot verify new-code population; inspect the next genuinely new
collection. Total Debt/Equity missing coverage (241/375) remains an operational
follow-up without reopening accepted source accuracy. Ownership accuracy and
headline coverage keep their existing source work; accepted fields stay closed.

See BATCH_23_RUNTIME_RECOVERY_2026-10-09.md,
BATCH_24_QUEUED_OUTPUT_REUSE_2026-10-09.md and
FIELD_STATUS_FRESH_RUN_2026-10-09.md for the exact field list and evidence.

## Confirmed follow-through and batch25

Batches23/24 saved at be52c9874358cebb586d980bf69dc7c4d98ea95f. GitHub Quick and
Daily verification succeeded (550 tests+31subtests); all three actual-runner SEC
probes returnedHTTP200/verified data. Daily startup reused the immutable October8
file without recollection. This closes the demonstrated queued-save race, not
fresh-field population.

The actual insider collector downloaded/saved nine checked XMLs across three
cold issuers, but all windows remained incomplete within20 seconds; no partial
totals were released. Batch25 now shares one8-starts/second SEC gate and retains
verified late XML before signaling timeout. Existing issuer/stage limits and
working values remain unchanged. Next actually new production collection checks
full-window population. Yahoo's live five-year rate limits remain unresolved.

Batch25 full local validation: **574 tests + 31 subtests** passed; changed
production modules compile and all eight frozen prompts remain unchanged.
Publication and remote verification follow in the next saved checkpoint.
