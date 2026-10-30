# Screener improvement plan

Saved October 29, 2026. Status: NEW SCREENER DEVELOPMENT; LIVE RUN NOT AUTHORIZED.

The original backup is `backup/pre-api-main-20261029-oul8h6`. The existing branch `planning/api-improvements-20261029-oul8h6` is the one new screener, including the saved Batch 1 and Batch 2 edits. All implementation and future authorized runs belong there. The user approved repairing run/save routing and continuing development. Code approval does not authorize stock collection, market API or Gemini calls, workflow dispatch, schedules or an old run resume. Remaining feature batches below retain their recorded status.

## Backups

* Main code snapshot: backup/pre-api-main-20261029-oul8h6
* Main snapshot commit: bafe375b294ba1c9780820838095f4acae5ece50
* Existing API test code and outputs snapshot: backup/pre-api-test-20261029-oul8h6
* Test snapshot commit: 63bf5949bed2bb5f5217edab1a153a03db473de5
* New working screener branch: planning/api-improvements-20261029-oul8h6 (historical branch name retained)
* These Git references preserve committed code, documentation and committed outputs. GitHub secrets, account settings and uncommitted work are not included. No secret values were read.
* Existing API test output: outputs/research/2026-10-28/40857334056
* The source collection completed; the reviewed output was never completed. Three stale Finnhub analyst ratings remain in the original output and must not be counted as current.
* Main and the test branch differ. Do not claim a test branch feature is installed in main.

## Execution and agent rules proposed for all batches

* Launch no agents until that batch is approved.
* Prefer a conversation already selected as Luna Medium for coordination. A Luna child cannot change the parent conversation model. If the active conversation is Sol, do not begin the batch under a false claim that the parent switched to Luna.
* Use actual agent controls with explicit Luna models and record requested model, actual model when exposed, IDs, assignments and attempts. If the actual model is not exposed, record unknown.
* Use Luna Low for bounded research and simple review; Luna Medium for implementation and coordination; Luna High for repairs that need it. Luna Max is reserved for one major problem preventing progress. Never silently fall back to Sol or another default.
* Use one implementation worker and one independent reviewer per approved batch where useful. Assign separate files or sequential ownership to avoid conflicting edits. Do not spawn extra agents merely to fill roles.
* Preserve approval boundaries. Offline checking and live API testing are different activities. Source collection needs explicit approval of its size and scope.
* Keep schedules off. Never start or resume a run from a code or planning commit.
* Request brief updates about every 15 minutes while the Work session is active, plus a completion or serious blocker update. Prefer completion events. Do not perform short repeated status checks or log reads.
* Frequent machine progress records and checkpoints do not require GPT calls. Fewer chat messages alone do not prevent token use if model processing and polling continue.
* A prompt cannot guarantee messages or autonomous recovery after a conversation ends or credits are exhausted.

## Proposed batches and planned ownership

All assignments below are planned roles, not launched agents. Actual IDs will be recorded only after approval.

### Batch 1: Launch and credit protection

Planned implementation agent: Luna Medium for startup and coordination controls.
Planned review agent: separate Luna Low for instructions and independent review.

* Unify AGENTS.md, run procedures and applicable launch settings.
* Require a confirmed explicit run request before source collection. Preserve unique request IDs and check for an existing matching job before retrying.
* Record separate choices for API collection, GPT missing field research and Gemini Daily Digest. Disabling GPT research must not disable Gemini.
* Remove automatic Sol repair/default fallback instructions. Require real model selection where available; report unavailable or unknown controls honestly.
* Set brief 15 minute monitoring guidance; keep deterministic progress records without repeated model checks.
* Put bounded launch limits in one place: maximum three attempts within five minutes, including the first. Correct invalid arguments before retrying; never repeat unsupported controls unchanged. Capacity waits count toward the launch budget.
* Proposed validation: focused offline checks for authorization, duplicate launch prevention, independent GPT/Gemini flags and model fallback rules. No market API calls or ticker run.

Why first: reduce accidental starts and unexpected model credit use before altering collection.

### Batch 2: API configuration and useful allowances

Planned implementation agent: separate Luna Medium for provider settings and pacing.
Planned review agent: Luna Low for quota accounting and source access review.

