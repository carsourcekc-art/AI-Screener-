# Insider completion plan — October12,2026

Reviewed saved main `4f7b30c256e90380edf298e64e75b9426724ef8b`. Documentation and bounded diagnostics only; production code, frozen prompts and immutable snapshots were not changed.

## What actually failed

The241-row October9 full-validation artifact predates the XML/timezone repair. It is not the two-row canonical production file. Of241 issuers,223 failed XML parsing,11 were blocked by amendment resolution and7 had a verified empty filing window. Existing SEC requests already declare a contact and share an eight-starts/second gate. A blanket missing-header diagnosis is unsupported.

The existing collector plans up to150 eligible filings and two continuation pages, allows20 new verified XMLs per issuer, gives each issuer20 seconds and the entire insider stage90 seconds, and runs six workers. Immutable verified XMLs survive partial passes. Aggregate cache is same-target-date only. Raw-document storage expires after45 days and is bounded by4000 files/128 megabytes. A busy six-month universe can outgrow this; increasing concurrency alone will not finish the backlog.

## Individual fields

Exact output names are retained, including their existing abbreviations; descriptions explain them. The180D suffix means180 calendar days. Counts are transaction lines, not people or filings. Availability does not establish numerical accuracy.

| Exact field | Old full-validation availability | Current process/performance | Suggested action |
|---|---:|---|---|
| Insider Ownership | 161/241 (66.8%) | Yahoo held-percent value;161/241 present; tested alternatives disagree. | Fresh bounded retrieval and dated ownership validation; never infer insiders from nonfloat shares. |
| Institutional Ownership | 161/241 (66.8%) | Yahoo holder percentage;161/241 present; alternative aggregates disagree. | Preserve current values; validate report dates and denominator before replacing. |
| Insider Transactions % Est | 0/241 (0.0%) | Zero populated; complete transactions plus ownership/share denominator required. | Finish history, then separately repair trusted dated ownership inputs; retain disclosed estimate formula. |
| Insider Transactions % Basis | 0/241 (0.0%) | Zero in old baseline; recovered samples now explain Table I purchase/sale estimate. | Populate explanation even when denominator is unavailable. |
| Insider Buy Count 180D | 7/241 (2.9%) | Seven verified no-filing zeros; transaction-line count. | Complete every eligible filing before publishing count. |
| Insider Sell Count 180D | 7/241 (2.9%) | Seven verified no-filing zeros; transaction-line count. | Complete every eligible filing before publishing count. |
| Insider Buy Shares 180D | 7/241 (2.9%) | Seven verified no-filing zeros; same-class share amount. | Verify amount/direction/security class; do not combine incompatible shares. |
| Insider Sell Shares 180D | 7/241 (2.9%) | Seven verified no-filing zeros; same-class share amount. | Verify amount/direction/security class; do not combine incompatible shares. |
| Insider Net Shares 180D | 7/241 (2.9%) | Seven verified no-filing zeros; purchases minus sales. | Derive only from complete, compatible-class amounts. |
| Insider Buy Value 180D | 7/241 (2.9%) | Seven verified no-filing zeros; shares multiplied by filing price. | Leave missing if any eligible purchase price is unresolved. |
| Insider Sell Value 180D | 7/241 (2.9%) | Seven verified no-filing zeros; shares multiplied by filing price. | Leave missing if any eligible sale price is unresolved. |
| Insider Net Value 180D | 7/241 (2.9%) | Seven verified no-filing zeros; purchase value minus sale value. | Derive only from complete verified dollar amounts. |
| Latest Insider Transaction Date | 0/241 (0.0%) | Zero present in baseline; recovered GRC/NGVT now dated. | Latest eligible purchase/sale transaction inside180-day window; absence can be legitimate. |
| Latest Insider Transaction Type | 0/241 (0.0%) | Zero present in baseline; recovered samples report Sale. | Keep Purchase or Sale from actual transaction code. |
| Latest Insider Name | 0/241 (0.0%) | Zero present in baseline; recovered samples have reporting-owner names. | Read SEC XML; handle multiple reporting owners explicitly. |
| Latest Insider Relation | 0/241 (0.0%) | Zero present in baseline; recovered samples have officer/director roles. | Read reporting-owner relationship/title; missing XML text stays missing. |
| Insider Source | 7/241 (2.9%) | Only seven verified no-filing source labels in baseline. | Report SEC source only after full-window verification; source presence is not accuracy. |
| Insider Activity Flag | 241/241 (100.0%) | All241 status labels present;223 parser failures,11 amendment blocks,7 no-filings. | Add progress/completeness and concrete failure reasons; never count status as numeric coverage. |
| Insider Ownership Basis | 161/241 (66.8%) | 161/241 describe Yahoo input; holder report date unavailable. | Preserve limitations; add source report date when verifiable. |
| Insider Ownership Retrieved At | 161/241 (66.8%) | 161/241 have retrieval timestamps, not holdings report dates. | Store retrieval and source-effective dates separately. |
| Institutional Ownership Basis | 161/241 (66.8%) | 161/241 explain original holder percentage; aggregate scope unverified. | Validate provider holder scope/denominator separately. |
| Institutional Ownership Retrieved At | 161/241 (66.8%) | 161/241 have retrieval timestamps. | Keep date metadata; do not substitute it for report date. |
| Institutional Transactions % Est | 0/241 (0.0%) | Zero populated; incomplete dated holder-sample estimate; no frozen strategy uses it. | Keep individually listed but park precision work behind needed insider/news inputs. |
| Institutional Transactions Report Date | 0/241 (0.0%) | Zero populated because usable paired holder snapshots absent. | Revisit with complete dated holder snapshots when strategy needs this input. |
| Institutional Transactions Holder Count | 0/241 (0.0%) | Zero populated because usable holder sample absent. | Keep blank until verified sample; do not treat missing as zero holders. |

