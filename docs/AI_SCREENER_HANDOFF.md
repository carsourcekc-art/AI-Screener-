# Current compact screener checkpoint — October 14, 2026

## Current execution policy — 2026-10-27

The current authorization is limited to code and documentation revisions. Do
not run the screener, call APIs, dispatch workflows or change schedules. For a
future explicitly authorized run, user-facing progress is at most once every
30 minutes, plus immediate handoff, completion or action-required blocker
updates; deterministic logs and checkpoints remain frequent. Wait on actual
agent completion events instead of polling. For Actions, use completion events
when available; otherwise check status no more than once per 30 minutes and
avoid repeated log reads.

Use available actual model controls: up to five Luna low research workers and
request Luna medium for the coordinator. Record actual worker IDs, models and
attempts. Prompts cannot force unavailable model or effort controls. Use a
default model only when permitted and report it accurately. Allow at most
three launch attempts for transient errors; do not retry unsupported controls
unchanged. On worker failure, restart/reassign only pending fields within the
same active run, at most twice, validating checkpoints. The coordinator may
finish serially if tools permit. Never auto-restart or resume an ended run;
resumption requires an explicit run ID. Never mark pending work NOT_FOUND or
claim completion while pending remains.

Start from available source data and research only unresolved fields. Batch
clean evidence with at most 300 words of article text; retain title, URL and
original publication date. Avoid redundant per-weekly-bucket searches. Frozen
strategy prompts, definitions and history stay unchanged.

This current policy supersedes older run-model and progress guidance below;
the remaining dated run notes are historical records.

