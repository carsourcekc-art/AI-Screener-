# Current continuation: November 1, 2026

The latest completed validation is run 41339682868 with 25 rows. Read
`docs/FINVIZ_API_DELIVERY_2026-11-01.md` for the current offline repairs,
Finviz output contract, API audit and remaining live validation.
The older run references below are historical. No collection was repeated.
Long hold rankings and combined company news summaries remain future work.

# Work plan: Luna Batch 1 and Sol Batch 2
Date: October 31, 2026. Status: Luna Batch 1 and Sol Batch 2 code work completed. Local Sol checks passed; live validation awaits Mike's manual start.
Repository: carsourcekc-art/AI-Screener-
Working branch: planning/api-improvements-20261029-oul8h6
Review baseline: eef6338da4c648f2c9f28cb1c5e3aaf172b38c75
Preserve main and the existing original backup. Keep schedules off.
Mike authorized the Luna reporting and documentation batch on November 1, 2026.
Mike subsequently authorized Sol Batch 2 and multiple agents. Its implementation
and local verification are now complete. See docs/SOL_BATCH_REVIEW_20261031.md. It does not authorize a new request file,
provider/model calls, workflow dispatch, restarting a run, or live tests. Mike
manually starts each test.

## Recommendation
Use one shared data collection system with separate short hold and future long
hold filters and output files. Collect common data once. Keep the existing short
hold purpose first. Design the shared storage and profile interface now, but do
not invent or activate a long hold strategy yet.

Save a dated broad basic snapshot before strategy selection, plus the detailed
short hold CSV. Later add a long hold CSV using its own filters and update cadence.
A basic row must not look as though it received news, filings, or full history
research. Mark which stages actually visited it. Preserve delisted/changed
identities and original dates for future research; a current listing snapshot
alone is not a historical backtest dataset.

## Verified current state
The last authorized source run, 41245900496, succeeded and saved 25 selected rows.
This is source job success with field gaps, not proof of all-field accuracy.
Source directory: outputs/research/2026-10-30/41245900496
Pinned output commit: a6d2a98891ae8aa4bdbc8ede34d7365615288694

Measured:
* Actions run: 8 minutes 53 seconds. Collection step: 8 minutes 11 seconds.
* Main news stage: about 5 minutes 30 seconds, based on stage transitions.
  This excludes any later news catchup, and stages can contain several sources.
* Existing Alpaca bulk historical prices: one request in 0.873 seconds;
  23 accepted tickers, with two rejected for insufficient history/volume conflict.
* Discovery saved 2,573 basic rows. These are provider-filtered US stocks, not
  every unscreened US listing. Saved universe filters include price, volume,
  market cap, exchanges, and country; future long hold needs may differ.
* Collector Yahoo report: 56 requests. Discovery separately recorded 13 requests.
  These counts do not describe every request from every package/stage.
* Financial priority stage: 13 requests, one analyst rating fill.
* Finviz 1.5.0 is installed and integrated for five compatible missing fields:
  Shares Float, Insider Ownership, Institutional Ownership, Short Float,
  Short Ratio. Local live CTY probe returned two ownership values.
* Actual GitHub run Finviz report: attempted=0 and filled=0. CTY lacked history
  and was outside the 24-row main detail path, then was retained in the final
  25-row export. Review the late retained-row merge and eligibility path before
  calling the Finviz production integration validated.
* Daily Digest: 11 populated; 22 rows had current news; three had no matched news.
  Ledger recorded one Gemini request with allowance eight. Missing digests were
  not caused by exhausting that allowance.
* Exact Insider Transactions and Institutional Transactions: zero populated.
  Form 4 activity estimates are separate and must not replace those definitions.

Already present:
* TradingView scanner requests in batches of up to 200 selected symbols; float,
  financial fields and dated ratio candidates. It is not yet a broad first scan.
* Alpaca bulk price/history adapter, Yahoo, SEC financial/Form 4 work, FINRA OTC
  short-interest archive/history paths, multiple news APIs, and rolling news.
* Original broad basic rows and selected detailed rows are already saved.
* Gemini production digests; Groq/NVIDIA exist in the isolated comparison,
  not as a completed production digest/search fallback chain.

Known unresolved news defects from the saved comparison:
* Headline/summary/date/URL association can borrow a summary from another week
  or another article, notably ABG, HTB and HLF.
* Grouped evidence IDs such as [ACRS-2, ACRS-3] are wrongly rejected in the
  production digest checker; the isolated comparison checker was corrected.
* Some QMCO evidence is generic quantum computing/crypto news, not company news.
See outputs/ai_comparisons/compare3-20261031T091551Z/review/REPORT.md.

## Batch 1: Luna Extra
Purpose: make results and bottlenecks clear without changing collection logic.
Status: completed in code and documentation on November 1, 2026. See
`docs/LUNA_BATCH_2026-11-01.md` and `docs/SOURCE_INVENTORY_2026-11-01.md`.

L1. DONE. Produce one current source inventory.
For each source record implemented route, what fields it can supply, current
configuration known without exposing secrets, last actual attempt/result,
and quota/cooldown evidence if available. Distinguish added code, configured,
attempted, and measured useful fills. Do not treat inherited values as new fills.