* Reconcile main versus the test branch using selected reviewed changes, not a blind merge of test workflows or outputs.
* Recognize the actual secret names without reading or printing secret values.
* Prefer Alpaca and Finnhub before smaller daily or monthly providers.
* Replace arbitrary low per run caps on minute providers with shared provider pacing and demand driven work.
* Starting pacing proposals, subject to endpoint/account limits: Alpaca at most 180 requests per minute; Finnhub at most 50 requests per minute across news and financial requests combined.
* Batch symbols where supported. Stop when requested fields are filled or the approved time/request budget is reached. Do not spend unused credits without a useful purpose.
* Daily providers may use their actual remaining free daily allowance. Monthly providers remain limited backups. Respect provider headers and confirmed entitlement; do not assume all endpoints are free.
* Persist quota ledgers across jobs and use correct provider reset windows. An unknown balance must not be treated as full unused allowance.
* Fix GNews spacing and additional publication date mappings, including Tavily published_date.
* Last test local limits for comparison: Finnhub financial 500/news 100; Alpaca news 10; FMP 35; Alpha Vantage 15; Marketaux 25; GNews 25; NewsData 5; Tavily 25; Parallel and Linkup 0.
* Do not reinstate paid FMP routes automatically. Retain clear access errors.
* Proposed validation: offline request accounting, pacing, aliases and saved partial response checks. Any live access sample requires approval with a request cap.

### Batch 3: Accept API news directly

Planned implementation agent: separate Luna Medium for news intake and storage.
Planned review agent: Luna Low for company/date mapping and duplicate handling.

* Remove the publisher page retrieval requirement for API supplied news. Accept API supplied headlines, dates, URLs and source associations without opening publisher articles.
* Label provenance as API supplied, publisher not checked; do not label such items publisher verified.
* Preserve all returned API news records in a source archive. Populate the existing weekly CSV slots from records with usable company associations and dates; keep undated or ambiguous records in the archive without guessing a date or company.
* Preserve duplicates in raw receipts but deduplicate the useful story list. Distinguish API record counts, unique articles, ticker matches, saved headline slots and unprocessed candidates.
* Fill separate date, age and URL columns from API metadata. Keep the fixed run cutoff and publication date rules.
* Save source supplied summaries/descriptions instead of discarding them.
* Make news cache paths durable and reuse stored articles in later weekly buckets without unnecessary recollection. Preserve old run snapshots.
* Future review note: consider optional GPT news relevance/date review after API collection and reliability issues are fixed. This review must not silently become mandatory publisher checking again.
* Proposed validation: saved sample responses covering all four weeks, duplicates, missing dates and blocked publisher pages. No live run without approval.

### Batch 4: Daily Digest

Planned implementation agent: separate Luna Medium for digest generation.
Planned review agent: Luna Low for evidence and fallback labels.

* Keep Gemini independently enabled when requested, even when GPT research is off.
* Preserve existing valid digests and checkpoint each batch. Summarize only supplied ticker news, without invented facts or new Gemini research.
* Use source supplied summaries when useful, with an explicit source label. Otherwise use Gemini for a combined ticker digest. A headline roundup is a labeled fallback, not a claimed article summary.
* Investigate which existing APIs already supply suitable summaries before adding another API.
* Current digest ceiling is four Gemini requests with at most 40 tickers per batch and input size limits. This can cover at most 160 tickers before retries; it does not support 500 fully populated tickers in one pass.
* Size the allowed request budget to the approved run and actual free Gemini model allowance. Keep bounded retries and clear missing reasons.
* Preserve the user's brief digest format, about 300 characters where practical.
* Proposed validation: saved news and mocked responses first. Any live Gemini sample needs an approved cap.

### Batch 5: Recovery, partial CSV delivery and continued research

Planned implementation agent: separate Luna Medium for recovery and delivery.
Planned review agent: Luna Medium for failure scenarios and duplicate prevention.

* Cover both GitHub collection failures and GPT worker failures.
* Temporary API failure: switch to another suitable free provider, then retry the original later, at most twice after the initial attempt.
* Minute limit: switch sources during the actual cooldown. Daily quota exhausted: skip that API for the rest of the applicable quota window/run. Invalid key or paid endpoint: skip immediately and record the problem.
* Retry only still missing fields. Share attempt counts and provider cooldowns across workers; avoid multiplied retries.
* Separate short request timeouts, real stalled progress and total stage time limits. Do not treat a live heartbeat as completed work.
* Proposed research worker stall threshold: ten minutes without a saved field/ticker outcome, with at most two replacements. Review this against the chosen chunk size. Existing collector supervision already uses a four minute no progress limit in the main source path.
* Save checkpoints after each ticker where practical and at every stage. Preserve useful results through optional API, Gemini, worker, upload or artifact failures.
* Resume only unfinished work in the same approved active run and fixed cutoff. Never recollect completed stocks or auto resume an old ended run.
* A saved recovery prompt should identify exact run ID, hashes, completed work, attempts, failures and next action. It cannot create a replacement conversation or bypass exhausted ChatGPT credits.
* After GitHub collection finishes or stops, provide its completed/partial CSV download in chat before GPT research begins.
* Then continue Luna web/plugin research for missing fields under the same authorized run, and provide a later improved CSV.
* CSV delivery failure should not discard research results or trigger source recollection.
* Proposed validation: offline simulated failures and saved partial CSV recovery; live failure tests require separate approval.

