# TradingView daily screener operating instructions (2026-12-31)

**MANDATORY:** First read [TRADINGVIEW_OPERATING_LOCK.md](TRADINGVIEW_OPERATING_LOCK.md). It records the current exact settings, verified run evidence, protected file hashes, and rollback instructions. It takes priority over older TradingView notes. Do not start a run or change protected settings without specific current user approval; preserve the existing automatic daily schedule.

Read this section before touching either screener. It applies specifically to the two TradingView daily workflows; older research/Finviz instructions apply only to their own workflows. A is the active primary TradingView daily screener. B is temporarily paused on the user's explicit request on 2026-12-30; do not resume it without permission or change either original schedule.

| Repository | Repository ID | TradingView workflow | Primary / backup (Central) | Drive folder under TradingView Screener |
| --- | --- | --- | --- | --- |
| carsourcekc-art/AI-Screener- | 1388342834 | .github/workflows/tradingview_weekly.yml | 8:23 PM / 9:47 PM weekdays | daily |
| carsourcekc-art/Screener- | 1429288559 | .github/workflows/daily.yml | 8:30 PM / 10:07 PM weekdays | daily_screener |

December 31 update: TradingView A only has the approved 193-column schema. ClinicalTrials.gov and SEC EDGAR plus supplemental public RSS collection are isolated from the core pipeline. Use the assigned Central trading date only. Compare clinical versions internally; prior data must never populate new event columns. Preserve the 179 original fields, original rolling catalyst counts, and archived history. Unavailable sources are recorded separately and must not stop the core run. ACCESS Newswire has no verified public RSS endpoint; no bypass or paid replacement. See the field definitions and operating lock for limitations. No fresh workflow has been authorized or started.

December 31 SEC hardening: TradingView A supplemental SEC only, one sequential client at five requests per second, two-second pause each 25 calls, Retry-After and bounded retries, slow to one per second after 429, stop on 401/403 or exhausted retry, 180-second SEC budget and source receipt diagnostics. Do not use IP rotation or treat partial coverage as no events. Six isolated offline tests passed; no live workflow started. Rollback branch backup/before-sec-pacing-2026-12-31. See operating lock.

December 31 isolated newswire comparison: tradingview_wire_comparison.yml remains manual-only; wire_probe.py is now approved for the supplemental production call as noted below. Date-filtered bulk, no key, no ticker filters; compare direct Business Wire sample with aggregated Business Wire, publish only a test artifact. Five offline checks passed. Initial test run 52949458541 queued; one-time push trigger removed, manual-only comparison remains. User subsequently approved activation alongside direct feeds; do not replace direct feeds without new approval. See operating lock.

December 31 approved PressReleaseFeed activation: A only. Keep direct Business Wire, GlobeNewswire and PR Newswire RSS; bulk supplements the existing eight corporate fields with same-day filtering, stable Business Wire ID deduplication, local ticker/issuer matching and independent error handling. Initial live comparison yielded 162 articles in two bulk pages across two identified publishers; PR and Globe publisher coverage not verified. No schema or workflow changes. Ten isolated offline checks passed; full production run unverified. Backup: backup/before-pressreleasefeed-activation-2026-12-31. See operating lock.

Both repositories are public; no paid Actions, API or other services are authorized. AI-Screener also contains separate legacy/Finviz workflows; do not mistake them for TradingView or alter them as part of TradingView maintenance. Main branches only. Do not use the old owner thedukeryan. Verify repository ID, workflow path, current commit and any active run before editing. Standalone automatic runs normally depend on DAILY_SCREENER_ENABLED=true. B is currently held by the extra `&& github.event_name != 'schedule'` guard; manual access is preserved. To resume B with approval, remove only that guard and its pause comment or restore the workflow from `backup/before-pause-2026-12-30` in B. A's new news must match the Central publication date of the assigned trading session; preserve the existing historical archive as baseline and preserve the original 179 columns; the approved December 31 extension adds 14 columns for a total of 193. The new receipt records actual added title, URL, publisher and publication date counts. All 49 offline tests passed. A rollback branch: `backup/before-daily-news-2026-12-30`. The 4:40 AM December 30 test had no observed scheduled run and was removed after its due time; the exact original workflow blob `97de5b39cfb3e71d5fe5b2d457006f3434d4a2c5` was restored. A run 52707600700 was a delayed regular scheduled event, not the 1:56 test. B run 52692408446 was a push-triggered recovery, not scheduled. See the operating lock for verified saved data. Keep both screeners' existing data collection, field schema, stock filters, schedules, manual modes, saved data and history separate. Do not change the requested model.