L2. DONE. Add simple saved run reporting through existing report hooks.
Record stage duration, provider request/failure/retry counts, cache uses, and
accepted new fills per field. Record skipped reasons including no eligible rows.
Use one run total and separate collectors so requests are not counted twice.
Unknown totals/dates stay unknown. Recording these counters must not itself make API or model calls. Tests are
left for Sol's review; no test was run in the Luna batch.

L3. DONE. Improve the short completion report and CSV delivery.
Show the actual Actions URL, actual saved CSV download, rows retained, key gaps,
and the five slowest stages/providers when timings are available. Keep reporting
quiet during a run. Preserve existing partial/failure delivery.
Record retrieval time separately from data/report date; explicitly say unknown
when the source supplies no date. Do not change a successful value's original age.

L4. DONE. Update current operating documentation.
Link this plan, the source inventory, existing future market-summary idea,
the latest known completed run and manual start rule. Clarify broad basic data
versus detailed researched data. Preserve historical instructions as history.
Do not change filters, source order, financial definitions, model routing,
research budgets, universe discovery, frozen strategies or schedules.

Luna handoff: saved in `docs/LUNA_BATCH_2026-11-01.md`. No tests were run and
no live test was started. Sol subsequently reviewed and corrected the implementation;
see docs/SOL_BATCH_REVIEW_20261031.md for current results.

## Batch 2: Sol High
Implemented after Mike's explicit authorization. Luna's changes were reviewed,
including a corrected startup error. See docs/SOL_BATCH_REVIEW_20261031.md.
S3 keeps Yahoo detail/history work until a measured comparison supports substitution.

S1. Correct collection paths before adding sources.
Ensure compatible missing Finviz fields on all retained selected rows are visited,
including CTY-like rows that lack price history. Preserve good existing values.
Check ticker identity, units, field export/provenance, dependency install, unknown
source dates, wrapper timeouts/retries, pacing and stopping after blocking/quota
errors. A current undated Finviz snapshot must not be represented as a fact
available at an older historical cutoff.
Test the final pipeline after retained-row merge, not only the isolated function.

S2. Fix news and digest correctness and expensive repeated work.
Correct story association and issuer matching, including the documented saved
examples. Accept grouped references only when every ID belongs to that ticker.
Use small bounded digest inputs, complete accounting and explicit omission/error
statuses. Preserve news when summaries fail. Respect daily quota errors and
Retry-After. Never enable unbounded Groq browsing; a prompt is not a token cap.
Investigate why only 11/22 current-news rows produced accepted digests.
Any new Groq/NVIDIA production fallback needs separately bounded text-only inputs,
a declared token/request allowance, and a documented test proposal before live use.

S3. Prepare and implement an optional bulk-first path for later comparison.
Test the design offline against saved responses before changing defaults.
Use TradingView to obtain the chosen broad snapshot fields; use existing Alpaca
bulk history where accepted; request Yahoo/other sources only for needed gaps.
Reuse the existing scanner connector instead of adding competing wrappers just
for their advertised field count. Keep source identity, session/date, units,
adjustments, currencies and matching fiscal periods. Preserve fallback checks.
Do not remove price-history fields that a quote snapshot cannot reproduce.
Use bounded parallel work only where provider limits and shared budgets permit.
Keep the current path selectable until a manually authorized comparison proves
coverage, value agreement and run reliability, alongside actual elapsed time.
A 25-row duration must not be multiplied by twenty as a reliable 500-row forecast.

S4. Establish the shared short/long data foundation.
Retain existing broad basic snapshots and document filters that already exclude
stocks before saving. Separate collection scope from strategy filters. Define
short hold and future long hold profiles and file contracts using one shared
source layer. Do not build the long hold ranking/strategy now.
Propose retention and compression before expanding large histories; avoid copying
the same news archive into every run indefinitely or growing GitHub storage without
a plan. Do not delete saved history, add paid storage, or create schedules.

Sol handoff: reviewed code, focused regression results, exact remaining gaps,
source/field/definition changes, and ONE proposed user-started comparison test.
Provide a concrete comparison plan covering elapsed time, per-field counts,
missing small-cap listings, value/date disagreements, failures, and cache state.
No live test or new screener request without Mike's explicit start.

## Source priorities after the above is reliable
1. 8-K filings and relevant EX-99 press releases: new official news evidence.
2. Offering/ATM disclosures: separate registered capacity, announced sale,
   pricing, completion and actual issuance when disclosed. Store dates/links.
   A shelf registration alone is not proof that shares were issued.
3. 13D/13G disclosures: named large beneficial holders, reported ownership,
   filing and event dates, amendments and links. They are not a complete
   institutional ownership/transaction dataset.
4. Selected press release feeds as news backups, with company matching/deduping.
5. Improve listed-stock short-interest coverage after auditing existing FINRA
   OTC coverage. Daily short-sale volume must have separate fields.
6. Large SEC nightly bulk datasets only if measured savings justify a shared
   cached update; do not download the entire database for every 25-row run.

Defer an Android app, new long hold rankings, more small quota APIs, open-ended
model news research and full market reports while completing this reliability
and speed work. The daily/weekly/monthly combined ticker news idea remains saved
in docs/FUTURE_NEWS_SUMMARY_IDEA_2026-10-31.md.

## Review instructions
Sol may revise priorities and assignments before either batch starts. Explain
material changes in plain language. Plans do not change the selected model.
Use the actual conversation model and do not claim another model/agent ran.
Neither batch is authorized merely because this document exists.