### Batch 6: Remaining financial fields and source coverage

Planned research agent: separate Luna Low for a bounded existing API coverage review.
Planned implementation agent if needed: Luna Medium for approved mappings.
Planned reviewer: Luna Low for matching periods, units and field definitions.

* Consider testing less used existing APIs for Revenue Surprise, Insider Transactions and Institutional Transactions. They may cover fields overlooked in earlier tests.
* Record actual requested endpoints, free access, filled field counts, errors, credit use, fiscal periods and definitions. Candidates or request success are not counted as filled fields.
* Do not substitute reported insider purchases/sales for an ownership percentage change, or institutional holdings for institutional transactions.
* Assess whether existing balance sheet data can safely calculate matching LT Debt/Equity and Total Debt/Equity values.
* Apply analyst rating freshness checks and retain rejected stale candidates as evidence.
* Revenue Surprise requires matching actual and consensus revenue for the same period, currency and units. Do not infer it from revenue growth.
* Do not add more price APIs merely to duplicate working Alpaca coverage. Add a provider only for a demonstrated remaining gap.
* Proposed validation: first inspect saved responses and definitions, then an explicitly approved small source test.

## Approval ledger

* Backups and this planning document: authorized and saved.
* Batch 1 implementation: approved 2026-10-30; launch/model safeguards documented in AGENTS.md, docs/RUN_FULL_SCREENER.txt and docs/CONVERSATION_SETUP.md. No live run or API/Gemini calls. Offline tests were not run because the repository is not mounted locally; GitHub Actions was intentionally not dispatched. Independent agent review was unavailable through the remote-only checkout, so parent reviewed the updated guidance against existing launch code.
* Batch 2 implementation: approved 2026-10-30; Finnhub/Tavily aliases, Finnhub news routing, Tavily published_date parsing, GNews spacing and Alpaca pacing/caps updated on the planning branch. FMP alias activation is deferred because current FMP routes include endpoints that previously required higher subscription access. A malformed URL guard and regression check were added after independent review. Syntax/config checks passed; focused pytest execution was blocked because the local Python lacks pytest and requests. No live calls or workflow dispatch. Cross-module Finnhub news/financial pacing remains for the financial-field integration batch because main has no Finnhub financial caller.
* Batch 3 implementation: completed on the one working screener. API supplied news bypasses publisher fetches, keeps API provenance and source summaries, supports timestamp and date precision, preserves raw receipts and duplicate instances, carries news through weekly buckets, and merges local/durable receipt archives without losing newer entries.
* Batch 4 implementation: completed on the same working screener. GPT research and Gemini have independent switches. Digest batches checkpoint individually, retain source/method labels, distinguish source summaries and headline fallbacks, and share an atomic request ledger across source and completion stages. Default local allowance is 16 attempts, configurable from 1 to 32; it is not a claim about the provider account quota. Offline synthetic 500 row verification used 13 mocked batch calls, then zero on exact checkpoint replay. No live model call.
* Batch 5 implementation: completed on the same working screener. News provider errors distinguish transient retries, minute cooldown, daily quota and terminal access failure; Retry After seconds and HTTP dates are honored. Retry limits persist per run/work item. Worker stall recovery uses saved outcomes, a 600 second limit and at most two replacements. Source collection checkpoints and a formatted partial CSV survive optional failures. source_delivery.json instructs the active coordinator to deliver the saved source CSV before requested GPT research; GitHub cannot itself send a ChatGPT download. Completion paths save successful digest checkpoints and request usage even after failure.
* Batch 6 implementation: completed on the same new screener; live coverage remains unverified. Current FY EPS growth uses Yahoo's current year estimate and its prior year EPS, with the existing absolute prior EPS convention labeled. Fresh and cached balance inputs compute distinct same period long term and total debt/equity. Revenue surprise accepts only reconciled actual/consensus pairs with dated quarter and currency context. The actual primary collector invokes a bounded Yahoo then API financial stage, saves source inputs and partial results, and preserves accepted existing values. Finnhub analyst ratings reject stale, future, fractional count and conflicting records; Alpha Vantage EPS surprise requires consistent actual/estimate and fiscal period no later than report date or cutoff. Exact total ownership changes remain unavailable without complete comparable snapshots; Form 4 and listed holder samples have separate estimate labels and provenance. News and financial Finnhub requests share persistent pacing. FMP and the previously empty Finnhub earnings route stay disabled. Final collector metadata wins over earlier API checkpoints during recovery. Eighty focused offline checks and eight frozen prompt hashes passed; independent final review found the reported integration defects resolved. No live calls or workflow dispatch.
* Live ticker collection, live API/Gemini tests and GPT research runs: not authorized by this planning request.
* Actual agents launched for Batches 3 through 5: `/root/api_news_build`, `/root/digest_build`, `/root/recovery_build` (requested `gpt-6-luna`, medium reasoning), and `/root/combined_review` (requested `gpt-6-luna`, low reasoning). The platform returned actual task IDs but no separate actual-model attestation. The selected parent coordinated integration. Earlier ledger text for Batches 1 and 2 remains historical.