Drive: Both TradingView workflows use the existing Google Apps Script gateway "TradingView Screener Private Drive Delivery", deployed version 2 on 2026-12-30. GitHub OIDC (id-token: write) is the runner's authorization, not ChatGPT's connected Drive app. The gateway validates the signed repository ID, exact workflow, and main branch; it accepts public/private visibility for these exact identities and routes each to its own folder. Preserve the gateway endpoint, audience, OAuth authorization, folder mapping and checksum verification. Do not create rclone keys, new secrets or a new gateway by default. The endpoint is configured in weekly_tradingview/github/drive_oidc_endpoint.txt (AI) and drive_oidc_endpoint.txt (standalone). Never print tokens or secrets. The Drive root is owned by the existing Midwest Armory account.

Manual recovery is the default run type. Smoke only checks access; storage_check (standalone) / drive_probe (AI) checks Drive authorization. A scheduled or recovery run uses the prior calendar date before 6 AM Central, skips nontrading days and avoids repeating completed snapshots. Restore verified releases or same-session checkpoints; retry delivery from saved data rather than recollecting. Preserve bounded request pacing, Retry-After, exponential backoff with jitter, and saved checkpoints for TradingView news. A 429 is a provider issue, distinct from a Drive or GitHub startup error. Do not add parallel runners without approval. AI universe filters: NASDAQ, NYSE, AMEX; minimum $0.50 price, $250,000 average daily dollar volume and $10 million market cap. Standalone retains its separate existing universe logic. Do not copy one set of filters into the other without approval. Preserve A's 193-column TradingView schema (179 originals plus 14 approved catalyst fields) and news title, publisher, URL and date.

Verification on 2026-12-30: AI Drive write/checksum test run 52691818189 passed 47 tests; standalone Drive write/checksum run 52691768918 passed 15 tests. Actual test files were independently located in both correct Drive folders. Standalone full capture 52691972587 reached news but stopped at HTTP 429; checkpoint artifact 18216192281 (Dec 29). The standalone recovery run 52692408446 later succeeded and verified Drive, but was triggered by a push, not a schedule. Actual A scheduled run 52707600700 delivered Dec 29 results at 2:58 AM Central. Read the operating lock for the actual trigger and receipt evidence. A successful access/connection test is not a complete screener run. Confirm the exact date, stocks/fields, news status, GitHub archive, and Drive checksum/delivery receipt. Never change unrelated workflows or billing settings to repair a failure.

Any repair must be narrow, based on current failure evidence, and reversible. Avoid interrupting active runs. Keep user updates concise, distinguish tested facts from assumptions, and report exact run links and results. If a new change is requested, update these instructions only after verifying the new state.



December 31 news reliability and compact receipt repair: see the latest operating lock section. A only; preserve current Cloudflare dispatch and held native cron, all 193 fields, filters, Drive and archived news. Daily news coverage is not comparable to December 29 historical coverage. Bulk query uses documented UTC seconds and isolated publisher fallback on first HTTP400. No extra TradingView requests; feed diagnostics distinguish out-of-date cards from no-result and failed requests. Compact display only, no raw JSON; no live run authorized. Rollback backup/before-news-summary-repair-2026-12-31.


## January 1 2027 diagnostic checklist (A only)

User-approved priorities: (1) measure every empty/low-fill column and failed source; prefer existing TradingView fields, then targeted Finviz only for missing columns and other verified free alternatives; (2) choose one to three genuinely additive bulk news sources; (3) reduce runtime without reducing reliability. Use one isolated diagnostic workflow and batch independent, low-risk fixes only after reviewing measured evidence. No production changes, additional schedules, paid usage, or rate-limit evasion. The diagnostic reads saved daily GitHub CSVs and probes a small sample; it never writes to Drive or publishes screener data. One-time initial diagnostic run 53213597449 was observed in progress; remove only that diagnostic's temporary push trigger after it started, retain manual access. Backup branch backup/before-source-diagnostic-2027-01-01 at 19735c77c54fcef4705ab0243e757089905002f3. See weekly_tradingview/diagnostics/README.md. Production workflow remains 4dcff4ad3762299feae1203664718b000f934212 and field mapping remains 7f1056a38e76fda80ff065f03faf39933792568e. Results are not yet verified.

## Approved compact daily results page, December 31 2026

TradingView A only. Home contains exactly the run and saved results links. TRADINGVIEW_RESULTS.md shows one row per trading date, separate direct GitHub daily CSV downloads for Nano Mid and Large Mega (Unresolved when present), ticker count, news ticker fill and expandable receipt, issues and Drive links. Historical rows use the six actual verified December receipts; daily downloads are explicitly pending until the next normal collection completes the export. No screener is launched by this change.

