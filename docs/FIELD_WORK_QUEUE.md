# Field work queue

Latest follow-through: batches23/24 fix bounded current-five-year retries,
malformed insider identity caches, failed aggregate reuse, hidden failure flags
and queued duplicate-day collection.550 tests+31subtests pass. Yahoo live retry
still failed25/25; GitHub SEC access awaits the new probe. Current short authority:
FIELD_STATUS_CURRENT.md. Older batch notes below are historical and do not
reopen accepted ratios or five-year definitions.

Updated: 2026-10-09 UTC. This is the current queue; historical unresolved lists in the handoff do not override it.

## Current source batches — October 9

Today's supplied Finviz reference is `109Smuni.csv`: 402 rows, 72 columns, SHA256 `6fc96771befdd1d59618ae90478968ca7358984aaeadd3acb8a79b4141bfd29e`. New source comparisons use this reference and explicitly check dates and price alignment; the older October 7 comparison is not current verification.

The source batches are completed and integrated. **Quick Ratio and LT Debt/Equity are accepted for daily use with documented exceptions**: dated eligible values match356/356 Quick at rounding and359/359 LT at max(0.01,5%), with357/359 LT at rounding. Their source search leaves the active repair queue; the next fresh production file checks integration population separately. Durable insider XML recovery and bounded issuer news feeds are implemented/live tested. Ownership alternatives failed comparison and are not promoted. See [FIELD_STATUS_CURRENT.md](FIELD_STATUS_CURRENT.md) for the short authoritative status and [AUTONOMOUS_PROGRESS_2026-10-09.md](AUTONOMOUS_PROGRESS_2026-10-09.md) for the batch evidence. Existing accepted fields remain closed.

Institutional Transactions precision is moved out of active work: no current frozen strategy uses it and no complete current/prior aggregate source was verified. Preserve the existing sampled estimate, column and metadata; reopen for an actual strategy need or verified general source.

**Trades is removed from the active backlog.** Current frozen strategies do not use daily market trade count. Preserve its column and existing behavior; do not spend further implementation time unless a strategy needs a defined count. A possible aggregate-count source is documented in [BATCH_18_LOW_VALUE_FIELDS_2026-10-09.md](BATCH_18_LOW_VALUE_FIELDS_2026-10-09.md); feasibility is not accuracy acceptance.

Plugin news trials found useful headlines but also a ticker-tagged article about a different issuer. Ticker tags alone are insufficient. Daily source recovery should use bounded public feeds with issuer, publication time and canonical URL checks, without requiring a daily AI research pass.

This section supersedes historical next-step lists below. The pending fresh daily-file check remains separate from these active source repairs.

**Next independent pass, completed while the saved daily job runs:** batch20 removes the blanket>20 insider-history rejection by separating150 checked metadata records from20 new XML requests, with existing20s/90s deadlines. Cached records remain usable after the request cap; incomplete histories stay blank. Required recent-index arrays cannot become false zero. Batch22 reuses websites already returned in selected-company enrichment to help news recovery despite old fundamental-cache records. Full local464 tests+31subtests and eight frozen prompts pass. These changes do not modify the running job's checkout or old snapshots. Batch21 additionally implements strict full-restatement reconciliation only after exact original linkage and complete whole-window resolution. Complex amendments and current issuer coverage remain unresolved; no amendment values are guessed. The short current authority remains FIELD_STATUS_CURRENT.md.

## Rules and batch rhythm

Preserve every working column and accepted field. Repair source/date/unit/denominator/calculation rules for all eligible tickers; never add ticker-specific values or routing. Existing fields remain the main workstream: normally tackle 3–5 related fields per batch, and add useful derived fields when they share available inputs. Save each completed independent batch to GitHub with evidence and the next step.

Statuses: **accepted** = adequate saved comparison for daily use; **implemented** = code/process checked, with any live check named separately; **open** = active repair/evidence task; **later** = retained for another batch when new evidence or a general solution is available. Later does not mean deleted, rejected forever, or completed. Do not reopen accepted fields over minor differences or silently promote coverage to accuracy.

