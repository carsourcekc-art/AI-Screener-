# Current Finviz display and source scope

Read `docs/FINVIZ_API_DELIVERY_2026-11-01.md` for the current implementation.
New source and reviewed outputs deliver `finviz.csv` as the primary 72 column
view and `screener_details.csv` with every original source field and precision.
Keep legacy screener.csv/extended.csv contracts and old run files intact.
Mike confirmed the primary range fields are 5-Year High and 5-Year Low.
Display percentage distance from those extremes; keep actual range prices
in details. Do not restore lifetime columns when matching a reference file.
Direct Finviz reported insider/institutional change percentages can fill the
display fields with their guarded Finviz source metadata and unknown period;
this does not authorize relabeling Form 4 or holder sample estimates. Full
independently reconstructed totals retain their separate existing status.
NVIDIA remains comparison only. No live collection is authorized by this batch.

# Current launch handoff and monitoring — 2026-11-01

This is the newest execution guidance and overrides older instructions below
that call for continuous status checks or autonomous follow-through after a
launch. This repair authorizes code and documentation work only: do not start a
collection, dispatch a workflow, call a provider, resume an old run, or enable a
schedule. Keep all schedules off.

The latest saved validation is [run 41339682868](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/41339682868).
It completed with 25 rows and partial optional-field coverage. The generic
quote/profile news-title filter was repaired offline afterward; another live
check still requires the user's explicit start.

For a later explicitly authorized launch, the source-request result at
`outputs/research/source_requests/results/<request_id>.json` must preserve the
matched source workflow's `source_run_id` and actual `source_run_url`. After
the launcher confirms it, provide that clickable source-run link promptly; do
not substitute the request-launcher workflow's own URL. If confirmation is
uncertain, preserve the pending result and do not submit another request while
the first dispatch may have succeeded. The launcher job summary also displays
the confirmed child source-run URL.

After the link is delivered, do not continuously poll GitHub or claim GPT will
monitor the run in the background. Check status or logs only if the user asks
or an active, explicitly authorized test needs a bounded check to diagnose or
repair a failure. Stop once that check or repair is complete. The user will
report completion or request another check; a saved instruction cannot resume
an inactive conversation.

# Latest fresh source validation and follow up

Read `docs/FRESH_SOURCE_VALIDATION_2026-11-01.md` for live run 41339682868.
It used an isolated empty source cache and finished with 25 rows and partial
optional field coverage. The run exposed generic quote and profile pages that
were counted as news. The title filter is now fixed and covered by offline
regression checks. A second live check requires Mike's next explicit start.
Keep all schedules off and continue on
`planning/api-improvements-20261029-oul8h6`.

# Current source repair and fresh source tests

Read docs/SOURCE_RECOVERY_2026-11-01.md first for the resumed repair, measured
same ticker comparison, implemented fixes and remaining gaps. No populated
core field was lost between runs 41245900496 and 41277256276. Keep the improved
working branch. A missing TradingView detail receipt was a reporting gap, not
proof that its adapter was disabled. Broad discovery remains Yahoo.

Source validation tests should use fresh_sources=true, now the manual workflow
default. This isolates market data and news in an empty per run cache while
preserving the shared provider usage and cooldown ledger. Ordinary cached runs
remain a separate operational check. Never reset quotas to create a fresh test.
No new collection is authorized by these repairs. Wait for Mike's explicit
start. Keep all schedules off, preserve original datasets and use this same
working branch. Saved fixture checks do not establish fresh provider access.

# Latest saved API comparison is complete

The authorized saved data comparison is complete. Read
outputs/ai_comparisons/compare3-20261031T091551Z/review/REPORT.md
for measured results, the corrected NVIDIA model test, and known input defects.
Groq returned 15 digests, NVIDIA 15 and Gemini 19 from 22 supplied news rows.
These counts are not independent factual verification. Groq web research
returned no completed missing field answers and hit its daily text quota.
Do not repeat this comparison or collect tickers without a new user start.
Keep schedules off. Suggested production fixes remain in the report.

# Current authorized saved data API comparison