`Insider Ownership Source` and `Institutional Ownership Source` are populated241/241, including explicit Missing labels; they do not show100% ownership coverage. Internal columns such as `Insider Ownership Retry` and names ending `SECInsider` are merge/support outputs, not additional independent financial measures; the evidence file inventories each separately.

## New bounded result

Reused the actual current collector functions and existing verified raw-document cache for GRC and NGVT, with October9 as-of date. GRC completed in3.531 seconds, NGVT in9.145 seconds. Three HTTP requests succeeded,29 existing verified XMLs were reused and one new verified XML was saved. GRC: one sale line,5153 shares,$399975.86, latest August26. NGVT: ten sale lines,23297 shares,$1760091.88, latest August18. Both report Net Insider Selling.

**Both percentage estimates remain missing because both issuers lack the archived Insider Ownership denominator.** Recovering transactions does not solve ownership. These are warm-cache sample results, not full-universe reliability or backtest-valid source equivalence. An initial diagnostic adapter mishandled gzip on two index requests; after correcting that local adapter, the bounded rerun passed. Total requests across both attempts: five, with zero request retries.

## Build sequence

1. Save a durable catch-up queue for all current price-filter candidates, independent of whether a news-dependent strategy currently picks them. Each issuer record stores coverage window, exact submission pages, required accession manifest, verified/pending documents, amendment blockers, next retry and last progress. Round-robin incomplete issuers so one large history cannot monopolize work.
2. Run a separate bounded catch-up worker before the daily collection. Initial proposed limits:10 minutes per job, two issuer workers,100 HTTP requests, at most one retry only for recoverable status, eight-second request timeout and the existing shared SEC rate gate. Save each XML/checkpoint atomically; stop with useful partial evidence. These limits are starting settings to measure, not observed capacity.
3. Retain verified filings needed for the active180-day window plus a safety margin and amendment-linked originals. Separate immutable storage lifetime from live aggregate freshness. Budget capacity from measured eligible document counts and sizes;4000 files may be insufficient. Content hashes, exact accession/issuer and document-form checks remain mandatory. Audit corrections/deletions rather than silently trust eternal cache.
4. Complete submission metadata first; every overlapping continuation page must be checked. Histories beyond150 filings or two pages need bounded incremental queue paging, not fabricated totals or unbounded loops. An unfinished issuer remains explicit missing.
5. Use nightly SEC daily indexes for incremental discovery after initial six-month catch-up. Today's indexes are built after about10pm Eastern, so the evening screen cannot rely on that day's completed index alone. Use completed prior indexes plus bounded current issuer submissions/current-feed discovery before decision cutoff; reconcile against nightly indexes. Add weekly full/quarterly-index reconciliation for SEC corrections/deletions.
6. Do not blindly match index CIK or accession prefix to issuer tickers. An accession prefix can identify a submitting agent; ownership filings identify both reporter and issuer. Preserve the official filing route, parse actual XML issuerCik, and validate against the intended listed company. A bulk Form4 list alone does not eliminate the need to fetch/parse actual filings.
7. Preserve original and amended XML. Reconcile complete original/amendment families deterministically. Existing support only accepts uniquely linked full restatements in recent-only complete indexes. Expand partial corrections/chains/continuation coverage only after realistic SEC fixtures verify all changed/unchanged lines; unresolved families stay missing.
8. Treat codesP andS as open-market **or private** purchases/sales. Existing calculation uses non-derivative TableI rows; excludes grants, gifts, withholding, conversions and derivatives. It does not prove total ownership change. Keep existing directional formula and disclosed basis, rather than silently replacing R18 with three-month net dollars or an incompatible six-month metric.
9. Separately validate ownership/share denominators. Bounded Yahoo recovery and dated primary proxy ownership are candidates, not automatic replacements. Defining officers/directors versus all beneficial holders and report dates is necessary. Nonfloat complement is not insider ownership. Institutional percentage comparisons failed; leave accepted existing values while validating a general replacement.
10. Daily main collection reads finished/cache-backed history and performs bounded incremental updates; news has its own four-day window. Persist a public-availability timestamp and enforce filing acceptance time <= actual decision cutoff. Date-only filtering is insufficient for same-day backtests. Never insert a later amendment or article into frozen historical picks.