All existing output columns remain retained, including source/status metadata and existing working technical/fundamental columns without a separate acceptance study. This file tracks the known repair/validation backlog, not a claim that every existing column has been independently validated.

## Latest autonomous work pass: implemented, awaiting one fresh output

Five agents worked on separate owned modules/tests; root reviewed and integrated shared collector changes. Ratio recovery and scheduler health were saved independently; news/insider/drawdown changes were integrated together. Full local suite: **344 tests +31subtests**, eight frozen prompts verified, collector and dispatcher compile.

| Group | Completed/tested | Next check |
|---|---|---|
| Run health | ET gate, bounded retry crons, durable collected/existing/skipped/failed records, missing-output failure and failure-only health commits | One real scheduled collection; GitHub can still omit all triggers |
| News (four outputs) | News Status, News Count24H/Lookback and Daily Digest AI Status distinguish failed/partial/observed-empty feeds; preserved dated evidence; old same-session caches migrate once | New-file statuses and headline coverage; no daily grounded-AI expansion |
| Insider history (eight count/share/value outputs) | At most two validated continuation indexes within existing issuer/stage/filing limits; accession dedup; fail incomplete history; schema6; standalone recent-history path preserved | New-file population; this is one coverage fix, not eight new accuracy acceptances; amendments remain later |
| Three drawdowns | Maximum Drawdown(20D/63D/126D) from existing adjusted closes and complete sessions; no requests, no lookahead, missing inputs stay missing | New-file population and source checks |
| Ratio cache | Malformed tables use targeted refresh; unavailable tables clear stale LT status/date/basis | New LT population check; Quick/LT precision remains later |

See [AUTONOMOUS_PROGRESS_2026-10-08.md](AUTONOMOUS_PROGRESS_2026-10-08.md) for the exact15-output work pass and morning evidence. These are implemented process fixes/additions, not15 newly accepted numerical fields. All earlier accepted fields remain closed.

Morning investigation: no Oct8 morning snapshot or recorded morning trigger at checkpoint. An older delayed morning schedule returned success after doing no work. The scheduler repair now records that distinction; Oct8 morning was not fabricated using afternoon prices. Scheduler CI run37826600608 succeeded (254tests+22subtests,8 frozen prompts) with explicit **existing Oct7 evening** status. Ratio commitb1298813dc3de36659bfefd18899bb4ebc577b70 passed both GitHub checks.

**Automatic follow-through:** each verified snapshot saves descriptive outputs/field_coverage/{kind}/{date}/{run-id}.json with finite value counts, missing columns, status distributions, source SHA/timestamps and new/reused flag. It never promotes coverage to accuracy; inherited morning values remain explicit. Reporting failures are visible in run health. Field CI at ec521f0265f512c60b1121053bb67aad9f6f6623 passed both checks (339+31subtests,8 frozen prompts); final coverage addition local and GitHub Daily run37827972419 passed344+31subtests,8 frozen prompts. Automatic reporting was verified and saved against the actual289-row reused Oct7 CSV (snapshot_is_new=false); fresh-field population remains pending.

**Next action:** inspect one genuinely new scheduled artifact for these15 outputs plus prior Average Dollar Volume(20D), ATR %, Institutional Transactions and archive/profile coverage. Keep original precision/source hard cases later until a new practical source/evidence appears. Do not recycle tested processes as unresolved code repairs or reopen accepted fields over small differences.

## Latest batch: three daily-use acceptances and shared news repair

| Field/process | Current status | Evidence / remaining check |
|---|---|---|
| Shares Outstanding | **Accepted for daily listed-share use with source exceptions** | Saved full population; tested same-response share/float basis. Indirect Finviz-derived reference 252/281 within 1%; no direct Shares Outstanding column is available. Scope/date/multiclass limits remain explicit. |
| Float % | **Accepted for daily use with source exceptions** | Actual-helper research replay 288/289 valid; 260/282 within 1 pp, median 0.0311 pp. Twenty-two larger source discrepancies remain documented; no false precision/exact-match claim. |
| Total Debt/Equity | **Accepted for broad daily screening with source exceptions** | Median paired difference 0.00361; broad cutoff classification agrees 248–250/253. Precision and large minority discrepancies remain limitations, not recurring repair tasks. Values/providers/filters unchanged. |
| Quick Ratio; LT Debt/Equity | Repaired processes remain completed; specific evidence tasks retained | Quick broader source comparison remains later. LT dated/missing-only fallback needs one new-output population check. Do not repeat completed batch7 calculation repairs. |
| News issuer matching | **Implemented/tested shared fix**; next new-output check | Normalize moved "The" and truncated comma-delimited legal endings without weakening issuer-word, date, URL or peer checks. Bounded AI web trial verified two current issuer releases; automated daily AI web search is not enabled. |