The user authorized one Groq, NVIDIA and Gemini comparison using saved run
41175802767 without recollecting stocks. Request compare3-20261031T091551Z.
See docs/API_COMPARISON_2026-10-31.md. The isolated comparison may call all
three providers and Groq browser search for saved missing fields. Keep original
source files and production provider settings intact. Do not monitor GitHub
continuously; inspect completion and results after the bounded workflow ends.
All schedules remain off. This overrides older no live call instructions only
for this expressly authorized comparison, not for another screener collection.

# Current Gemini digest correction and test authorization

The user requested per-field counts for completed run 41170347817, correction
of Gemini Daily Digest, then ONE new 25 ticker test. The user explicitly said
DO NOT MONITOR IT; they will confirm when done. Launch confirmation and giving
the actual run URL are allowed. After confirming launch, stop checking status,
logs and completion until the user reports completion or asks for a check.
This overrides earlier coordinator monitoring/completion instructions.
Keep GPT research off and all schedules off.

Gemini must write Daily Digest for every ticker with usable dated news.
Source summaries are inputs only. Never bypass Gemini because an API summary
exists; never substitute API summaries or headline roundups into Daily Digest
when Gemini fails. Keep failure/omission reasons visible and preserve news.
Retain completed Gemini digests on replay; request budgets remain in force.

# Current authorized test and coordinator responsibility

The user authorized one fresh 25 stock test. It is already running as
41167578142, request manual25-20261031T041108Z. Continue this exact run through
source completion, saved CSV verification, delivery and brief error review.
Do not ask the user to say continue or repeat the known run ID. Do not launch
another collection. GPT research and all schedules remain off.

For future explicit starts, the coordinator owns launch confirmation and
result delivery within the active session. Connector dispatch is unnecessary:
use the existing .github/workflows/source-screener-request.yml push route.
Read scripts/source_screener_request.py before creating a fresh authorized
request. State preparation and the single new request must be separate commits.
Check the exact request result and Actions title after submission, allowing
for GitHub startup delay. A first empty run list is not a terminal blocker.
Never create another request when dispatch may already have succeeded.
Once confirmed, provide the actual run URL, then continue to the saved CSV.
Use the actual selected conversation model; do not invent model controls or
claim background execution after the active session ends. Saved instructions
coordinate work; they cannot wake an inactive ChatGPT conversation.
After completion, review failures and suggest changes. A further test still
requires a new explicit user start. Keep source receipts and original data.

# Current field gap repair status

The user approved investigating and correcting missing trade counts, ownership
changes and news using saved run 41159085219. Code changes and offline checks
are authorized. No new collection, workflow, Gemini or GPT research is approved.
Wait for the user's explicit start before another test. Keep schedules off.

Saved Alpaca SIP daily bars now supply Trades only for accepted symbols and
the requested session, with a real nonnegative integer n. Existing values stay
unchanged. A separate repaired CSV adds 23 counts; the original stays intact.
Unvisited rows retained without price history get one bounded source-news
attempt before digests, with separate receipts and existing shared API limits.
Exact ownership changes remain blank without comparable complete reports.

# Screener operating instructions

## Working version and current authorization

This section overrides the historical setup and batch scopes below.

The user wants one original backup and one improved screener. All implementation belongs on `planning/api-improvements-20261029-oul8h6`. This existing branch is the new working screener despite its historical name. Do not move fixes among separate screener versions or edit `main` or any `backup/` branch.

The original is preserved at `backup/pre-api-main-20261029-oul8h6`, commit `bafe375b294ba1c9780820838095f4acae5ece50`. Its contents were verified identical to `main` during this repair. Do not overwrite the backup.

The primary collection entry is `.github/workflows/research-screener.yml`, named New Screener on this branch. It checks out the selected commit, validates the working branch and saves outputs and durable news/API state to that same branch. Source request dispatch, source state reads, completion imports and result publication must use the same version. `config/screener_version.json` records the version and backup.

The user approved repairing this setup and continuing development. Offline checks may exercise this same code. No screener run, market provider call, Gemini call or old run resume is currently authorized. Keep automatic schedules off. A later explicit run request must select this working branch; do not run the original to validate new code. Start no extra agents merely for setup checks.

Code presence and offline checks do not establish successful live execution. Preserve the saved Batch 1 and Batch 2 changes and report remaining feature work and live validation honestly.