No valid new CSV yet. Run [38547268268](https://github.com/thedukeryan/AI-Screener-/actions/runs/38547268268) confirmed the graceful news cutoff works: it visited 132 of 338 candidates, marked 206 for the next pass, and continued through insider collection (47 filings saved). It later stopped in advanced fundamentals after 166 seconds with no progress, before CSV creation. Run [38548113200](https://github.com/thedukeryan/AI-Screener-/actions/runs/38548113200) stopped at required tests: 695 passed, but two new timing tests failed. Their clocks are fixed in commit e3823fd. The next compact run [38615561743](https://github.com/thedukeryan/AI-Screener-/actions/runs/38615561743) is queued. Validate its tests, collection, and CSV before enabling any schedule.

Authoritative status: [SCREENER_STATE.json](SCREENER_STATE.json); goal: [SCREENER_GOAL.md](SCREENER_GOAL.md). Preserve reference bytes, accepted calculations, frozen prompts and historical snapshots.

# Current compact screener checkpoint — October 14, 2026

Authoritative status: [SCREENER_STATE.json](SCREENER_STATE.json); goal: [SCREENER_GOAL.md](SCREENER_GOAL.md). Preserve reference bytes, accepted calculations, frozen prompts and historical snapshots. Latest completed run 38536994723 passed 694 tests, 48 subtests and eight frozen prompts, then failed on changing Yahoo discovery totals. No new daily CSV exists. Earlier run 38535466699 saved a 350-row metadata checkpoint (includes errors), then hit the 480-second hard cap. Caches remain saved in Actions.

Latest repairs discard and restart inconsistent discovery once, and stop admitting metadata HTTP at 420 seconds so deferred candidates can be saved and unknown required inputs excluded. Focused local checks: 16 passed, one calendar dependency skip. Run 38540615867 has started from main repair commit eedc1df8eb58080294e4381a35c686dd4709c978. Inspect its actual code, tests and output before reporting success. Compact daily cron remains disabled; four legacy cron entries remain paused. Read the exact next command in state. Older status sections below are historical.

## Latest run and fix — October 14

Run [38540615867](https://github.com/thedukeryan/AI-Screener-/actions/runs/38540615867) passed required tests but produced no CSV: the 480-second verified-news stage alarm intentionally SIGKILLed the collector after 160/328 candidates, including 40 with headlines. This was a collector stage timeout, not a frozen chat. On main, `collectors/keyless_fields.py` now ends the news pass at 420 seconds, labels remaining candidates pending, saves its cursor, and returns partial so later steps can finish. Regression run [38547268268](https://github.com/thedukeryan/AI-Screener-/actions/runs/38547268268) passed required tests including the new partial-news test and is now collecting. No daily CSV exists yet; schedule remains disabled. A separate isolated diagnostic (run 38547231036) recorded 0 verified headlines for a 30-ticker sample (30/30 partial or failed) and incomplete histories for 2 of 6 issuers with filings; see SCREENER_SOURCE_STATUS.csv. This is not full current-universe coverage.

# Current priority and applied news checkpoint — October 14 UTC / October 13 Chicago

Mike's current goal is a compact daily Finviz-style screener. Broad daily archive collection is on hold as a development priority and may become a separate backtest job later. The current scheduled workflow still contains broad collection; no workflow split or pause is deployed yet. Read docs/CONTINUE_HERE_2026-10-14.md for details.

NewsData company queries and Alpaca news now feed the evening original-publisher verifier and rolling four-day ledger on main, merge4c6ac81a3da379b1fca21c5294db130535fd25ed. Final GitHub check38507590358:678tests+31subtests;8frozen prompts; actual30-stock news stage verified15stocks in about19seconds, all explicitly partial coverage. GNews activation retest run38514252817: two HTTP200 responses then HTTP429, noisy JOE matches, zero original publishers verified; remains disabled. Marketaux API worked, but sampled original publisher pages returned403, so verification was blocked and it remains disabled. Provider requests save checkpoints and emit progress. Full daily price collection still hits its165-minute ceiling; no new full daily output or broad reliability is claimed. Read docs/evidence/news_integration_final_2026-10-14.json and docs/evidence/gnews_activation_retest_2026-10-14.json. Preserve accepted fields, frozen strategies and immutable snapshots. Next:design the compact screener's ticker universe, then finish the news and insider inputs. Insider amendment/percentage work remains.


# Latest tested delivery — October13,2026

Connected and GitHub-tested evening source pipeline:666tests+31subtests, eight frozen prompts, real separate-directory collector launch. Cold SEC histories complete7/8; LYTS amendments and ownership percentage remain unresolved. New public news discovery0/30, so existing Yahoo fallback remains. Daily green job skipped overnight collection; no new production snapshot is claimed. Read SOURCE_CONNECTION_2026-10-13.md and CONTINUATION_BACKUP_2026-10-13.txt first. The workspace disconnected after earlier saves; final code was recovered from cached source and verified directly on GitHub. Preserve all source suggestions, accepted fields, frozen strategies, missing-input rules and immutable files. Next: targeted direct-link news API test with secure key, amendment/ownership work and genuinely new daily validation.

# Current connection checkpoint — October 13, 2026

Mike authorized connecting and testing the working keyless pieces. News rolling ledger/issuer discovery, resumable SEC manifests, actual acceptance-time guards and hard request/collector supervision are now connected to production evening code. Existing Yahoo news remains as a fallback because the real30company keyless pilot produced zero automatically verified fresh stories. Four of eight mixed warm/cold insider histories completed; percentage inputs/amendments remain unresolved. Full662tests+31subtests and eight frozen prompts passed. Read [SOURCE_CONNECTION_2026-10-13.md](SOURCE_CONNECTION_2026-10-13.md), which supersedes older statements below saying these components are not deployed. This is not proof of full daily coverage. Current UTC live diagnostic used a new cutoff, never rewrote October9/12 snapshots. GitHub cold-cache verification and one bounded resume are separate results; read their later saved completion record. No API key was needed for this phase. Next news work needs a usable discovery source, not repeated decoder/extractor installation; keep the source inventory and secure-key candidate plan.

# Completed keyless source testing — October 12, 2026

Mike requested actual non-vendor-key tests, multiple agents, a working/failed source list and a recovery backup. Five agent workstreams finished: installed Open News/Google wrappers, public feeds/issuer pages, direct SEC/OpenInsider/edgartools, and newspaper3k/Crawl4AI APIs. Read [KEYLESS_SOURCE_RESULTS_2026-10-12.md](KEYLESS_SOURCE_RESULTS_2026-10-12.md) and [CONTINUATION_BACKUP_2026-10-12.txt](CONTINUATION_BACKUP_2026-10-12.txt) first. They supersede older installed/not-tested labels below.

Direct SEC completed four of eight mixed warm/cold histories; only two had trade activity. All 30 documents for those two independently reconciled. Cold histories, amendments and compatible ownership still block full insider coverage/percentage input. News extraction and original dates worked on known controls; issuer pages and current wire feeds are useful components. Google wrappers and repaired decoder supplied zero completed original-link/date discoveries. Saurav data was stale; OpenInsider returned three 502 responses. Crawl4AI HTTP and newspaper3k actually worked; browser setup and newspaper4k remain incomplete. These are tested components, not a verified complete daily combination.

Eight diagnostic scripts, seven evidence JSON files, five reports, membership fixture and the current source registry are preserved. No new production integration, rolling ledger, watchdog or scheduled output is claimed. Start implementation with bounded supervision, issuer/wire ledger and durable SEC catch-up; use the game plan's validation requirements. No key was needed for this phase. Do not restart the completed inventory after a conversation interruption.

# Approved audit and completion game plan — 2026-10-12

Mike approved coordinated multi-agent research/testing. Read [COMPLETION_GAME_PLAN_2026-10-12.md](COMPLETION_GAME_PLAN_2026-10-12.md) and [FIELD_LIST_PLAIN_2026-10-12.md](FIELD_LIST_PLAIN_2026-10-12.md) first. All362 saved columns audited;109 individually listed main/diagnostic fields and100 helper rows. Fifty primary issues, with further accepted/conditional/source gaps distinguished. Rates are from older241-row validation, not a new production run. Latest committed evening remains October9 two rows; latest green scheduled jobs arrived outside morning window and collected nothing. Thirty-company keyless news discovery:26 successful/four failed searches,178 raw results, four manually verified article examples, zero automatically verified original Google URLs. Newscatcher personal use is allowed; old dependencies/catalog endpoints need adaptation. Warm insider history recovered two issuers, but percentage estimates remain blank due missing ownership. Reviewed research watchdog killed a simulated hung worker in1.005seconds and saved partial output. This phase is audit, bounded research harness and a saved concrete plan; rolling news ledger, keyed adapters, insider background worker and production watchdog are NOT deployed. Proposed next vendor tests need FreeNewsAPI.io/Massive keys stored securely; keyless implementation remains possible. Do not repeat the source inventory or claim code/skipped-run success proves current field coverage. Preserve accepted fields, frozen prompts and immutable snapshots. Evidence and full next steps are linked from the master plan.

# Expanded news source review — 2026-10-12

Read [NEWS_SOURCE_SHORTLIST_2026-10-12.md](NEWS_SOURCE_SHORTLIST_2026-10-12.md) before repeating source research. It preserves Mike's broader API/library list and earlier plugin, SEC and rolling-news suggestions. Small live Google RSS probe returned results for all six companies but included quote pages and an older publisher story with a newer feed date; counts are not verified news coverage. Eulerpool public RSS was empty in two checks; its keyed API remains untested. FreeNewsAPI.io and Massive news are promising documented pilot candidates; keys and actual issuer/date/link coverage remain untested. This checkpoint is research/docs only; rolling ledger, new adapters and automatic plugin handoff are still not deployed.

# Current user priority — news and used insider input (2026-10-12)

Prioritize reliable news for current filtered candidates, persistent four-day headline reuse, brief summaries for initial candidates, and the insider transaction input actually used by V3R18. Exact Finviz matching is not required; reliable sources and explicit definitions remain required. Read [NEWS_AND_INSIDER_SOURCE_PILOT_2026-10-12.md](NEWS_AND_INSIDER_SOURCE_PILOT_2026-10-12.md): connected tools returned useful headlines/SEC-linked insider records but also wrong-company ticker tags; Financial Datasets has zero credits; GDELT probe was throttled. This is tested source research and a proposed two-stage bridge, not a deployed news-ledger/automation implementation. Existing code and snapshots stay intact.

# Latest collection checkpoint — 2026-10-12

Daily-first request policy implemented: retain broad prices/volume, collect detailed fields for every current price candidate plus a stable 500-symbol research cohort, and pace actual Yahoo HTTP starts with shared concurrency/cooldown/retry/research limits. Morning pulls use the same pacing. Full local 604 tests and 31 subtests passed; eight frozen prompts verified. Offline Oct9 replay reduces detail work 4,877 to840 (82.8%) while preserving all241 current members/fields and all available prices/volumes. Local Yahoo remains blocked (two429 responses); cooldown and research stops worked, not a source-access restoration claim. GitHub checks all succeeded (604 tests+31 subtests; eight frozen prompts); its two-symbol live Yahoo probe passed with zero429 responses and measured one-second spacing. The daily workflow reused immutable Oct9 output. The next new full scheduled file remains the coverage/runtime validation step. Exact changes/evidence/limits: [COLLECTION_REQUEST_POLICY_2026-10-12.md](COLLECTION_REQUEST_POLICY_2026-10-12.md).

# Previous recovery checkpoint — 2026-10-12

Interrupted fresh-run repair save recovered. SEC XML/timezone collision and strict provenance JSON serialization are repaired; bounded news priority/retry and Yahoo concurrency changes are also saved. See [FRESH_RUN_REPAIRS_2026-10-12.md](FRESH_RUN_REPAIRS_2026-10-12.md) for exact changes, prior local test results and remaining limits. Live GRC history succeeded; NGVT filing access still failed. GitHub checks and the next genuinely new scheduled file remain the validation steps. Source outages and broad coverage are not claimed solved.

# Latest autonomous checkpoint — 2026-10-09

Start with [FIELD_STATUS_CURRENT.md](FIELD_STATUS_CURRENT.md), the short authoritative status. Quick Ratio and LT Debt/Equity are accepted for daily use with documented source exceptions after a current402-row benchmark. Durable verified insider XML and bounded primary news feeds are integrated; source coverage is still separate from new daily-file verification. Ownership alternatives failed comparison, so existing values remain. Trades is closed from the active backlog; Institutional Transactions precision is deprioritized with its existing column retained. Same-date delayed evening recovery is implemented; morning timing and frozen prompts remain. Exact evidence and remaining limits: [AUTONOMOUS_PROGRESS_2026-10-09.md](AUTONOMOUS_PROGRESS_2026-10-09.md).

## Previous checkpoint — 2026-10-08 (integrated)

Morning snapshot is absent; no Oct8 morning trigger was recorded at investigation. Scheduler retries/reporting are saved and passed CI; its push check explicitly reused immutable Oct7 evening output. Five agent workstreams completed tested implementation: shared news failure/status repair, bounded insider continuation history, three adjusted-close drawdowns, ratio cache recovery and run health. Full integrated local344 tests+31subtests;8 frozen prompts verified. Exact15 touched/additional outputs and remaining fresh-file checks: docs/AUTONOMOUS_PROGRESS_2026-10-08.md. No15-new-accuracy acceptance claim; all previously accepted fields stayclosed. Field commit ec521f0265f512c60b1121053bb67aad9f6f6623 passed both GitHub checks at339+31subtests; daily check reused Oct7, not new data. Final coverage commit d08edb222bb539e64f531d26ad37307a677e31d9 passed Daily run37827972419 at344+31subtests and8 frozen prompts; actual289-row Oct7 reuse coverage report saved under outputs/field_coverage/evening/2026-10-07/37827972419.json with snapshot_is_new=false, not fresh-field validation. Every verified snapshot now automatically writes descriptive counts/source-status/SHA/new-vs-reused under outputs/field_coverage/{kind}/{date}/{run-id}.json; coverage is not numerical accuracy. Nextactionis one genuine new scheduled-output validation, not repeating old comparison/code fixes. Shared collector integrations were reviewed together; no ticker corrections, frozen filter changes or fabricated morning/history data.

## Previous checkpoint history

# Latest autonomous checkpoint — 2026-10-08

User authorized independent agents and automatic continuation toward up to15 field outputs, preserving existing accepted fields and frozen strategies. Authoritative state remains docs/FIELD_WORK_QUEUE.md. Ratio cache recovery is saved; targeted42 tests+13subtests, full local242+27subtests, eight frozen prompts verified. News, insider history, run health and three derived drawdowns are in progress. No morning snapshot exists yet; do not claim CI skips create a fresh daily output.

# AI Screener handoff and task queue

Updated: 2026-10-08 UTC.
Repository: thedukeryan/AI-Screener-.
Recovered baseline inspected at ee7dd8a3bc1285538bbe835dd1edbeda13cad58f.
Four-hour fix applied at 7850525152e8f3dd29e5f2b3b463c148e0e306e7.
This is a recovery checkpoint, not proof every field is independently validated.

Latest checkpoint: **Field batch 8 — October 8, 2026** below. [FIELD_WORK_QUEUE.md](FIELD_WORK_QUEUE.md) remains the authoritative current queue. Archive/settings and new-source live validation remain pending.

## Field batch 8 — October 8, 2026

Current authority: [FIELD_WORK_QUEUE.md](FIELD_WORK_QUEUE.md), not historical unresolved sections below.

Accepted for daily use with documented limits: **Shares Outstanding, Float %, Total Debt/Equity**. These leave the recurring repair list. Shares use listed-security scope and an indirect benchmark, not an independently validated Finviz share-count column. Float % has 260/282 within 1 pp and 22 larger exceptions. Total debt has 248–250/253 broad cutoff agreement but materially weaker precise numerical matching. No output values or filters changed by acceptance.

Quick Ratio broader source comparability remains later; LT fallback needs the next genuinely new output. Their completed process repairs remain completed. News is active: bounded AI-assisted web search verified two current issuer releases and exposed a general legal-name/article-position alias defect, now repaired/tested. No ticker-specific routing or new daily AI web-search integration. Existing dated-headline Gemini digests remain intact.

Details, checksums, source comparisons, limitations and next step: [BATCH_8_RESULTS_2026-10-08.md](BATCH_8_RESULTS_2026-10-08.md). Targeted 39 parser/collector checks and full local 225 tests / 22 subtests passed; full GitHub checks are recorded after saving. Implementation `2ff3a44ceed54496acc5fd73a5ab8c7789f3fe04` is applied on main; both GitHub checks passed, 225 tests and 22 subtests plus eight frozen prompts verified. Eight files read back exactly. Existing Oct7 output skipped unchanged; next-new-output population remains pending.

## Historical checkpoint — October 7 acceptance batch

This section and docs/LOCKED_FIELDS_2026-10-04.md supersede older unresolved-field lists below and in historical reports.

- Market Cap is accepted for its screening purpose; minor differences are tolerated. No separate perfection task.
- Batch 1 closed five fields using already saved source comparisons: EPS Growth This Year 55/58; EPS Next Q 56/58; EPS Growth Quarter Over Quarter 51/52 (reported quarterly year-over-year growth despite legacy header); Beta 252/266 within 0.05; After-Hours Change 9/10 within 0.004 percentage point. No fresh provider requests or repeated tests were needed.
- Known source-date, fiscal-period and minority-value exceptions remain disclosed in the lock and original reports; they do not keep these fields open for ordinary daily use. Current estimates must not be used as historical consensus.
- Quick Ratio parked: the saved 13/13 passing sample validates only eligible SEC fallback candidates, not most existing values. Other failed candidate repairs are not treated as defects in retained accepted providers.
- Five-year high/low and percent-distance implementation is complete and saved with this checkpoint. Dedicated date/schema cache rejects lifetime or prior-session extremes; explicit historical request window ends at the snapshot date. Legacy four headers remain compatible, with period/extreme-date metadata. Fourteen collector tests and nine unchanged four-hour tests pass. Live full-snapshot confirmation remains separate, not an unfinished calculation task. See docs/FIVE_YEAR_RANGES.md.
- Work in batches of five; save results after each completed task. Set difficult tasks aside and continue. User-facing reports show only newly accepted/fixed fields and current blockers, never repeat the entire backlog unless requested.
- Output-save fix is applied with this checkpoint: always back up generated data/outputs/state as a 30-day Actions artifact; commit only after successful prior steps; fetch/rebase before non-force push, with one race retry. Same-file conflicts stop rather than overwrite. Local git simulations passed concurrent documentation and immutable-snapshot conflict cases. October 7's previously lost output is still unavailable; no recovery is claimed. Full automatic validation remains pending.

## Operating instructions for every future worker

- Read this file and docs/CONVERSATION_SETUP.md first.
- Preserve frozen strategies, morning/evening separation and immutable snapshots.
- Daily operation must not require Finviz. No ticker-specific value overrides.
- Preserve accepted fields; only reopen a proven general source/calculation defect.
- Use GPT-6 Luna for bounded evidence collection, tests and precisely specified implementation.
- Use GPT-6.1 Sol for ambiguous definitions, prioritization and final review.
- Two independent Luna workers initially; do not give both workers the same task or file edits.
- Short task briefs and compact results; do not copy complete chat history or print full API/log payloads.
- Historical progress guidance is superseded by the current policy at the top of this file.
- Save each finished task's code, validation and next step to GitHub before moving on.
- One diagnosed retry per failed operation. Record persistent blockers and continue independent work.
- Do not repeat passed checks unless code changed, a check failed, or a new concern warrants it.
- Never treat field coverage, a successful workflow, or mocked tests as proof of field accuracy.
- Unknown values remain missing; report source status rather than fabricate a value.
- Concurrent existing conversations must not independently edit the same production files.

## Verified recovered changes

- Change #2 is applied: Float % checks reject impossible values and SEC insider transactions respect filing/as-of dates and the 180-day window. Trades candidate was removed; amendment deduplication was deferred to avoid dropping legitimate matching rows.
- Changes #3–#9 are applied. Gemini now summarizes the collector's existing dated headlines in the optional evening path; later changes replaced reliance on a separate Alpha Vantage article set.
- Small live Gemini smoke runs 37597474961 and 37597520382 succeeded on October 7. This verifies those samples, not a complete new scheduled snapshot.
- The October 6 full CSV (281 rows) predates Gemini changes. Its SKIPPED digest status does not establish that the updated path is broken.
- Documentation correction #10 is now merged as 85822b4089d322db0060e98313179776f5727619. The status note correctly records automatic Gemini integration and outstanding full-snapshot validation.
- No complete original transcript is available here. Unsaved local/chat-only work may still be missing. Do not pretend it was recovered.

## Field status

### Accepted for daily use; preserve

Shares Float; Short Interest; Short Float; Short Ratio; EPS Surprise; Revenue Surprise % (notes also call it Revenue Surprise); Gross Margin; Operating Margin; EV/EBITDA; Analyst Recom (notes call it Analyst Recommendation); Performance (Week), Performance (Month), Performance (Quarter), Performance (Half Year), Performance (YTD), Performance (Year); After-Hours Close; After-Hours Volume; Market Cap; EPS Growth This Year; EPS Next Q; EPS Growth Quarter Over Quarter; Beta; After-Hours Change.
Authority: docs/LOCKED_FIELDS_2026-10-04.md.
Acceptance means close enough in tested comparisons, not every ticker verified.

Core Price, Change, Volume, Average Volume, Relative Volume, Gap, Average True Range, moving averages and 52-week ranges are reported broadly populated in the prior export; this recovery pass has not independently revalidated their definitions.

### Completed but not fully validated

- Daily Digest / News Evidence JSON / Daily Digest AI Status: Gemini implementation and bounded live sample checks complete; first post-change full scheduled snapshot still needs evidence.
- Float %: impossible-value guard complete; share-class/share-count denominator correctness unresolved.
- SEC insider dates: filtering complete; ownership-change estimates and aggregation unresolved.

### Partly working or still under review

- Performance (4 Hours): guarded completed-bar calculation is now applied (change #11, 7850525152e8f3dd29e5f2b3b463c148e0e306e7). Reuses Yahoo 5-minute bars within the target NYSE calendar session, compares completed close timestamps four hours apart with at most five minutes baseline staleness, and excludes unfinished/after-hours bars and invalid prices. Adds Performance (4 Hours) Status, Performance (4 Hours) Endpoint Timestamp and Performance (4 Hours) Baseline Timestamp. Nine focused production-helper tests plus syntax passed; ten adjacent collector tests passed during development. Full scheduled snapshot and broad provider comparison remain unverified. No extra four-hour scheduled price downloads were added.
- Shares Outstanding / Float %: general denominator issues remain. Market Cap is accepted for screening by the user's October 7 instruction; minor share-class/vendor differences are no longer an open task.
- Quick Ratio: SEC fallback exists; review current implementation/evidence before labeling it empty.
- LT Debt/Equity: prior export 36/281; input coverage and definition unresolved.
- After-Hours Volume and After-Hours Change are accepted: Oct7 SIP volume coverage 275/289 and saved 10/10 within 1%. Missing rows remain missing; no more minor-difference tuning.
- All-Time High / From All-Time High % / All-Time Low / From All-Time Low %: five-year implementation complete and tested. Legacy names retained for consumers; All-Time High/Low Period explicitly labels the rolling window. Dedicated cache, snapshot-boundary requests, positive finite prices and available short-listing history are implemented. Full-run source confirmation pending.
- News Title / News URL / News Published At / News Title 2 / News Title 3: prior coverage 88/281, 88/281, 88/281, 33/281, 11/281. Source-limited coverage is distinct from pipeline failure.
- Insider Ownership / Institutional Ownership: values exist; bases and aggregation not fully validated.
- Institutional Transactions % Est: prior export 37/281; quarter alignment unresolved.

### Empty or no validated dependable implementation

- Trades: prior export 0/281; rejected Alpaca candidate must not be restored without evidence.
- Insider Transactions % Est / Insider Transactions % Basis: prior export 0/281.
- Latest insider transaction date/type/name/relation: reported empty in prior export; exact output names must be read from current schema before implementation.
- Insider 180-day counts/shares/value: data reported for only 7/281; exact names and coverage require current schema.
- News Status: blank in pre-change export; assess post-change export before repairing.

## Retained validation and rejected approaches

- docs/TESTED_FIELD_ENRICHMENT_2026-10-01.md: float 60/60; revenue surprise 58/58 comparable; annual EPS growth 55/58; EPS surprise 54/58; Short Float 60/60; Short Ratio 59/60 within 5%; EPS Next Q 56/58; quarterly EPS growth 51/52; gross margin 56/56; operating margin 58/60; EV/EBITDA 42/45.
- Two bank operating-margin replacements withheld after failed comparisons.
- docs/FIELD_FIX_VERIFICATION_2026-09-30.md: 10 regression tests passed; source requests bounded; fixes include YTD baseline, debt/equity units, SEC TTM sales and news/date filtering.
- Nasdaq after-hours volume replacement rejected because source volumes did not establish equivalence.
- Do not tune conflicting providers to force a Finviz match.
- A successful workflow that has no scheduled task due or skips a duplicate snapshot is not end-to-end validation.
- 68-date historical archive reported in saved artifacts: 48 development / 10 validation / 10 blind. GitHub replay unfinished; archive itself not retrieved during this checkpoint.

## Assigned queue

| Task | Model/owner | Status | Completion evidence |
|---|---|---|---|
| Recover shared checkpoint and task rules | Sol / coordinator | Complete | Initial checkpoint 6826a65635e6deb868c232efa462e104fc4b9b1a committed and read back |
| Verify new evening snapshot and Gemini/status fields | Luna / run_verification; Sol review | Blocked: October 7 collection was not saved remotely | Run 37689072212 completed collection but its output push was rejected; no artifact exists. Latest accessible full CSV remains October 6. Counts and four-hour row validation unavailable |
| Inspect four-hour and five-year implementations; define minimal fixes | Luna / field_triage | Complete | collectors/smcolab_extended.py uses Yahoo 5-minute closes for four-hour return with no baseline-gap check; lifetime cache cannot expire five-year extremes |
| Correct outdated status documentation | Luna / field_triage | Complete | Change #10 merged as 85822b4089d322db0060e98313179776f5727619, docs only, read back verified |
| Implement agreed bounded calculations | Luna / run_verification; Sol review | Four-hour and five-year fixes applied and tested | Change #11 merged at 7850525152e8f3dd29e5f2b3b463c148e0e306e7; nine focused tests pass. Source records calendar session and completed close times. Full snapshot check pending; five-year ranges and date/schema cache added in October 7 batch, 14 collector tests passed |
| Resolve difficult ownership/share-class/financial definitions | Sol with Luna evidence | Queued | General rule plus sample evidence; unresolved blockers explicit |
| Final scheduled validation and checkpoint | Luna evidence / Sol review | Bounded check completed; full validation blocked | October 7 check recorded run 37689072212 save failure and unavailable new CSV. No collection rerun or replacement automation; see verification checkpoint below |

Do not mark queued work complete without saved evidence. Update this queue after each task.

## Next automatic verification

The next true evening cron is October 7 at 16:30 America/Chicago (21:30Z); Actions may delay it. Auto-dispatch accepts evening 16:15–17:15 Chicago. A one-time verification task is scheduled for 17:15 Chicago, using one bounded Luna evidence worker. Check four-hour status/value/endpoints/baseline gaps in addition to Gemini statuses/evidence. Do not manually rerun full collection or rewrite existing snapshots.

Group 1 recovery and status correction are complete. Group 2 bounded four-hour repair is applied. Remaining ownership/share-count/financial tasks, Trades, backtest replay and full-run validation remain in the queue; none is claimed complete.

## Evening verification checkpoint — October 7, 2026

Checked at 22:12 UTC (17:12 America/Chicago); one bounded GPT-6 Luna evidence worker, coordinator review. Only this handoff was updated; no production code, accepted fields, strategies, snapshots or provider data were changed.

- Latest screener run: [37689072212](https://github.com/thedukeryan/AI-Screener-/actions/runs/37689072212), push/bootstrap event, commit 7850525152e8f3dd29e5f2b3b463c148e0e306e7. Job 113024308844: code/strategy checks and Run screener succeeded; Commit immutable outputs failed.
- Log at 21:30:43Z reports `Saved data/snapshots/evening/2026-10-07_evening_full.csv`; the runner created a local output commit. At 21:30:45Z, `main -> main (fetch first)` was rejected because the remote contained newer work. This is evidence of a full bootstrap collection, not a successful new scheduled collection or remotely preserved output.
- Intended snapshot: `data/snapshots/evening/2026-10-07_evening_full.csv`. It is absent from the inspected remote tree; run artifacts count is zero. Latest accessible immutable full snapshot: `data/snapshots/evening/2026-10-06_evening_full.csv`. No October 7-or-later full CSV is available to inspect.
- Latest visible scheduled run [37681456675](https://github.com/thedukeryan/AI-Screener-/actions/runs/37681456675) succeeded but logged `No scheduled task at 2026-10-07T16:22:40.389057-04:00` (15:22 Chicago); it did not collect. No later evening scheduled run appears in the inspected latest run list. Passing Quick Enrichment Verification 37689072270 and Gemini smoke runs 37597474961 / 37597520382 remain focused tests/sample-provider evidence, not full scheduled snapshot validation.

| Requested check on new full snapshot | Verified result |
|---|---|
| Daily Digest AI Status counts | Unavailable: new CSV was not saved remotely; do not infer from older rows |
| News Status counts | Unavailable for the same reason |
| News Evidence JSON populated/empty/valid counts | Unavailable for the same reason |
| Performance (4 Hours) values and Status counts | Unavailable for the same reason |
| Performance (4 Hours) Endpoint Timestamp / Baseline Timestamp | Unable to check completed regular-session prices, same-session timestamps, 240–245-minute intervals or useful missing-value statuses without the new CSV |

Remaining blocker: recover/preserve the October 7 output if obtainable without replacing its immutable contents, and resolve the output-save conflict in the build conversation before claiming reliable automatic operation. Then verify an accessible new full scheduled evening CSV and its exact status counts/timestamps. This check stopped without collection reruns, provider downloads, repeated retries or a new automation. Full Gemini/four-hour validation remains pending; prior tests and accepted fields remain unchanged.

## Batch 1 implementation and saving checkpoint

Five accepted fields and Market Cap are locked in the acceptance register. Five-year ranges and the output-save repair are published atomically with this checkpoint. No full collection was manually rerun; the existing workflow may start its normal push-triggered verification/bootstrap path. Frozen strategies and existing snapshots were not changed.

Tests: 14 actual collector-function/source-sample tests, 9 adjacent four-hour tests, collector compilation, workflow YAML parse, and 2 local git save-race scenarios passed. The git test script is tests/test_git_save_race.sh. No new live Yahoo or full-universe comparison was performed. Unknown live behavior remains a verification task rather than reopening completed code or accepted fields.

Next batch candidates: Quick Ratio, Total Debt/Equity, After-Hours Volume, Float %, Shares Outstanding. Park candidates lacking adequate saved evidence; prioritize accessible full-run verification of news and four-hour timestamps when output becomes available.

Post-save verification: Quick Enrichment Verification [37697686279](https://github.com/thedukeryan/AI-Screener-/actions/runs/37697686279) completed successfully for commit 1535886fdceaf7bbd4d5107b607036968b36753b, including the full code/strategy test step and bounded live-source check. Daily Automated Screener [37697686228](https://github.com/thedukeryan/AI-Screener-/actions/runs/37697686228) passed its code/strategy checks and was collecting at the final inspection. Its new output and save step are not yet verified. No further full collection was launched manually.

## User clarification — October 7, 19:01 Chicago

All future field repairs must fix reusable source selection, dates, units, denominators, or calculations. Do not add named-ticker branches, per-ticker overrides, or extend ticker-specific allowlists. Test tickers are examples, not production routing rules.

Audit found older ticker-specific handling: WTTR/CRCT share-class policies in collectors/sec_share_snapshots.py and LFCR fiscal-transition routing in collectors/smcolab_extended.py. These use actual filing data rather than hardcoded output values, but their routing is still ticker-specific. They predate batch 1 and must not be represented as universal fixes. Park generalizing this legacy handling as a process-level task; do not blindly remove it or reopen accepted fields solely for minority differences.

Batch 1 is applied on main, not merely prepared: acceptance register commits plus production five-year/save fixes at 1535886fdceaf7bbd4d5107b607036968b36753b. Five accepted fields required status locks, not new code. Group related fields by shared source/process, aiming around five per progress report, rather than forcing separate fixes/tests/downloads per field. Save each completed independent change promptly.

Historical model recommendation, superseded by the current model policy at the top of this file: use actual available controls and report the model that ran.

## New full-snapshot verification — October 7 batch 2

Run 37697686228 completed successfully after the output-save fix. The Oct7 CSV is now saved remotely at data/snapshots/evening/2026-10-07_evening_full.csv, blob 1318dfc3a604f20549a788b8072528d642d97951, 289 rows. This supersedes the earlier unavailable-output blocker; the old failed run's contents were not recovered or rewritten.

- Batch2 coverage: Quick Ratio 286/289, Total Debt/Equity 260/289, After-Hours Volume 275/289, Float % 286/289, Shares Outstanding 289/289. Coverage is not accuracy acceptance.
- Performance (4 Hours): 281 OK, 7 BASELINE_TOO_OLD, 1 ENDPOINT_PRICE_INVALID. All OK endpoints are Oct7 16:00 Eastern; baselines are 12:00 or 11:55, gaps 240–245 minutes. All 8 rejected rows have missing return values. Full-snapshot timestamp/status validation is complete; no Finviz equivalence is asserted.
- All 289 range rows explicitly identify a 2021-10-07 to 2026-10-07 rolling window, with available data covering those dates. The implemented period is present in actual output.
- News Evidence JSON parses on all 289 rows; 118 have evidence, 171 are empty. News Status is EXISTING_SOURCE 118 / NO_QUALIFYING_NEWS 171.
- Daily Digest AI Status: AI_INPUT_LIMIT 118 / NO_QUALIFYING_NEWS 171. The old small smoke checks did not cover >100 news-bearing tickers. The provider stage rejects the whole batch above MAX_GEMINI_TICKERS=100, so this snapshot has no generated Gemini summaries. General bounded chunking is being repaired; do not call Daily Digest finished until validated.

## Batch 2 completion checkpoint — October 7

See docs/BATCH_2_RESULTS_2026-10-07.md. After-Hours Volume accepted and saved in the lock. Quick Ratio, Total Debt/Equity, Float % and Shares Outstanding are explicitly parked with their evidence gaps; no ticker-specific repairs were added. Avoid treating parked fields as repeated easy tasks.

The Daily Digest all-input rejection is repaired in src/screener/news_digest.py with bounded character/ticker chunks, max four provider requests, per-ticker error/skip status and independent success retention. Ten local provider-mocked tests pass. Actual large-batch live summaries remain pending; the preserved Oct7 CSV still correctly records the old AI_INPUT_LIMIT. No immutable snapshots or frozen strategies were changed.

Full-run four-hour timestamp/status verification and five-year period-output verification are complete on the saved Oct7 CSV; unknown Finviz equivalence and individual source-price accuracy are not claimed. Output-save failure is resolved for this new run, and artifacts provide an additional fallback. This supersedes prior unavailable-output and pending-full-snapshot statements above.

Post-batch2 automatic validation: [37708230339](https://github.com/thedukeryan/AI-Screener-/actions/runs/37708230339) succeeded on c0bf3e4ab56b1cc2a99ef1145684408218813b73. Full suite: 82 tests and 19 subtests passed in 5.78 seconds; frozen prompt verification passed. Collection correctly logged that the immutable Oct7 evening snapshot already exists and skipped duplicate collection. This successful run validates code/tests and duplicate preservation, not live summaries with the revised chunking. That remains a next-new-output check. Batch2 code, accepted volume lock, evidence report and handoff are applied on main.

## Future data design review — October 7, 22:06 request

Read-only production audit and recommendations saved in docs/FUTURE_DATA_PLAN.md. No filters, columns, strategies or collection behavior changed. Proposed next priority is real configurable collection plus a broad dated archive and separate unchanged current strategy views; existing filtered CSVs and rolling cache do not preserve all future candidates. Optional missing fields need not block current deployment, but Insider Transactions is a direct R18 dependency and Shares Outstanding an upstream cap/float dependency. The current Finviz attachment was not available; do not pretend a new accuracy comparison occurred. Review proposed plan before implementing new universe/archiving changes.

## Latest user clarification and evidence — October 8 UTC

This section supersedes the prior attachment-unavailable statement. User uploaded 107Smuni.csv (297 rows, 72 columns) and the exact current Finviz filter URL. Review saved in docs/FINVIZ_COMPARISON_2026-10-07.md; revised practical settings/archive proposal in docs/FUTURE_DATA_PLAN.md. Documentation only; production settings, working columns, strategies, providers and immutable snapshots unchanged.

- Preserve every working field. Park sourcing/perfection of optional hard fields; do not delete columns or imply they are useless for unspecified future strategies.
- 283 matched tickers: Price 283/283 equal at cents; Shares Float 280/283 within 1% (or 1,000 shares) after explicit millions conversion. Shares Float stays accepted.
- Four-hour return only 18/276 within 0.10 percentage point. Earlier completed-bar/timestamp validation remains valid but did not prove Finviz equivalence. Prioritize general baseline/window/source-definition evidence; unknown upload capture time prevents a cause verdict. No ticker patches.
- Quick Ratio 67/269 within stated tolerance; Total Debt/Equity 212/253; LT Debt/Equity 8/24; Float % 232/280. These stay parked with evidence. Upload lacks Shares Outstanding; no direct check.
- User's full archive plus screened daily file understanding is correct. Current full.csv is filtered; proposed architecture must capture before selection. Keep original strategy view and add a broader daily test view, since universe changes alter percentile rankings/picks.
- Concrete proposed broader daily settings: cap $25M–$25B; no Week/Month/RVOL/float cuts; initially retain USA, NASDAQ/NYSE, price above $2 and average volume above 100K. Broad archive must not inherit these selection cuts. These values were proposed, not approved or applied.
- Real easy settings require code wiring and versioned cache invalidation: current declared config is not consumed by runtime collector. Save effective settings with each file.
- Historical prices/volume/technical inputs can usually be backfilled. A complete historical 72-field replay is not implemented; old estimates/float/ownership/news need dated sources, and financials require filing-date controls. Archive coverage is not recoverable from today's values.
- Next recommended five deliverables: four-hour definition evidence; effective settings/cache wiring; broad pre-filter archive; broader separate daily test export; dated settings/source/history preservation. Next true new digest output is still a separate live validation task. Optional ratios are not blockers.

## Archive/settings build — October 8, 2026 (Chicago)

The user authorized the next batch with “Continue.” This checkpoint supersedes the preceding proposal-only statements. Code/config are implemented, tested and published with this checkpoint; live broad-universe output remains to be verified on the next new evening session. Existing dated snapshots, frozen prompts/strategy formulas and their original numerical current-profile settings are preserved.

Completed five deliverables:
1. Effective settings: config/system.json now controls current and expanded cuts through src/screener/profiles.py. Monthly positivity is explicit; null removes an optional cut. Validation, supported exchange/country policy, source/schema/profile hashing and per-session universe-cache identity prevent stale filtered universes after settings changes.
2. Broad capture: Nasdaq Trader exchange/security candidates are gathered without numeric cap/price/volume/float/RVOL/performance cuts. Current Yahoo-prefilter membership is recorded separately, not used to shrink the archive. Security-type/name exclusions remain the existing supported scope; unknown/foreign issuer candidates are retained with flags and excluded from USA daily views when known.
3. Current file: original threshold rules, current prefilter gating and staged float checks remain the production view. The current file alone goes to existing pick calculations; expanded/archive rows never enter production ranks. Existing capture/pick files are reused without provider requests or overwrites.
4. Expanded file: data/snapshots/expanded/YYYY-MM-DD_evening_expanded.csv uses $25M–$25B, keeps price >$2 and average volume >100K, and removes Week/Month/RVOL/float cuts. It is separate research data; no expanded picks are promoted.
5. Recovery/replay data: data/archives/evening/YYYY-MM-DD/manifest.json points to immutable compressed source/security/price/technical/full captures, original effective settings, timestamps, source cache dates, profile hashes, exclusions, field coverage and checksums. Missing/short-history stocks remain recorded. scripts/export_archive_view.py creates a research view from saved data using original or changed settings without provider downloads.

News handling: existing four-call Gemini budget retained. Current candidates get priority over newer research-only headlines; available raw dated evidence remains archived for all collected rows. Provider-limited summaries remain explicitly missing/limited. No new ticker-specific corrections or source rules added.

Verification: 106 tests and 19 subtests passed; 8 frozen prompt files verified; changed Python modules compiled. Tests cover actual collector broad-universe and price-capture branches, current boundary/missing rules, wider negative-performance selection, archive security completeness, checksum/immutability guards, offline changed-filter export, current-only pick routing and interrupted-output recovery. Existing strategy regression tests pass. One old source-slicing test was changed to execute the same actual statements by AST after they moved into a branch; its float assertion remains intact.

Four-hour decision: the noon-to-close completed-bar calculation remains unchanged. Different Finviz windows can produce different valid values. Comparison mismatch is not a demonstrated error and is no longer an archive-build blocker. Reopen only an actual process defect, not a request to force matching values.

Live limits: broader first-run runtime and source coverage are not yet measured; no duplicate Oct7 collection or past-file rewriting was launched. Next new evening run must confirm saved archive/expanded/current row counts, COMPLETE manifest/checksums, source coverage, digest statuses and preserved current pick routing. Morning production continues using the current evening file; this build adds evening archives, not full independent broad morning snapshots. Separate split/dividend history, delisting outcomes and 7–90-session outcome tracking are future work, not claimed complete.

Usage and exact paths: docs/DAILY_ARCHIVE_AND_FILTERS.md. Optional financial/share-percentage perfection stays parked; working fields are retained.

Post-save validation: implementation commit e6e58e870ebab626efbd9b698968d271d46307d2 is applied on main. Daily Automated Screener [37732633631](https://github.com/thedukeryan/AI-Screener-/actions/runs/37732633631) and Quick Enrichment Verification [37732633635](https://github.com/thedukeryan/AI-Screener-/actions/runs/37732633635) both succeeded. Daily job logs confirm 106 tests and 19 subtests passed in 4.02 seconds, 8 frozen prompt files verified, and the existing immutable Oct7 evening snapshot was skipped. All 13 changed/new files were read back; config/system.json also matched exact blob 355eddb8afad63735ebd00d73b159252be0af932. This validates code/integration checks and existing-file preservation, not a new broad live archive. No new full provider run was manually dispatched.

## Field batch 3 — October 8, 2026

The user explicitly requested continuing the existing-field repair/addition batches alongside the archive work. docs/FIELD_WORK_QUEUE.md is now the authoritative current queue; its Later rows remain retained future tasks, not deleted or falsely completed. Group shared processes, normally 3–5 fields, and do not allow future features to displace repairs. See docs/BATCH_3_RESULTS_2026-10-08.md for evidence.

Implemented Average Dollar Volume (20D) and ATR % from existing target-session daily bars; final collector headers retain both. All working fields/frozen strategies remain preserved. SEC Form4 fetch strips its HTML display stylesheet prefix for raw XML, accepts optional namespaces, rejects invalid/missing documents without partial aggregates, and uses insider cache schema 3. No ticker-specific production routing or values added.

Insider Transactions is still open: bounded raw/display requests confirmed the source defect, actual raw SEC fixture parses, and an ALGT sample fetched two raw filings before a third timed out; missing result was preserved. This is a process repair, not population/accuracy acceptance. Definition, complete history/amendments and access/budget issues remain in the queue. Next new scheduled current output is required for population evidence; do not regenerate Oct7.

Local validation: 110 tests and 22 subtests passed; eight frozen prompt files verified; collector compiled. Saved-fixture derived values recorded for Sept29, clearly distinct from fresh live data. Archive/settings and revised full-batch digest still await the next new evening session.

Post-save verification: implementation commit 71d28dbf3f5113f4eda85148de654776b30aaf7e is applied on main. Daily Automated Screener [37737333668](https://github.com/thedukeryan/AI-Screener-/actions/runs/37737333668) and Quick Enrichment Verification [37737333728](https://github.com/thedukeryan/AI-Screener-/actions/runs/37737333728) both succeeded. Daily logs confirm 110 tests and 22 subtests passed in 7.24 seconds, eight frozen prompts verified, and immutable Oct7 evening file skipped. Seven changed/new files read back exactly. New daily-column/insider population and broad archive/digest live evidence remain pending, not established by CI.

## Field batch 4 — October 8, 2026

Five existing fields reviewed: Shares Outstanding, Float %, Insider Ownership, Insider Ownership Source, Institutional Ownership. See docs/BATCH_4_RESULTS_2026-10-08.md. Source attribution is completed/tested; ownership percentages remain intact and numeric broad accuracy locks are not claimed. Parked is later, not removed. Do not rerun the same comparisons without new process evidence.

General repairs: SEC outstanding-share fallback excludes weighted-average EPS denominators and uses dated instant facts with evidence; unidentified legacy share-cache values cannot hide the fix while other facts remain cached. TradingView current listed shares pair with the exact accepted float from one response; explicit float denominator/source and reviewed SEC quarter/class basis remain consistent. No new ticker routing or accepted Market Cap/Shares Float change. Ownership source/basis/retrieval metadata derives from actual matching inputs independently of SEC transaction availability. Institutional source metadata is added; missing holder-report dates are disclosed, not fabricated. Insider cache schema 4 additionally validates its ownership/shares input basis so changed denominators cannot reuse old derived estimates.

Evidence: Oct7 ownership both 289/289 populated, but only 106/283 insider and 23/283 institutional within 0.5 pp. Oct8 bounded two-call research scanner probe supplies 286 pairs; actual helper replay has 288/289 valid floats (was 286/289), 238/282 within 0.5 pp and 260/282 within 1 pp; one impossible pair stays missing. Market Cap, Shares Float, prices and both ownership values preserved. These are research-source checks, not production past-file edits. Eighteen direct Finviz quote checks unavailable; indirect denominator comparison is explicitly not independent Shares Outstanding evidence.

Validation: full local 118 tests plus 22 subtests passed; added saved-probe regression passed separately (119 checked tests total), changed modules compile, eight frozen prompts verified. Source fixture retains complete probe/selected baseline/benchmark for reproducible checks. Latest real full output remains Oct7; do not duplicate or overwrite it. The next new session must validate new metadata, schema-4 insider population and previous archive/digest/derived-field live checks.

Post-save verification: implementation cc907b30a347fcc71e0eba0b4387a3a55cae531a is applied on main. Daily Automated Screener [37739963751](https://github.com/thedukeryan/AI-Screener-/actions/runs/37739963751) and Quick Enrichment Verification [37739963990](https://github.com/thedukeryan/AI-Screener-/actions/runs/37739963990) both succeeded. Daily logs confirm 119 tests and 22 subtests passed in 8.32 seconds, eight frozen prompts verified, and immutable Oct7 evening file skipped. Nine files read back exactly. This confirms code/integration checks, not next-session live population.


## Field batch 5 — October 8, 2026

Shared five-field insider calculation batch completed/tested; see docs/BATCH_5_RESULTS_2026-10-08.md and the authoritative docs/FIELD_WORK_QUEUE.md. Counts, net shares and net value no longer invent zeros from missing amounts, unknown classes, conflicting directions, incomplete indices or ambiguous amendments. Valid side/count evidence survives missing prices. Duplicate accessions are fetched once; identical legitimate transaction lines remain distinct. Verified derivative/exercise-only histories get zero P/S counts rather than unparsed status. Finite/plausible percentage inputs and positive implied baseline are required; percentage basis discloses scope/date uncertainty and no longer claims Finviz equivalence. All canonical headers and frozen strategy behavior remain retained, with no new ticker-specific routing or values or provider-call/budget expansion.

Form 4/A original-line reconciliation is safely parked, not solved. Older SEC submission pages overlapping as-of windows are flagged incomplete, not falsely zero. Source access/filing limits and ownership-change comparability remain separate later tasks. Insider cache schema 5 invalidates pre-repair results and retains ownership/shares input matching; other caches unaffected.

Local validation: 151 tests plus 22 subtests passed; collector compiled; eight frozen prompts verified. Actual-function and real raw-XML fixture checks are process evidence, not live population/Finviz accuracy. Latest true full output remains Oct7 and must not be overwritten. The next new evening session checks one insider family population task, alongside pending archive/digest/new-field evidence.

Next batch: Institutional Transactions % Est / Institutional Transactions Source. Do not repeat the closed insider calculation batch or accepted-field comparisons without a new defect/evidence. Save every independent batch to GitHub with this checkpoint and the queue.


Post-save verification: implementation 4af725e249c06c49ea786026c00e1062305818ee is applied on main. Daily Automated Screener [37762232892](https://github.com/thedukeryan/AI-Screener-/actions/runs/37762232892) and Quick Enrichment Verification [37762232991](https://github.com/thedukeryan/AI-Screener-/actions/runs/37762232991) both succeeded. Daily logs confirm 151 tests and 22 subtests passed in 9.48 seconds, eight frozen prompts verified, and immutable Oct7 evening snapshot skipped. Seven changed/new files read back exactly. This is code/integration verification, not next-session population or Finviz percentage acceptance.


## Field batch 6 — October 8, 2026

Institutional Transactions % Est / Institutional Transactions Source shared calculation and attribution tasks are implemented/tested; see docs/BATCH_6_RESULTS_2026-10-08.md and the current docs/FIELD_WORK_QUEUE.md. Removed magnitude-based percent-unit guessing; enforce finite amounts, recoverable implied prior positions and one valid report date; invalid rows are never a silent subset. Known raw pctChange fractions and explicit percentage strings have explicit units. Verified duplicate records collapse; conflicting holder duplicates remain unavailable. Empty/unavailable source is not zero activity. Canonical output remains a labeled listed-holder sample; total institutional ownership change/filing availability and historical reconstruction are not established. Added Basis/Status/Report Date/Holder Count/Retrieved At metadata.

Field-specific advanced-cache schema 1 saves raw holder inputs for no-request rechecks. Fresh legacy entries refresh the institutional source alone, retaining cached revenue/debt facts; no ticker-specific values/routing, filter changes or frozen strategy edits. Failed refreshes do not erase unrelated accepted values. Internal raw tables are kept out of CSVs.

Evidence: saved Oct7 27/289 populated, 26 Finviz comparisons, only 1 within 0.5 pp / 4 within 1 pp; median absolute gap 6.3499 pp, max120.3991 pp. Inputs retained under docs/evidence/batch6_institutional_comparison_2026-10-08.json. One 35-second-capped live FTK Yahoo probe was rate limited (HTTP429), no rows; stopped without retries. No fresh numeric accuracy or coverage acceptance. Numeric total-ownership comparability remains a later source task, separate from closed process fixes.

Local validation: 181 tests plus 22 subtests passed, including 30 new helper/actual collector/cache/header checks. Both changed modules compile; eight frozen prompts verified. Do not overwrite Oct7. Next new output checks institutional statuses/cache migration and previous insider/archive/digest evidence once. Next existing-field batch: Quick Ratio, Total Debt/Equity, LT Debt/Equity; park any blocked item instead of repeating old comparisons.


Post-save verification: implementation 58516bdd33323a26f8967f5d320e26c8cfc182f0 is applied on main. Daily Automated Screener [37771977410](https://github.com/thedukeryan/AI-Screener-/actions/runs/37771977410) and Quick Enrichment Verification [37771977311](https://github.com/thedukeryan/AI-Screener-/actions/runs/37771977311) both succeeded. Daily logs confirm 181 tests and 22 subtests passed in 8.67 seconds, eight frozen prompts verified, and the immutable Oct7 evening snapshot skipped. Seven changed/new files read back exactly. Passing CI confirms code/integration, not live institutional sample population or Finviz accuracy acceptance.


## Field batch 7 — October 8, 2026

Quick Ratio and the two debt/equity fields reviewed; shared process repairs implemented/tested. See docs/BATCH_7_RESULTS_2026-10-08.md and authoritative docs/FIELD_WORK_QUEUE.md. SEC Quick Ratio validates finite/conflict/date/accession/component consistency and rechecks cached components without refetching. Existing 13 source-backed samples still pass; broad Quick Ratio comparability remains later. Yahoo LT ratio selects latest eligible dated quarter rather than first column; invalid/stale/future and conflicting data remain unavailable; known aliases record scope. New missing-only SEC LongTermDebtNoncurrent/StockholdersEquity candidate uses facts already downloaded and preserves existing finite LT ratios.

Total Debt/Equity numeric values and tested Yahoo /100 versus FMP ratio units stay intact. Quick/total retained source/basis/retrieval provenance is attributed only from matching inputs, with mixed selected per-field provider explicitly unverified. LT source/basis/status/period/retrieval columns retained. Ratio-specific cache schema1 saves raw balance-sheet inputs; all four institutional/ratio cache-refresh combinations preserve unrelated revenue, data and unrequested source inputs. No new issuer routing/values or live calls; old SEC caches without LT facts wait for normal refresh.

Validation: 210 tests plus22 subtests passed, 29 new ratio/actual cache process checks. Collector/modules compile and eight frozen prompts unchanged. Existing broad comparisons Quick67/269, total212/253 and LT8/24 are retained, not rerun or falsely accepted. Next new evening output checks ratio metadata/period/cache migration/available fallback population with existing pending live checks; October7 is not overwritten.

Next additions: Maximum Drawdown (20D), (63D), (126D) using existing daily closes. Keep the remaining hard source/comparability tasks retained in the queue. Do not recycle completed ratio calculations into unfinished field batches.


Post-save verification: implementation fd219ee30328cbbcaba7c31b74adc3844c6f7cd3 is applied on main. Daily Automated Screener [37775072767](https://github.com/thedukeryan/AI-Screener-/actions/runs/37775072767) and Quick Enrichment Verification [37775072660](https://github.com/thedukeryan/AI-Screener-/actions/runs/37775072660) both succeeded. Daily logs confirm 210 tests and 22 subtests passed in 8.88 seconds, eight frozen prompts verified, and immutable Oct7 evening snapshot skipped. Eight changed/new files read back exactly. These checks establish code/integration, not next-session live population or broad numeric acceptance.