Applied on main at `2ff3a44ceed54496acc5fd73a5ab8c7789f3fe04`; both GitHub checks passed with 225 tests and 22 subtests, eight frozen prompts verified. Oct7 output was skipped unchanged; the next-new-output check remains separate.

See [BATCH_8_RESULTS_2026-10-08.md](BATCH_8_RESULTS_2026-10-08.md) and its compact evidence file. These purpose-based acceptances follow Mike's approximate daily-use preference; do not promote them to exact Finviz equivalence or historical reconstruction.

Historical batch8 next step is superseded by the autonomous work pass above. Drawdowns are now implemented; remaining ownership/transaction precision and headline completeness require new evidence, not repetition of completed repairs.

## Previous batch: Quick Ratio and two debt/equity fields

| Field/process | Status | Completed work / remaining evidence |
|---|---|---|
| Quick Ratio | SEC validation/cache repair implemented/tested; broad provider accuracy later | SEC facts require valid dates, accession, finite values and no conflicting latest facts. Reject negative/inconsistent numerator components, invalid denominators and nonfinite results. Recheck stored components before applying cached candidates, with no requests/cache purge. Existing 13-source sample comparisons still pass. Retained-provider Source/Basis/Retrieved At attributed without changing numeric values. |
| LT Debt/Equity | Dated calculation and missing-value fallback implemented/tested; next new output coverage | Choose latest eligible period regardless of column order; reject stale/future periods, conflicting columns/rows and invalid amounts. Known same-period aliases retain scope in Basis; zero debt/negative equity remain real values. Added missing-only SEC LongTermDebtNoncurrent / StockholdersEquity fallback using already downloaded facts, without replacing existing finite ratios. |
| Total Debt/Equity | Accepted for broad daily screening in batch8; precision exceptions documented | Yahoo /100 and FMP ratio handling remains unchanged and tested. Source/Basis/Retrieved At identifies matching normalized retained inputs; mixed selected-provider data stays explicitly unverified. No substitution of total liabilities for borrowing debt. |
| Advanced ratio cache | Completed/tested process | Field-specific ratio schema 1 saves raw balance sheet for no-request period rechecks. Refresh only institutional and/or LT source needing migration; preserve unrelated revenue and source inputs, including during provider failure. |

All 210 tests and 22 subtests passed locally; eight frozen prompts preserved. Broad saved comparisons remain Quick 67/269, total debt 212/253 and LT 8/24 at the previously documented tolerances; this batch closes demonstrated process defects, not those accuracy studies. No new live calls or identical comparison reruns. See [BATCH_7_RESULTS_2026-10-08.md](BATCH_7_RESULTS_2026-10-08.md).

Batch7's former next step (drawdown additions) is deferred by the batch8 original-field priority above.

Applied on main at `fd219ee30328cbbcaba7c31b74adc3844c6f7cd3`. Both GitHub checks passed: 210 tests and 22 subtests, eight frozen prompts verified. Existing Oct7 snapshot skipped; next-new-output live evidence remains pending.

## Previous batch: Institutional Transactions and source