## Acceptance gates and updates

- Pilot30–50 actual filtered domestic issuers covering no filings, real purchases/sales, busy histories, amended filings and missing ownership. Target at least95% complete history status after bounded catch-up. Measure ownership availability and percentage-estimate coverage separately; this is a proposed target, not a guaranteed or achieved result.
- For ten completed issuers independently check every eligible transaction line against original SEC XML. Counts and compatible share totals must match exactly; dollar differences must trace to documented source-price precision. Latest names/roles must match the specific transaction's reporter.
- Every issuer called complete must have all relevant index pages and required documents accounted for. Unknown price can still permit count/share fields but leaves dollar fields missing. Genuine no-filings/no-eligible-transactions is a checked zero only for those aggregate fields; it does not establish zero total ownership change.
- Require three consecutive genuinely new scheduled files, finished within configured deadlines, with per-field coverage, failures, cache reuse, queue remaining and age. A skipped/reused immutable snapshot cannot pass fresh collection acceptance.
- Exercise interrupted worker, request timeout,403/429, invalid XML, corrupt cache, duplicate accession, missing continuation, amendments and requests after deadline. Each must terminate and resume without losing validated documents, publishing partial totals or duplicating trade lines.
- Emit progress at least every30 seconds: issuers complete/remaining, verified filings saved, request count, time remaining and last successful checkpoint. If no progress for60 seconds, stop that source pass, save partial results and report its concrete blocker. Bound CPU parsing as well as network waits; job-level timeout must cover shutdown of workers.
- Existing frozen prompt checks must pass. Ownership disagreement must not be disguised by high filled-cell coverage or translated into a different strategy input.

## Sources and evidence

Official SEC access/index guidance: https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data
Official Form4 instructions: https://www.sec.gov/about/forms/form4.pdf
Local evidence: `docs/evidence/insider_completion_review_2026-10-12.json`.

No new API key is needed for direct SEC work. Optional vendor feeds may accelerate discovery, but require complete-window checks and raw SEC provenance before becoming trusted strategy inputs. This plan is not an implemented background worker.

## Why the recovered percentage is still blank

GRC and NGVT each have a complete checked purchase/sale history in this warm-cache test and finite archived Shares Outstanding. Both archived Insider Ownership cells are empty, so the numerator is known but the ownership denominator is unknown. The formula is: current estimated insider shares = ownership percentage divided by100 multiplied by shares outstanding; inferred prior insider shares = current estimated insider shares minus net purchased/sold shares; directional estimate = net purchased/sold shares divided by inferred prior insider shares multiplied by100. It also requires compatible common/ordinary class and a positive prior-share denominator. Do not supply invented ownership or zero to force this field to populate.

Potential trusted ownership evidence is an issuer's dated annual proxy statement beneficial-ownership table. It requires explicit officer/director/group scope, same share class and documented denominator; it can be many months old and is not automatically a substitute for Yahoo's all-insider aggregate. Research can separately evaluate clearly named `Net Insider Purchase/Sale Shares (180 Days)` or `Net Insider Purchase/Sale Value (180 Days)` using existing recovered fields; these are different measures and must not silently replace the frozen R18 percentage input.

A pure existing history-planner check rejected an October10 amendment and October12 filing for an October9 date cutoff. Current collector/cache loading first selects eligible filing dates, so later cached filings are not pulled into the window by cache presence alone. Same-day acceptance times are still not enforced in current code; the two-issuer diagnostic is date-level only and cannot certify a historical intraday decision cutoff. The background implementation must store/check SEC public acceptance timestamps in Eastern time converted to UTC before releasing values.
