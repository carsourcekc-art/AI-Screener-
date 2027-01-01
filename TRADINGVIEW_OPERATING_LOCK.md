# TradingView A operating lock

**Read this file and AGENTS.md before changing or running TradingView.** Mike explicitly requires narrowly scoped, reversible work. No agent should replace these instructions with a generic screener setup. Do not start a manual run, retry, test run, or change a schedule unless Mike explicitly requests it in the current conversation. The normal automatic A schedule remains enabled.

## Identity and navigation

- Primary: TradingView A, `carsourcekc-art/AI-Screener-`, repository ID 1388342834, main branch, GitHub account carsourcekc@gmail.com, public repository.
- Main page: [TRADINGVIEW_START_HERE.md](TRADINGVIEW_START_HERE.md). Run history: [TradingView Screener](https://github.com/carsourcekc-art/AI-Screener-/actions/workflows/tradingview_weekly.yml). Saved results: [TRADINGVIEW_RESULTS.md](TRADINGVIEW_RESULTS.md). The old `SCREENER_START_HERE.md`, `screener_results/` and `.github/workflows/streamlined-screener.yml` are Finviz/legacy, not TradingView A. Never modify them for A.
- B: `carsourcekc-art/Screener-`, repository ID 1429288559, main, workflow `.github/workflows/daily.yml`. B is on user-approved hold; its manual access and original 8:30 PM / 10:07 PM Central times remain. Restore only the scheduled-only guard when authorized. Do not merge, rename, delete, copy filters to, or use B instead of A.

## Protected settings — A

| Setting | Approved value |
| --- | --- |
| Workflow | .github/workflows/tradingview_weekly.yml |
| Regular schedule | Weekdays 8:23 PM Central, backup 9:47 PM Central; the existing pairs of UTC crons handle seasonal offsets. Preserve exactly: 23 1 * * 2-6; 23 2 * * 2-6; 47 2 * * 2-6; 47 3 * * 2-6. |
| Date rule | Before 6 AM Central, use the prior calendar date; NYSE trading sessions only. Preserve actual timestamps. |
| Source | TradingView existing stock and news endpoints, plus isolated supplemental public catalyst collectors |
| Stock universe | NASDAQ, NYSE, AMEX; price at least $0.50; average daily dollar volume at least $250,000; market cap at least $10 million. Preserve all other existing rules. |
| Stock schema | 193 columns (179 original plus 14 approved catalysts); [field definitions](weekly_tradingview/daily/FIELDS.md). No additions or removals unless explicitly requested. |
| Market cap outputs | Nano_Mid, Large_Mega, existing Unresolved category retained. Do not duplicate the screener. |
| News | New articles only from assigned trading date in America/Chicago; preserve historical baseline and prior saved archives; title, URL, publisher, published date. Preserve bounded retries, adaptive pacing, Retry-After, jitter, checkpoint recovery and daily field-count receipt. |
| GitHub | Monthly CSV stock datasets, essential ZIP recovery state and verified release receipt. No Parquet stock datasets in GitHub. |
| Drive | midwestarmory@gmail.com; existing [daily folder](https://drive.google.com/drive/folders/1geeFXxAnvA36ewQ82MapqWifddTmDeK0); CSV plus Parquet for market cap groups, existing JSON archive and receipts. |
| Authorization | Existing Apps Script gateway TradingView Screener Private Drive Delivery, deployment v2, GitHub OIDC; runner id-token: write, exact repository ID/workflow/main validation, existing endpoint file. Never replace Drive OAuth/gateway, folder mapping, endpoint, or GitHub visibility/billing. |
| Costs | No paid Actions, APIs, access keys or models. Approved public supplemental sources only. |

## Verified evidence, December 30 2026

- [A run 52707600700](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/52707600700): GitHub event `schedule`, cron `23 1 * * 2-6`, due Dec 29 at 7:23 PM CST (wrong-season UTC slot), created Dec 30 at 1:59:29 AM CST; delay 6h 36m 29s. This was a late alternate-slot recovery, NOT proof the separately requested 1:56 AM test fired. Job log printed verified Google Drive CSV and Parquet at 2:58 AM CST. Actual [Drive revision](https://drive.google.com/drive/folders/1GaLu7ErcNcdAELdjuz9WYhpDnRCaUz4-) contains saved CSV, Parquet, news and receipts. [Recorded receipt](https://drive.google.com/file/d/1um7SD0wUYUmV2jDI3TsdVAodKwBY9NRu/view) shows Dec 29, 2,451 stocks, 179 fields, 2,449 with headline coverage and 2 confirmed no news, 475,679 retained historical news records (NOT daily additions or a count of unique articles). Nano 92, Micro 474, Small 784, Mid 631, Large 427, Mega 43.
- Dec 30 at 4:40 AM one-time test: no scheduled run returned for either test commit by 4:51 AM. No new run was launched manually. Expired test removed; exact pre-test workflow restored. Do not retry this test without permission. Regular schedule remains unchanged.
- B [recovery 52692408446](https://github.com/carsourcekc-art/Screener-/actions/runs/52692408446) completed and saved Drive at 12:56 AM CST. GitHub event was `push`, not `schedule`; earlier 52691972587 was also `push` and stopped at 429. This does not establish automatic startup.
- A same-day news change: 49/49 offline tests passed. No fresh full same-day production run has been demonstrated after that change.

## Required repair procedure

1. Read this file, AGENTS.md and actual current workflow first. Confirm repository ID, account, main branch, run status and exact protected file hashes; never assume similar filenames refer to A.
2. If diagnosis only, perform read-only research. Never dispatch or change code, schedules, repository variables, source, filters, schema, Drive authorization, paths, output formats, recovery or another workflow without explicit scoped approval.
3. Before approved edits, create a named backup branch at the actual main commit; keep original code/data and settings. Test in an isolated copy, review the diff and check that unrelated files/configuration remain unchanged. Use an atomic fast-forward or scoped commits; never force-push, wipe history, delete another screener, or rebuild the connection just because a test fails.
4. Report real GitHub trigger event and cron, actual start and completion time, saved trading date, rows, field counts, news fields and fill rates (not a generic success), and verified Drive file/checksum receipt. A push, workflow_dispatch, smoke test, or skipped duplicate is not automatic full collection. A late scheduled event is not evidence a separate test started.
5. One-time tests never replace regular scheduling. Remove only the temporary test after trigger or expiry/cancellation; verify original workflow hash and all original crons. Never wait indefinitely or start a replacement run without permission.
6. Update this record and AGENTS.md after approved changes with the exact diff, evidence, and rollback. Keep the existing documentation and user navigation intact. A future conversation must not treat older contradictory notes as current instructions.

## Rollback and checksums

- A backup: [before daily news](https://github.com/carsourcekc-art/AI-Screener-/tree/backup/before-daily-news-2026-12-30). B backup: [before pause](https://github.com/carsourcekc-art/Screener-/tree/backup/before-pause-2026-12-30).
- A exact restored workflow blob: `97de5b39cfb3e71d5fe5b2d457006f3434d4a2c5`.
- `weekly_tradingview/daily/fields.txt`: `7f1056a38e76fda80ff065f03faf39933792568e`.
- `weekly_tradingview/daily/source.py`: `16141691c1d8338471af7bd88557152ca67dcc97`.
- `weekly_tradingview/daily/run_daily.py`: `12198bf2002452b05cc2ddc72f796d84943e31d8`.
- `weekly_tradingview/daily/github_native.py`: `d474678648ad7392e8cfcf715ee252dc60fb9793`.
- `weekly_tradingview/github/drive_oidc_endpoint.txt`: `de226841e5a4546970b2d59bb74b044fc3bac475`. Do not expose or rewrite endpoint contents.
- If a hash differs, investigate and identify the approved change rather than blindly restoring or editing. Record new approved hash and retain rollback.

## Approved clinical and corporate catalyst extension, December 31 2026

Only TradingView A. The user approved six clinical fields and eight corporate fields, adding 14 to the original 179. Product Launches and Corporate Catalyst Count are excluded. The existing TradingView headline classification, historical counts, stock fields, date rule, schedules, workflow, credentials, cap groups and Drive routing are unchanged. Backup: `backup/before-14-catalysts-2026-12-31`. Current schema is append-only; the original 179-column manifest must verify before blank padding older rows in the next monthly revision. Prior months and old releases are not rewritten by this change.

See [catalyst definitions and source limitations](weekly_tradingview/daily/FIELDS.md#same-session-catalyst-extension) for actual source checks and limitations. No live workflow was launched; first scheduled execution remains unverified. Do not discard the clinical comparison state or modify the original news archive.

New collector blob: `2c76d857d4b8ed4b4b668ac0a2db849156370d1b`. Monthly migration blob: `437c27168331f3a6107dfa30f49ac58772ea8e74`.

## Approved SEC access hardening, December 31 2026

TradingView A only. User approved five requests per second with occasional pauses and slower retries. Added a dedicated single sequential SEC client, two-second pause every 25 calls, Retry-After and bounded transient retries, one request per second after 429, stop on 401/403 or exhausted retry, no unpaced redirects, and explicit partial-coverage reporting. SEC-only budget changed from 100 to 180 seconds; the other sources are unchanged. Public repository identification is retained; an optional SEC_USER_AGENT may provide a designated contact, with no credential/config added. No IP rotation. Six isolated offline access tests passed; both changed production modules compile. Full dependency-based suite and live SEC/GitHub workflow were not run. No changes to the 193 fields, workflow, schedules, source.py, run_daily.py, original archives, or Drive routing. Rollback: backup/before-sec-pacing-2026-12-31 at 7b16732a80f26fc1070f196b191a1fcfde489985.

## Approved isolated newswire comparison, December 31 2026

TradingView A repository only. Reusable weekly_tradingview/daily/wire_probe.py pulls PressReleaseFeed's four publisher streams in date-filtered bulk with no key or ticker filter, validates pagination and compares Business Wire originals against the existing five Business Wire RSS feeds. It can read a saved same-date Nano Mid CSV without writing it. Rolling RSS is only a sample; incomplete/empty results cannot certify coverage. Its optional adapter uses the existing catalyst rules but is not called by production. Separate workflow tradingview_wire_comparison.yml is read-only and saves a temporary test artifact only; no scheduled production change, no new fields, no Drive writes. Initial test targets December 30; the one-time push trigger must be removed after launch, leaving manual access. Five isolated offline tests passed. Backup: backup/before-wire-comparison-2026-12-31 at 43c3aac151d0bd904343b33066acb8b833dfa19d. Do not activate the collector or replace direct feeds without user approval after actual test results.

Initial isolated run: 52949458541, push event, queued on commit 87236b087fcd871e6c7ceea3433a71a8405e3669. One-time push trigger removed; comparison workflow remains manual-only. No production dispatch.

## Approved PressReleaseFeed production activation, December 31 2026

User approved keeping direct Business Wire and activating the bulk supplement in A only. Initial isolated run 52949458541 completed successfully (Dec 30: 162 bulk articles, 90 Business Wire, 72 ACCESS; 36/43 direct Business Wire matched, 20 versus 11 matched Nano Mid tickers). PR Newswire and GlobeNewswire not identified in the bulk catalog test; retain direct RSS and report missing publisher coverage, never assume absence. Production now calls the existing bulk collector using its own budget and existing corporate classification; ACCESS supplied through bulk. Stable Business Wire article IDs deduplicate slug changes; direct feeds and original URLs are retained, provenance recorded. One bounded retry for transient errors, Retry-After, no retry on denial. Ten isolated offline checks passed; activation tests use import-only placeholders for unavailable HTML/monthly dependencies, and no full production run or full dependency-based suite was launched. Verified existing production workflow, schema, sources, models, schedules, Drive and historical artifacts remain unmodified. Rollback: backup/before-pressreleasefeed-activation-2026-12-31 at ae36f51038ebf0919c67bf0ab8b183e182a76a46.

## Approved compact daily results page, December 31 2026

TradingView A only. Home contains exactly the run and saved results links. TRADINGVIEW_RESULTS.md shows one row per trading date, separate direct GitHub daily CSV downloads for Nano Mid and Large Mega (Unresolved when present), ticker count, news ticker fill and expandable receipt, issues and Drive links. Historical rows use the six actual verified December receipts; daily downloads are explicitly pending until the next normal collection completes the export. No screener is launched by this change.

The optional post-collection step `daily_results.py` uses already saved, checksum-verified monthly CSVs and run history; validates the trading date, snapshot ID, receipt column order, row totals and downloaded file checksum. Daily filenames are stable and kept alongside monthly release assets; existing monthly recovery, release markers, Drive authentication and paths remain intact. Prior month backfill is attempted from the existing verified state on the next normal run, without recollection. The step has a 12-minute limit and continue-on-error so a display problem cannot change the collection result. Failed collection attempts are shown in the date details without replacing an existing saved row. No new scheduled trigger or paid service. No other repository or workflow is changed.

Rollback: backup/before-compact-daily-results-2026-12-31 at 7398360d80d208c957f17b35d5afb7ab1dad8cbd. Restore only the two pages, remove the optional post-collection step and its collect ID, and remove the new display script if desired. Preserve all newer collection code and saved assets. Do not restore old data or schedules. Offline Python compilation and a simulated two-group export passed, including historical header preservation, counts, download checksum and generated links. Direct daily exports and automatic refresh have not been exercised by a new live run.

## December 31 news reliability and compact receipt repair

A only; main before repair 575772b05c93c02e19fc3579785bccb83d33ea08; backup branch backup/before-news-summary-repair-2026-12-31. Run 53075423944 verified Drive and GitHub CSV; Dec 31 2,444 stocks, 209 same-day news tickers (8.6%), 348 new records including benchmarks, all title/URL/publisher/date complete. Dec 30 340/2,446 (13.9%), 765 records; Dec 29 2,449/2,451 (99.9%) was historical news, not a daily rate. The source reports HTTP 400 for PressReleaseFeed, 403 for SEC and GlobeNewswire, stale ClinicalTrials.gov refresh Dec 29, and incomplete ACCESS. No broad TradingView outage; isolated 429 recovered. No-result status means the endpoint returned no qualifying same-day card, not proof no news exists.

Changes: wire_probe.py uses documented UTC whole-second query bounds with exact local cutoff and same-day validation; if combined publisher query returns 400 before any page, isolate publishers within the same existing client budget; stop on denial/rate-limit or time exhaustion, retain successful partial results. No new provider, no authentication changes, no extra TradingView requests. source.py and run_daily.py record measured normalized feed cards, outside-date and future cards in checkpoints/receipts only; old checkpoints remain valid. Daily_results.py and TRADINGVIEW_RESULTS.md separate daily and historical coverage, human-readable source issues, collapsed empty fields, retain daily GitHub CSV links, verified Drive link and attempt notes. Existing archived data unmodified. Seven wire tests and three isolated checks (receipt rendering, historical page links, same-day feed diagnostics) passed, along with compilation. No full dependency suite or live collection; HTTP 400 correction remains to be proved on the next regular run; SEC/Globe denial and stale clinical data not presented as fixed. Current actual workflow blob 4dcff4ad3762299feae1203664718b000f934212 holds native GitHub cron, retains Cloudflare dispatch/manual and 180-minute job timeout; preserve it exactly, superseding older statements about active native cron. Do not restore old workflow. Schema 193, filters, output formats, Drive, B and legacy workflows untouched. Rollback: restore only changed files from the backup branch, without rolling back any newer data or scheduling changes.

## January 1 2027 diagnostic checklist (A only)

User-approved priorities: (1) measure every empty/low-fill column and failed source; prefer existing TradingView fields, then targeted Finviz only for missing columns and other verified free alternatives; (2) choose one to three genuinely additive bulk news sources; (3) reduce runtime without reducing reliability. Use one isolated diagnostic workflow and batch independent, low-risk fixes only after reviewing measured evidence. No production changes, additional schedules, paid usage, or rate-limit evasion. The diagnostic reads saved daily GitHub CSVs and probes a small sample; it never writes to Drive or publishes screener data. One-time initial diagnostic run 53213597449 was observed in progress; remove only that diagnostic's temporary push trigger after it started, retain manual access. Backup branch backup/before-source-diagnostic-2027-01-01 at 19735c77c54fcef4705ab0243e757089905002f3. See weekly_tradingview/diagnostics/README.md. Production workflow remains 4dcff4ad3762299feae1203664718b000f934212 and field mapping remains 7f1056a38e76fda80ff065f03faf39933792568e. Results are not yet verified.