| Field/process | Status | Completed work / remaining evidence |
|---|---|---|
| Institutional Transactions % Est | Unit/date/sample calculation repaired and tested; broad accuracy acceptance later | Removed magnitude-based unit guessing; known Yahoo raw pctChange fractions retain their units even above 200%; other numeric aliases are not guessed, explicit percent strings are supported. Require finite amounts, recoverable prior positions and one dated, nonfuture/nonstale reporting period. Invalid rows cannot silently become a partial aggregate. Verified identical holder records deduplicated; conflicting duplicates rejected. |
| Institutional Transactions Source | Completed/tested provenance process | Source plus Basis, Status, Report Date, Holder Count and Retrieved At retained in final CSV. Explicitly a listed-holder sample, not total institutional ownership; exited/unlisted holders and filing availability are unknown. No claimed historical ownership reconstruction. |
| Institutional cache | Completed/tested process | Field-specific schema 1 saves raw holder inputs for no-request date/unit rechecks. Fresh legacy entries refresh only institutional holders; saved accepted revenue/debt fields are preserved without new calls to those sources. |

Saved comparison: 27/289 output values; 26 comparable with Finviz, only 1 within 0.5 pp / 4 within 1 pp, median absolute difference 6.3499 pp. This is not close enough for accuracy acceptance. One bounded live source sample was rate limited (HTTP 429), so no fresh coverage improvement is claimed. See [BATCH_6_RESULTS_2026-10-08.md](BATCH_6_RESULTS_2026-10-08.md); comparison inputs are retained under docs/evidence.

Shared calculation/source attribution tasks are closed as implemented/tested. Keep broad population and total-ownership comparability separate; do not repeat the same failed comparison. The ratio batch is now completed/tested in batch 7; source accuracy remains a separate later task.

Applied on main at `58516bdd33323a26f8967f5d320e26c8cfc182f0`. Both GitHub checks passed: 181 tests and 22 subtests, eight frozen prompts verified. Existing Oct7 snapshot skipped; next-new-output coverage remains pending.

## Previous batch: five insider transaction fields

Shared calculation defects are **fixed/tested**, not five recurring open calculation tasks. This is process completion; broad live population and Finviz equivalence are separate evidence tasks. See [BATCH_5_RESULTS_2026-10-08.md](BATCH_5_RESULTS_2026-10-08.md).

| Field | Status | Completed process / remaining evidence |
|---|---|---|
| Insider Buy Count 180D; Insider Sell Count 180D | Implemented/tested | Count verified Table I P/S transaction lines in the actual date window; preserve identical legitimate lines; duplicate accessions fetched once. Complete checked histories with no P/S produce zero; failures, ambiguous amendments and missing date/code evidence stay missing. Next new daily output checks population. |
| Insider Net Shares 180D | Implemented/tested | Missing/invalid shares or unknown/mixed security classes cannot become zero or a combined share denominator; valid counts remain available. Next new output check only. |
| Insider Net Value 180D | Implemented/tested | Missing/invalid prices affect dollar totals, not valid counts/shares. Preserve valid buy/sell side separately; unknown net value cannot imply flat activity. Next new output check only. |
| Insider Transactions % Est / % Basis | Calculation safeguards implemented; accuracy acceptance later | Finite current inputs, plausible ownership percentage, known single common/ordinary security title and positive implied prior denominator required. Retains canonical directional estimate but explicitly excludes non-P/S changes and discloses unverified class/report-date alignment. Not accepted as Finviz total ownership change. |

Insider cache schema **5** invalidates older aggregates and still requires matching ownership/shares inputs. Related buy/sell shares/value/latest metadata use the same repaired process. No ticker-specific values/routing, new provider calls or increased request budgets.

**Parked separately:** exact amendment-to-original-line reconciliation; access/filing-budget limits and older submission pages; source/class/report-date alignment and Finviz ownership-change equivalence. These are not undone calculation repairs. Institutional Transactions/source was addressed in batch 6. Next new daily output still checks insider population once; hard insider source cases remain later.

Applied on main at `4af725e249c06c49ea786026c00e1062305818ee`. Both GitHub checks passed; 151 tests and 22 subtests plus eight frozen prompts verified. Oct7 existing snapshot skipped; next-new-output live evidence remains pending.

## Previous batch: five shares / ownership fields

