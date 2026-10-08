# Field work queue

Updated: 2026-10-08 UTC. This is the current queue; historical unresolved lists in the handoff do not override it.

## Rules and batch rhythm

Preserve every working column and accepted field. Repair source/date/unit/denominator/calculation rules for all eligible tickers; never add ticker-specific values or routing. Existing fields remain the main workstream: normally tackle 3–5 related fields per batch, and add useful derived fields when they share available inputs. Save each completed independent batch to GitHub with evidence and the next step.

Statuses: **accepted** = adequate saved comparison for daily use; **implemented** = code/process checked, with any live check named separately; **open** = active repair/evidence task; **later** = retained for another batch when new evidence or a general solution is available. Later does not mean deleted, rejected forever, or completed. Do not reopen accepted fields over minor differences or silently promote coverage to accuracy.

All existing output columns remain retained, including source/status metadata and existing working technical/fundamental columns without a separate acceptance study. This file tracks the known repair/validation backlog, not a claim that every existing column has been independently validated.

## Latest batch: Quick Ratio and two debt/equity fields

| Field/process | Status | Completed work / remaining evidence |
|---|---|---|
| Quick Ratio | SEC validation/cache repair implemented/tested; broad provider accuracy later | SEC facts require valid dates, accession, finite values and no conflicting latest facts. Reject negative/inconsistent numerator components, invalid denominators and nonfinite results. Recheck stored components before applying cached candidates, with no requests/cache purge. Existing 13-source sample comparisons still pass. Retained-provider Source/Basis/Retrieved At attributed without changing numeric values. |
| LT Debt/Equity | Dated calculation and missing-value fallback implemented/tested; next new output coverage | Choose latest eligible period regardless of column order; reject stale/future periods, conflicting columns/rows and invalid amounts. Known same-period aliases retain scope in Basis; zero debt/negative equity remain real values. Added missing-only SEC LongTermDebtNoncurrent / StockholdersEquity fallback using already downloaded facts, without replacing existing finite ratios. |
| Total Debt/Equity | Existing normalized values preserved; provenance completed/tested; broad accuracy later | Yahoo /100 and FMP ratio handling remains unchanged and tested. Source/Basis/Retrieved At identifies matching normalized retained inputs; mixed selected-provider data stays explicitly unverified. No substitution of total liabilities for borrowing debt. |
| Advanced ratio cache | Completed/tested process | Field-specific ratio schema 1 saves raw balance sheet for no-request period rechecks. Refresh only institutional and/or LT source needing migration; preserve unrelated revenue and source inputs, including during provider failure. |

All 210 tests and 22 subtests passed locally; eight frozen prompts preserved. Broad saved comparisons remain Quick 67/269, total debt 212/253 and LT 8/24 at the previously documented tolerances; this batch closes demonstrated process defects, not those accuracy studies. No new live calls or identical comparison reruns. See [BATCH_7_RESULTS_2026-10-08.md](BATCH_7_RESULTS_2026-10-08.md).

Next batch: Maximum Drawdown (20D), (63D), (126D) from prices already collected, while the next new daily output supplies live evidence for existing repaired fields. Keep hard source/comparability tasks retained below; do not recycle completed calculation tasks.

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
| Shares Outstanding | Process repaired/tested; broad accuracy acceptance later | SEC fallback uses dated positive instant shares only, never EPS average shares; unidentified legacy share cache cannot hide this fix. Where accepted TradingView float and current listed-share count match in the same response, use that base with recorded scope/source. No cap changes. |
| Float % | Calculation/basis repaired and tested; provider comparison later | Explicit denominator/source; invalid pairs remain missing; reviewed SEC class/quarter bases preserved. Saved research replay valid 288/289; 238/282 within 0.5 pp, 260/282 within 1 pp; these differences are not a full accuracy lock. |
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
| 2: shares / ownership comparison | Shares Outstanding; Float %; Insider Ownership; Institutional Ownership | Later; calculation/source-attribution repairs complete in batch 4. Current export lacks direct Shares Outstanding; 18 bounded public quote checks were unavailable. Saved same-provider candidate: 238/282 Float % within 0.5 pp, 260/282 within 1 pp; ownership comparisons 106/283 and 23/283 within 0.5 pp. Reopen source accuracy only with a new general basis or dated evidence, not another identical comparison. Accepted Market Cap and Shares Float remain closed. |
| 3: institutional history | Institutional Transactions % Est; Institutional Transactions Source; new Basis/Status/Report Date/Holder Count/Retrieved At metadata | Shared process implemented/tested in batch 6. One next-new-output coverage check; total-ownership/source comparability later. No invented historical baseline or repeated identical comparison. |
| 4: ratios | Quick Ratio; Quick Ratio Source; Quick Ratio Period End; Quick Ratio Filed; Total Debt/Equity; LT Debt/Equity; LT Debt/Equity Source; new basis/date/status metadata | Shared validation/dated calculation/cache and source-provenance work implemented/tested in batch 7. One next-new-output check for metadata/LT fallback coverage; broad definition/source comparability later. Saved comparisons retained, not rerun. Preserve all existing numeric providers unless a supported candidate applies. |
| 5: optional transaction count | Trades | Later. Dependable daily trade-count source required; rejected Alpaca candidate stays rejected until new evidence. |
| 6: live news validation | Daily Digest; Daily Digest AI Status; News Evidence JSON; News Status | Implemented, next new scheduled output pending. Bounded Gemini chunking and current-candidate priority tested. Validate actual statuses/provider success; Oct7 old AI_INPUT_LIMIT is historical, not evidence new code failed. |
| 7: headline completeness | News Title / News URL / News Published At, corresponding 2/3 fields; News Time; News Count 24H; News Count Lookback; News Source Method | Retained, source-limited. Distinguish no qualifying article from parse/provider failure. Improve only a demonstrated shared source defect; do not fabricate news for every stock. |
| 8: legacy routing | Existing WTTR/CRCT share-class and LFCR fiscal-transition branches | Later process generalization. These predate current batches; preserve working output while replacing named routing with evidenced general rules. |

## Closed fields / processes — do not recycle into open batches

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

Next additions: Maximum Drawdown (20D), (63D), (126D) using existing daily closes. Other not implemented additions: SPY/IWM/sector relative strength; drawdown measures; independent split/dividend events; delisted-security outcomes; 7–90-session forward outcomes. Broad archive and raw daily OHLCV are implemented foundations, not substitutes for these fields or point-in-time fundamentals.

Follow-on batches should continue existing source repairs alongside low-cost additions. Do not let future features replace the existing-field queue.
