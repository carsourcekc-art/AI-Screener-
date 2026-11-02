# Finviz format, API usage and launch handoff

Current range decision: Mike confirmed five year high and low replace the
reference lifetime columns. The primary still has 72 fields. Its two range
columns show percentage distance from the five year extremes, and details
retain actual prices and source context. The original reference helper
remains available for historical formatting only. This overrides the earlier
lifetime output discussion below.


The working branch remains `planning/api-improvements-20261029-oul8h6`.
This batch changes code and saved data presentation. It starts no collection,
provider request, workflow, schedule or new model comparison.

## Delivered views

New collections retain the existing `extended.csv` and `screener.csv` contracts.
The primary user download is now `finviz.csv`: the exact 72 column names and
order from the supplied `1030smuni.csv`, using its displayed units, percentage
suffixes, numeric precision and date shapes. `screener_details.csv` preserves
every supplied internal field in its original units and precision. It includes
the original primary values, so display rounding cannot discard evidence.
Both final and recoverable partial outputs get the views. Reviewed research
completion also refreshes these views from the reviewed raw frame.

The source receipt hashes both views. Publication verifies their hashes,
ticker order and row count and reads their committed bytes back. The artifact,
Actions completion summary and handoff point to the primary view and details.
The legacy files and immutable original runs remain available.

A separate preview in `outputs/format_previews/2026-11-01/41339682868` uses the
25 saved raw rows from run 41339682868. It has 72 primary and 429 detail columns.
The saved source data predates the news quote/profile title filter repair;
this formatting preview does not certify or repair its historical headlines.
Its README and export report identify the source and remaining limits.

## Field meaning

The bounded existing Finviz quote fallback now also reads its explicitly
reported insider and institutional transaction percentages. These remain
distinct from Form 4 activity estimates and partial holder samples. Direct
reports retain source URLs, definitions, retrieval times and an explicit
unknown reporting period. This route is covered offline; no new live coverage
claim is made. See `FINVIZ_FIELD_GAPS_2026-11-01.md`.

Lifetime high and low distances remain blank without explicit lifetime
evidence. Five year prices and distances remain in details. Source date-only
records stay date-only. Provider input bases and indicator lookbacks are
audited in `FINVIZ_EXPORT_REFERENCE_2026-11-01.md`; formatting does not establish
identical Finviz values. A zero-loss RSI bug was corrected so rising histories
return 100 after the existing warmup.

## Launch policy and continuity

The request launcher exposes the actual child collection URL in its persisted
result and Actions summary. The coordinator must give that clickable link
when confirming launch. Afterward there is no continuous status or log polling.
Checks are allowed when the user asks or a test needs bounded troubleshooting.
No inactive conversation or saved instruction is claimed to monitor a job.

The latest saved source pointer is run 41339682868. Earlier combined research
results are retained as history. The long hold profile and output, shared
collection design, broader TradingView versus Yahoo trial and combined company
news summaries remain future work. See the existing next batch and shared
data plans. Schedules remain off and another live test requires an explicit
user start.

## Actual workers

The coordinator used three actual research workers through conversation agent
controls. `finviz_export` used GPT 6.1 Sol High; `api_nvidia_audit` and
`run_links_policy` used GPT 6 Luna Max. Their canonical task IDs were
`/root/finviz_export`, `/root/api_nvidia_audit` and `/root/run_links_policy`.
These names describe actual launched workers, not scripted roles. The
coordinator reviewed integration and the final isolated working copy.

## Validation receipt

The final combined 24 focused suites passed 240 tests and 48 subtests.
All eight frozen prompt files verified, changed Python compiled, and the
saved preview passed exact header/order, ticker preservation and full raw
detail comparison. Tests used pandas 2.3.3 and NumPy 2.2.6. Existing pandas
fragmentation/deprecation and pytest helper-class warnings remain. These
checks used fixtures and saved data; they establish no new provider coverage
or measured live speed improvement.

Quota and NVIDIA findings are in `API_QUOTA_NVIDIA_REVIEW_2026-11-01.md`.
The latest sample was below its source ceilings; more calls alone do not
prove better coverage. Shared pacing, reset-header handling, reservation
timing and the Alpha Vantage per-run cap were corrected. NVIDIA succeeded in
the corrected saved comparison but remains outside normal production runs.