| Field/process | Status | What changed / next evidence |
|---|---|---|
| Shares Outstanding | Accepted for daily listed-share use in batch8; indirect-reference limits documented | SEC fallback uses dated positive instant shares only, never EPS average shares; unidentified legacy share cache cannot hide this fix. Where accepted TradingView float and current listed-share count match in the same response, use that base with recorded scope/source. No cap changes. |
| Float % | Accepted for daily use in batch8 with minority source exceptions | Explicit denominator/source; invalid pairs remain missing; reviewed SEC class/quarter bases preserved. Saved research replay valid 288/289; 238/282 within 0.5 pp, 260/282 within 1 pp; batch8 accepts daily use with these minority source exceptions, not exact equivalence. |
| Insider Ownership Source | Completed/tested process | Assigned from actual matching fundamental input independently of SEC transaction availability/budget; retrieval timestamp is distinct from unavailable holder report date. This closes source attribution, not ownership-value accuracy. |
| Insider Ownership; Institutional Ownership | Retained; source comparability later | Oct7 saved output both 289/289. Insider only 106/283 within 0.5 pp; institutional 23/283. Values are preserved; no replacement/zero filling or invented historical date. Added explicit ownership basis/retrieval metadata and Institutional Ownership Source. |

Related safeguard (superseded by batch 5 schema **5**): insider cache schema **4** required matching ownership/shares inputs. The XML repair from batch 3 remains implemented; transaction-source coverage still awaits next new output. See [BATCH_4_RESULTS_2026-10-08.md](BATCH_4_RESULTS_2026-10-08.md).

## Previous completed batch: insider process + two calculated additions

| Field/process | Status | What changed / next evidence |
|---|---|---|
| Average Dollar Volume (20D) | Implemented; next new output check | Mean of daily Close × Volume over 20 completed sessions including target session, in dollars/day. Requires 20 valid observations; missing/negative/nonfinite volume stays missing. No extra provider calls. |
| ATR % | Implemented; next new output check | Existing 14-session Wilder ATR divided by target close × 100, in percentage points; invalid/nonpositive close stays missing. Existing ATR is preserved. |
| Insider Transactions % Est / % Basis and SEC insider family | Open; general XML repair implemented | Remove SEC xslF345X display directory to request raw ownership XML; support optional namespaces; reject invalid/missing documents instead of aggregating partial history. Cache schema is now 5 with denominator-input checks and corrected aggregation; raw XML repair remains applied. Raw SEC sample and actual-function offline tests pass. Broad population, ownership-change equivalence, filings limits, historical coverage and amendments remain open. See BATCH_3_RESULTS_2026-10-08.md. |

## Existing fields still needing work

| Order / group | Exact output fields | Status and next step |
|---|---|---|
| 1: insider calculations / R18 | Insider Transactions % Est; Insider Transactions % Basis; Insider Activity Flag; Insider Source; related counts/shares/value/latest metadata | Shared calculations implemented/tested in batch 5. One next-new-output population check covers this family. Numeric equivalence remains later; retain native R18 input behavior with no substitutes. |
| 1: insider difficult source cases | SEC Form 4/A, inaccessible/over-budget filings, archived submission pages, security/report-date alignment | Later. Explicit unverified flags prevent double counting, partial histories and false zeros. Reopen only with general source/linkage evidence; do not repeat the completed calculation batch. |
| 2: ownership comparison | Insider Ownership; Institutional Ownership | Source comparability later; attribution complete. Saved comparisons 106/283 and 23/283 within 0.5 pp remain insufficient. Shares Outstanding and Float % are accepted in batch8 and removed from this recurring comparison queue. |
| 3: institutional history | Institutional Transactions % Est; Institutional Transactions Source; new Basis/Status/Report Date/Holder Count/Retrieved At metadata | Preserved sampled estimate; precision deprioritized after batch15 source investigation. No current strategy use or verified complete aggregate source. Reopen only for a strategy need or new source evidence. |
| 4: accepted ratios | Quick Ratio; Quick Ratio Source; Quick Ratio Period End; Quick Ratio Filed; LT Debt/Equity; LT Debt/Equity Source; related basis/date/status metadata | Accepted for daily use with source exceptions in batch14; preferred dated TV adapter implemented. One fresh-file operational check remains. Total Debt/Equity accepted previously and unchanged. |
| 5: optional transaction count | Trades | Closed from active backlog as low value for current strategies. Column retained; reopen only for a specific strategy use and validated count definition. See batch18. |
| 6: live news validation | Daily Digest; Daily Digest AI Status; News Evidence JSON; News Status | Implemented, next new scheduled output pending. Bounded Gemini chunking and current-candidate priority tested. Validate actual statuses/provider success; Oct7 old AI_INPUT_LIMIT is historical, not evidence new code failed. |
| 7: headline completeness / targeted AI recovery | News Title / News URL / News Published At, corresponding 2/3 fields; News Time; News Count 24H; News Count Lookback; News Source Method | Active bounded source work. Shared legal-name alias defect implemented/tested in batch8; one new-output check. AI web search verified two current issuer releases; no daily automated AI search is enabled. Use dated, linked issuer evidence for limited targeted recovery; older Finviz headlines are not missing recent news. Provider-failure/no-news distinctions still need source evidence. |
| 8: legacy routing | Existing WTTR/CRCT share-class and LFCR fiscal-transition branches | Later process generalization. These predate current batches; preserve working output while replacing named routing with evidenced general rules. |