## Financial fields implemented in the working screener

Batch 6 financial code is integrated into the primary collector on this same
working branch. No live run, source request, provider call or Gemini call was
started for this work. Do not start a small run without the user's instruction.
Offline verification does not establish live field coverage.

The bounded financial stage fills missing current fiscal year EPS growth and
same period debt/equity ratios from isolated Yahoo requests, then uses paced
existing Finnhub and Alpha Vantage routes for supported gaps. Source inputs,
field provenance and partial checkpoints are retained. News and financial
Finnhub requests share persistent pacing. FMP premium routes and the saved
empty Finnhub earnings route remain disabled.

Revenue Surprise requires matching actual and consensus revenue with period,
currency, release date and consistent units. Exact ownership change requires
complete comparable total positions. Form 4 activity and listed holder samples
are separately labeled estimates; they must never fill exact transaction fields.
Unsupported data stays missing with a reason. Current negative base EPS growth
uses the existing absolute prior EPS convention and records that definition.

Final collector checkpoints and exports take precedence over the earlier API
checkpoint during recovery. Preserve accepted numeric values and update their
source/status metadata together when a missing value is filled.

## Implemented news, digest and recovery controls

Batches 3 through 5 are implemented in this same working version. The user authorized three parallel implementation agents plus independent review for this code work. No live run has been authorized.

API supplied news is usable without publisher retrieval and must retain the label `api_supplied_publisher_not_checked`. Never promote it to publisher verified. Preserve original date precision, article association, source summaries and raw receipts. Only dated associated stories fill the existing weekly slots. Raw duplicates and unusable records stay in the archive. New CSV exports include news and digest provenance.

The source workflow has independent `gpt_research`, `gemini_digest` and `gemini_request_budget` inputs. Local runtime settings use `gpt_research_enabled`, `gemini_enabled` and `gemini_request_budget`. A saved run has one atomic Gemini attempt ledger across collection and completion; do not delete it or reset its count to retry. The mutable ledger is excluded from immutable source file hashes but must be committed after every attempt. Labeled headline roundups are fallback text, not successful Gemini summaries; valid source summaries, saved Gemini successes and accepted reviewed ChatGPT evidence retain their methods.

After source collection or failure, read `source_delivery.json` in that run, save/read back the referenced actual CSV and provide its download before any enabled GPT research. `partial_screener.csv` is a formatted partial; `source_checkpoint.csv` keeps the raw internal checkpoint. Never collect stocks again to repair later phases. A GitHub receipt alone does not deliver a file in chat. Worker progress means a saved outcome, not a heartbeat; stalled work is pending and replacements are bounded.

## Current execution policy — Batch 1, 2026-10-30

Batch 1 is approved for startup and credit-protection instructions plus offline checks only. It does not authorize ticker collection, API or Gemini calls, workflow dispatch, schedule changes, or resuming an old run.

Before any future run:
- Require an explicit user request to start collection and a fresh unique request ID. Code edits, tests, API research, or batch approval are not run authorization.
- Check saved state and matching queued/running workflows before launch. If launch delivery is uncertain, check for that exact run before considering a retry; never dispatch again while the first may have succeeded.
- Allow at most three launch attempts in five minutes, including the first. Correct invalid arguments before retrying; capacity waits count. Never repeat an unsupported model control unchanged.
- Treat API collection, GPT missing-field research, and Gemini Daily Digest as separate choices. Turning GPT research off must not turn Gemini off.
- Use the actually selected Luna model. Prompts cannot change the parent model. Never silently fall back to Sol; if the requested Luna model/control is unavailable, save state and report before dependent work.
- While active, send one very brief progress update about every 15 minutes, plus completion or action-required blocker updates. Prefer completion events; avoid repeated polling and log reads. Exact timing is not guaranteed.
- Keep machine checkpoints frequent without model calls. Do not claim recovery after the conversation or credits have ended.

For future authorized runs, record actual models, agent IDs and attempts when available. Use event-driven completion/wait events, research only missing fields, preserve checkpoints and pending status, and keep frozen strategies and definitions unchanged.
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
# Latest fresh source validation and follow up
