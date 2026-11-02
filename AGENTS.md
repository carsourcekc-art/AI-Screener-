# Current operating instructions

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
request push launcher. Check current state and active jobs. Create one unique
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