## Closed fields / processes — do not recycle into open batches

Accepted for daily use in [BATCH_8_RESULTS_2026-10-08.md](BATCH_8_RESULTS_2026-10-08.md): Shares Outstanding (listed-share basis, indirect comparator); Float % (minority source exceptions); Total Debt/Equity (broad screening, precision exceptions). Keep these closed unless a specific new process defect is shown.

Accepted under [LOCKED_FIELDS_2026-10-04.md](LOCKED_FIELDS_2026-10-04.md): Shares Float; Short Interest; Short Float; Short Ratio; EPS Surprise; Revenue Surprise %; Gross Margin; Operating Margin; EV/EBITDA; Analyst Recom; Performance (Week), (Month), (Quarter), (Half Year), (YTD), (Year); After-Hours Close; After-Hours Volume; Market Cap; EPS Growth This Year; EPS Next Q; EPS Growth Quarter Over Quarter; Beta; After-Hours Change. Keep documented minority/source-date exceptions; accepted does not mean all tickers exact.

Implemented and verified in actual Oct7 output: All-Time High, From All-Time High %, All-Time Low, From All-Time Low % use five-year ranges, with dates/period/source metadata. Legacy names remain compatible.

Performance (4 Hours) completed-bar/session/window process verified in Oct7 output: 281 OK, 7 baseline too old, 1 invalid endpoint; rejected values missing. Different valid measurement windows need not match Finviz. Reopen only a demonstrated process/source defect.

Output-save race repair and immutable snapshot preservation are checked. Broad archive/settings/expanded export code is implemented; full first-new-session runtime and coverage remain one live verification task, not five recurring unresolved field items.

## Next live verification

Check the next new evening session without overwriting Oct7:
- Current and expanded CSVs; archive COMPLETE manifest and checksums; actual row/source coverage.
- Both new calculated columns plus new share/ownership source metadata, matching float/share bases and cache-input checks.
- Current-profile insider flags/population and R18 input availability using cache schema 5, without substituting missing values.
- Institutional listed-holder estimate statuses, reporting-date coherence, saved raw inputs and field-only legacy-cache refresh; source metadata population is not numeric accuracy.
- Ratio source/basis metadata, eligible LT reporting periods, field-only ratio-cache migration and no-request SEC fallback coverage; no assumption that status/source population is accuracy.
- Digest statuses and current-candidate AI priority.
- Frozen strategies still receive current-profile data only.

## Planned additions — retained for future batches

Deferred additions while original fields take priority: Maximum Drawdown (20D), (63D), (126D) using existing daily closes. Other not implemented additions: SPY/IWM/sector relative strength; drawdown measures; independent split/dividend events; delisted-security outcomes; 7–90-session forward outcomes. Broad archive and raw daily OHLCV are implemented foundations, not substitutes for these fields or point-in-time fundamentals.

Follow-on batches should continue existing source repairs alongside low-cost additions. Do not let future features replace the existing-field queue.