The optional post-collection step `daily_results.py` uses already saved, checksum-verified monthly CSVs and run history; validates the trading date, snapshot ID, receipt column order, row totals and downloaded file checksum. Daily filenames are stable and kept alongside monthly release assets; existing monthly recovery, release markers, Drive authentication and paths remain intact. Prior month backfill is attempted from the existing verified state on the next normal run, without recollection. The step has a 12-minute limit and continue-on-error so a display problem cannot change the collection result. Failed collection attempts are shown in the date details without replacing an existing saved row. No new scheduled trigger or paid service. No other repository or workflow is changed.

Rollback: backup/before-compact-daily-results-2026-12-31 at 7398360d80d208c957f17b35d5afb7ab1dad8cbd. Restore only the two pages, remove the optional post-collection step and its collect ID, and remove the new display script if desired. Preserve all newer collection code and saved assets. Do not restore old data or schedules. Offline Python compilation and a simulated two-group export passed, including historical header preservation, counts, download checksum and generated links. Direct daily exports and automatic refresh have not been exercised by a new live run.

---

# Historical legacy and research workflow instructions

# Screener operating instructions

## Current execution policy — 2026-10-27

The current user authorized code and documentation revisions only. Do not run
the screener, call its APIs, dispatch workflows, or create/change schedules.
This dated rule overrides older run authorization prose below for this task.
For any later live run, act only on a new explicit user request and follow the
current source, run-state and handoff rules.

During an authorized future run, send user-facing progress at most once every
30 minutes, plus an immediate handoff, completion, or action-required blocker
update. Keep deterministic logs and checkpoints frequent. Use actual
event-driven agent completion/wait events; do not poll agents. For GitHub
Actions, use a completion event when available; otherwise read status no more
than once per 30 minutes and do not repeatedly fetch logs.

Use actual model controls only. When available, use up to five Luna low
research workers and request Luna medium for the coordinator; record actual
model, worker IDs and attempts. Call agent controls directly when exposed; they may be outside the plugin registry.
Prompts cannot create missing controls or
change the current model. Fall back to the default model only when permitted,
and report what actually ran. Make at most three launch attempts for transient
launch errors; do not repeat unsupported controls unchanged. For worker
failures, restart/reassign only pending fields in the same active run, at most
twice, and validate the checkpoint. Never turn PENDING into NOT_FOUND or claim
completion while pending work remains. After bounded worker retries, the
coordinator may finish serially if tools permit. Never auto-restart or resume
an ended run; resuming requires an explicit run ID.

Use source data first. Research only unresolved fields, batch clean evidence
with no more than 300 words of article text, and retain title, URL and original
publication date. Do not repeat searches redundantly by weekly bucket. Frozen
strategy prompts, definitions and history remain unchanged.

## Current setup authorization and execution scope — 2026-10-25

The user authorized a verified source backup, bounded source samples and code
repairs. This does not authorize a new full 500-row run, a paid API, a new
credential or any schedule. Use the current dated setup report and
docs/RUN_FULL_SCREENER.txt for the repaired launch and completion procedure.

The old account pre-step error in run 39484731640 is historical evidence from
the former owner. It does not establish that the current owner's Actions
execution is blocked. Current Actions, provider and secret-backed Gemini
execution remain unverified until an authorized bounded test proves them.
Never retrieve or print secret values. Code backups contain Git history and
files, not account settings or GitHub secrets.

The active ChatGPT coordinator owns the whole authorized run: inspect state,
start or resume one source job, supervise separate Luna low research chunks,
merge verified evidence, request Gemini summaries of all supplied verified
news, publish and read back both CSVs, then deliver a download and measured
counts. Do not require routine user continuation between chunks. Persist each
phase and each <=20-ticker chunk. A saved prompt cannot guarantee a replacement
conversation after a chat limit; saved checkpoints define the next action.

Gemini summarizes supplied evidence only. Preserve valid existing summaries;
for missing summaries, auto prefers available Gemini and then verified
ChatGPT/Luna evidence bound after restoring valid same-run digest checkpoints. Neither Gemini nor a fallback may invent a source or
perform unrecorded research. Research/source failure, not researched,
no qualifying result and unresolved candidate remain distinct.

## Current status and precedence — 2026-10-21

For status and next action, trust `docs/SCREENER_STATE.json`, the latest saved
run receipt and committed outputs, then the current dated sections of these
instructions. Undated or earlier dated execution statements below are
historical context and must not override newer verified state. Run
39392576802 is `COMPLETE_WITH_GAPS` (500 rows; 79 accepted additions; 146
current-news rows; 429 earnings dates; 8 source errors; 146 missing digests),
verified at `ef34716e66703a20b5b2fd26f224fcbc76a9846e`. Historical certification
is incomplete (314 observation times unknown). Daily schedules are paused.
News/history and reviewed-digest repairs are implemented and verified offline; no new live run is authorized.

