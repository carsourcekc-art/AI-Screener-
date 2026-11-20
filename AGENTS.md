# Existing screener copy without digest

This branch is Mike's authorized separate copy of the existing API based screener.
Use only existing-screener-no-digest for edits, launches and saves of this copy.
Copied from planning/api-improvements-20261029-oul8h6 at commit
1a8c47e8119407f59e19c6eb581f708427945ce9. Preserve the source branch and main.
The source branch instructions below are historical for this copy wherever
branch selection, digest stages or model comparisons conflict with this section.

News processing keeps titles, URLs, publication dates and source provenance.
Do not fetch publisher articles, generate summaries, run any digest provider,
or enable research/model calls in this copy. Retain other fields, sources,
filters, request pacing, quota ledgers and partial saves. Keep schedules off.
A build does not authorize a live run. Read docs/NO_DIGEST_COPY_STATUS.md for
continuity and the exact launch choices. Existing historical snapshots stay intact.

# Current operating instructions

## Start the full screener

When Mike explicitly asks to run the full screener, submit one fresh 500 ticker request through the GitHub connector instructions below. This launch works the same way from any chat model. GitHub checks live jobs and saved holds before dispatch. A verified partial source export with no GPT follow-up does not block a fresh run. Old status notes do not require a separate assistant check or approval. For launch-only requests, use this section directly and stop when the child run URL is confirmed.

Read docs/SCREENER_TEST_PLAN_2026-11-03.md for the current ten ticker digest first source comparison plan. It supersedes the earlier five ticker start, financial first test order and immediate 100 ticker validation proposal. Compare overall source quality and unique gap fills. Build and provider tests need an explicit user start.

Read docs/SCREENER_CHANGE_REGISTER_2026-11-02.md first for field status, isolated test rules, API limits/receipts and batch queue. Completed means added to the real screener branch, never only tested.

Read docs/SCREENER_CURRENT.md, config/screener_features.json, then
docs/SCREENER_STATE.json and the actual current run receipt. These override
historical plans. Older guidance is preserved in
docs/history/AGENTS_before_2026-11-02.md.

Use Car Source, carsourcekc-art, connection link_6adca345fa148191aa0c54cf8bbe0fac.
Work only on planning/api-improvements-20261029-oul8h6. Preserve main and
backup/pre-api-main-20261029-oul8h6. Preserve all eight frozen prompt hashes.

Code work and offline checks are authorized. A new collection, provider/model
comparison, resume or model call needs an explicit user start. Readiness
questions do not start runs. No paid API or GPT API. Keep schedules off.
Never read or print credential values.

For authorized launches use scripts/source_screener_request.py and the existing
request push launcher. GitHub checks current state and active jobs. Create one unique
request. Confirm and provide the actual child source run URL, then stop polling.
Check only when Mike asks, reports completion or a bounded active test needs
diagnosis. Never repeat a potentially delivered request or claim an inactive
conversation monitors jobs.

Primary finviz.csv now has85 columns:69 existing nonnews columns and four
headline/date/age/digest groups. Five year distances replace lifetime fields.
Details preserve original fields, units, precision and provenance. Keep legacy
CSV contracts and historical runs intact. Weekly news ages use New York
calendar buckets0through7,8through14,15through21,22through28. Digests may only
use their own bucket's dated evidence at the saved cutoff. API summaries are
inputs, not Gemini output. Preserve successful Gemini summaries bound to their
evidence. Failures stay blank with explicit status. Source and completion use
one atomic saved run budget.

Daily, weekly and monthly market reports use sourced evidence and price context.
State partial coverage. Missing source results cannot establish no event happened.
Keep original publication precision, retrieval dates and report dates distinct.

Guarded direct Finviz transaction percentages may fill matching fields with
source metadata and unknown reporting period. Form4 or holder sample estimates
stay separate. Yahoo total earnings growth must not fill quarterly EPS growth.
Preserve calculation definitions and known limits in SCREENER_CURRENT.md.

Fresh source mode must preserve provider usage/cooldown ledgers. Respect pacing,
daily/monthly limits and daily quota errors. Requests are not provider credits.
Groq and NVIDIA remain comparison only. Groq autonomous browser search is blocked
until provider enforced internal search and input token limits are verified.

Every requested feature belongs in config/screener_features.json with its actual
production caller, outputs, validation status and next action. Helper code or
a fixture alone cannot prove production integration. Check run_summary.json
feature_delivery at handoff for actual weekly counts and report artifacts.
Retain useful incomplete rows and optional failure reasons. Do not recollect
stocks to repair later phases. Keep user messages short and plain. Avoid
hyphens and dashes in new user facing prose.

## Launch continuity and recovery

Missing direct workflow dispatch tools do not mean GitHub launches are unavailable.
Discover GitHub tools by exact name and read their schema. Use Car Source.
The supported connector route is create_file on the working branch, adding only
outputs/research/source_requests/REQUEST_ID.json in its own commit.
The existing .github/workflows/source-screener-request.yml push launcher dispatches
research-screener.yml. Keep documentation and code edits in separate commits.

Submit the authorized request directly. The GitHub launcher checks current state
and active workflow runs before dispatch. Preserve the user's existing explicit
authorization across turns and compaction.
Request schema: enabled=true, action=collect, authorization=new_collection,
unique request_id, target in25/50/100/200/500; optional gpt_research=false,
gemini_digest=true, gemini_request_budget1..32, fresh_sources boolean.
Fresh sources must preserve quota ledgers.

After the create_file response, retain the returned commit SHA and request path.
GitHub Actions may take time to appear. Absence on the first check is not failure.
Use bounded launch confirmation checks with time to register, up to five minutes;
check the matching request result and Actions display title before any retry.
Read outputs/research/source_requests/results/REQUEST_ID.json for source_run_id
and source_run_url. DISPATCH_UNCONFIRMED requires recovery lookup of the same
request, never a second request or blind dispatch.
Provide the actual child collection URL and stop monitoring after confirmation.
If truly blocked, report the observed tool error and saved request status.
Do not claim controls are unavailable merely because a direct dispatch tool
is missing. This procedure is durable handoff context for future conversations.

## Small field comparison tool

Read docs/FIELD_LAB_README.md and docs/SCREENER_SOURCE_DIRECTORY.md for the implemented small test tool and source capabilities/limits. Settings are config/field_lab/digest_ten_template.json. First implemented adapters are the four weekly digest windows and NVIDIA/Groq/Gemini plain text models; other field adapters are explicit future work.

Mike authorized the build and one ten ticker digest comparison on November 3, 2026. Preserve this authorization across handoffs. Check outputs/field_test_requests and matching outputs/field_tests before any launch to avoid duplicates. The new .github/workflows/field-lab.yml accepts one new authorized outputs/field_test_requests/fieldlab_TIMESTAMP.json in its own commit. Build/docs commits must not include a live request. This is distinct from the main source collection launcher above.

Provide the confirmed field lab Actions URL after launch, then stop monitoring. Successful and failed case results, token reservations and actual usage are saved; the workflow appends outcomes to the existing change register. Format valid references do not certify factual quality. No production digest source is changed by a provider comparison.