## Working version repair

The original backup was verified identical to main at `bafe375b294ba1c9780820838095f4acae5ece50`. No additional backup copy was needed. The existing working branch retains the Batch 1 and Batch 2 code. The primary source workflow, alternative manual entry points, source launcher and completion publication use the selected working version instead of main. A version guard rejects other destination branches. Source lookups and dispatch recovery are scoped to this branch. The primary run no longer installs dependencies twice, reruns the whole test suite or performs a separate starting list API probe. Lightweight syntax and frozen strategy checks remain. No live run or API/Gemini call was started.

Validation: 27 existing focused checks passed. All 15 workflow files parsed and 69 shell blocks passed syntax checks. Actual source helper, completion helper and primary workflow save commands pushed to a temporary local working branch while its original and backup stayed unchanged. State queries and source run recovery selected the new branch. Wrong destination branches were rejected. All eight frozen prompt hashes were verified. Live execution remains untested.

## Parallel implementation verification

The user explicitly requested multiple agents to complete more work together. Three implementation agents edited separate files in the same local working version; a separate reviewer found and checked fixes for provider retry behavior, receipt merging, metadata preservation, fallback summaries and durable request counts. The coordinator integrated the source workflow, settings, partial delivery and same-run completion paths. Focused offline suites passed, all eight frozen prompt hashes were unchanged, and actual Git save commands were exercised against a temporary local repository. Integration used synthetic inputs and mocked model responses only. Main and the original backup are not implementation targets. No market API, Gemini call, screener run or workflow dispatch was authorized or started.

Remaining work: obtain suitable complete ownership data where unavailable, and an explicitly authorized bounded real run. Existing provider entitlements, current account quotas, live coverage and live unattended behavior still require validation. API raw receipts are retained for audit; archive growth should be measured during bounded validation. The user has explicitly held the small run.

## Financial source evidence and offline verification

The source review used the already saved report at commit
`63bf5949bed2bb5f5217edab1a153a03db473de5`, path
`outputs/research/2026-10-28/40857334056/priority_apis/priority_api_report.json`.
That historical sample recorded 164 requests and 118 fills, including 100 Alpaca
trade counts, 13 Finnhub fills and five Alpha Vantage EPS surprise fills. Eight
Finnhub stock/earnings responses returned no records. Three FMP requests were
HTTP 403 for premium access. These are historical observations, not a new run
or a guarantee of current entitlement or coverage.

Implementation agents recorded before the credit interruption were
`/root/financial_definitions`, `/root/ownership_financials` and
`/root/financial_api` with requested Luna medium, plus `/root/financial_review`
with requested Luna low. The platform exposed task IDs without separate model
attestation. `/root/financial_final_review` performed the final read only review
using the inherited conversation model. The coordinator integrated changes in
this single working version. No agent started live research or collection.

Offline checks cover calculations, missing and malformed data, cache replay,
partial endpoint failures, provider exclusions, date and currency checks,
source label replacement, shared request spacing, actual collector stage
invocation, final checkpoint precedence and CSV estimate labels. All 80 focused
checks passed. Compilation and whitespace checks passed, and all eight frozen
prompt files matched their hashes. These checks used mocked providers and
synthetic data, not market requests. Live validation remains on hold.