“Run my github screener” authorizes one new 500-row collection only after state
confirms there is no unfinished run or hold. “Continue” or “finish” resumes the
saved run at its next incomplete step and never recollects stocks. Follow
`docs/RUN_FULL_SCREENER.txt`; do not ask again for authorization already given
by the user's explicit start request. If neither request is present, do offline
work only. In all cases, keep moving through the saved research/checkpoint,
reviewed import, optional digest and verification steps without asking for
routine continuation.

The reviewed ChatGPT digest fallback and revised news schema passed offline
validation. See docs/NEWS_HISTORY_AND_FINISH_REPAIR_2026-10-21.md for the
943-test/125-subtest receipt. Live providers and unattended execution remain unproved. New news uses 0–7 days for News Title, then separate
8–14/15–21/22–28 day buckets: `News 2w`, `News 3w`, `News 4w`, each with
matching `Date` and `Days Old` columns (`News 2w Date`, `News 2w Days Old`,
etc.). Dates are MM/DD/YY, ages Nd. Use the saved New York cutoff and keep
evidence URLs in history. One genuine 28-day query may cover multiple buckets;
classify each finding by its original publication date without duplicating
the story or inventing calls. Do not rewrite older four-day run contracts or
frozen strategy prompts/config hashes during migration.

GitHub Actions run `39484731640` failed before its first step. The signed-in UI
reported recent failed account payments or a spending limit; which one is not
established. Do not repeat an identical Actions launch while this blocker is
unchanged, and do not alter billing/payment settings automatically. Local
finish/import plus the working GitHub file connector remains the recovery path
when saved inputs are present. This is a historical failure under the former owner; current account execution
must be checked separately when a run is authorized. Offline passes do not
establish live or unattended readiness.

Read docs/RESEARCH_SOURCE_QUALITY.md for current source receipts, safe schema
repairs, required version2 research checks and local completion fallback.
The coordinator supplies workers the exact assigned rows, source window,
schema and available file/tool paths. Specialists need the relevant procedure
and assignment; do not reread unrelated full-run history in every20-row turn.
Automatically continue the next saved chunk without asking the user.

For any full screener run, start or resume docs/RUN_FULL_SCREENER.txt and read
docs/FULL_RUN_PROCEDURE.md, docs/SCREENER_GOALS.md and docs/SCREENER_STATE.json.

The full run requires GitHub sources/APIs, ChatGPT web/eligible installed
plugins, reviewed missing-field imports, the chosen provider for missing digests, and
verified final files saved in GitHub. A successful source job is only phase one.
Never label that source-only dataset a completed combined test.

Check the active run ID and saved queue/log before starting another source
workflow. Resume interrupted ChatGPT work; do not repeat collection to finish it.
Record batches, evidence, actual plugin calls, next steps and final file paths
in the same run and shared state. Preserve original snapshots, existing useful
values, selected ticker rows, field definitions and frozen strategies.

Preparation/code changes do not authorize a live run. Respect user holds.
Keep automatic schedules disabled unless the user explicitly re-enables them.
Use offline checks for setup changes; distinguish them from a completed live
end-to-end test. Keep user-facing updates short and in plain language.

## Parallel run and recovery rules — 2026-10-27

Read docs/PARALLEL_RESEARCH_PROCEDURE.md for full runs. When available, use up to five Luna low research workers and request Luna
medium for the coordinator within actual slots. Follow the current execution
policy above for unavailable controls and truthful reporting.
Each worker owns separate checkpoint files; only the coordinator writes shared
evidence/log/state. No failure cancels independent work. Use shared source
budgets, genuine per-company searches and actual observation times.
Save every <=20 tickers per worker. Audit/retry markers block completion until
the affected work is genuinely checked. A repaired field gets one bounded retry;
exhausted optional failures are honest gaps.
Use the dedicated request-file launch routes when dispatch/browser access is
absent. File access does not prove GitHub job execution. Preserve working
research and valid CSVs when optional Gemini or artifacts fail. Do not hide
execution failures, claim unexecuted tests passed, or recollect an existing run.
Keep daily schedules paused. Read current recovery diagnostics before claiming
unattended operation is ready.




## Current production enrichment (January 1 2027)

Read the January 1 approved activation section in TRADINGVIEW_OPERATING_LOCK.md. A only; six after-hours recovery fields, FINRA interest and volume, existing SEC contact fix and additive same-day TickerTick enabled. Keep 193 columns, production workflow, schedule, Drive, and B unchanged. Rollback branch backup/before-enrichment-activation-2027-01-01; no extra production run or paid resources. Preserve original source fallbacks and independent optional failure handling.
