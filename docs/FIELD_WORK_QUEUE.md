# Field work queue

Updated: 2026-10-08 UTC. This is the current queue; historical unresolved lists in the handoff do not override it.

## Rules and batch rhythm

Preserve every working column and accepted field. Repair source/date/unit/denominator/calculation rules for all eligible tickers; never add ticker-specific values or routing. Existing fields remain the main workstream: normally tackle 3–5 related fields per batch, and add useful derived fields when they share available inputs. Save each completed independent batch to GitHub with evidence and the next step.

Statuses: **accepted** = adequate saved comparison for daily use; **implemented** = code/process checked, with any live check named separately; **open** = active repair/evidence task; **later** = retained for another batch when new evidence or a general solution is available. Later does not mean deleted, rejected forever, or completed. Do not reopen accepted fields over minor differences or silently promote coverage to accuracy.

All existing output columns remain retained, including source/status metadata and existing working technical/fundamental columns without a separate acceptance study. This file tracks the known repair/validation backlog, not a claim that every existing column has been independently validated.

## Latest batch: five shares / ownership fields

| Field/process | Status | What changed / next evidence |
|---|---|---|
| Shares Outstanding | Process repaired/tested; broad accuracy acceptance later | SEC fallback uses dated positive instant shares only, never EPS average shares; unidentified legacy share cache cannot hide this fix. Where accepted TradingView float and current listed-share count match in the same response, use that base with recorded scope/source. No cap changes. |
| Float % | Calculation/basis repaired and tested; provider comparison later | Explicit denominator/source; invalid pairs remain missing; reviewed SEC class/quarter bases preserved. Saved research replay valid 288/289; 238/282 within 0.5 pp, 260/282 within 1 pp; these differences are not a full accuracy lock. |
| Insider Ownership Source | Completed/tested process | Assigned from actual matching fundamental input independently of SEC transaction availability/budget; retrieval timestamp is distinct from unavailable holder report date. This closes source attribution, not ownership-value accuracy. |
| Insider Ownership; Institutional Ownership | Retained; source comparability later | Oct7 saved output both 289/289. Insider only 106/283 within 0.5 pp; institutional 23/283. Values are preserved; no replacement/zero filling or invented historical date. Added explicit ownership basis/retrieval metadata and Institutional Ownership Source. |

Related safeguard: insider cache schema **4** requires matching ownership/shares inputs. The XML repair from batch 3 remains implemented; transaction-source coverage still awaits next new output. See [BATCH_4_RESULTS_2026-10-08.md](BATCH_4_RESULTS_2026-10-08.md).

## Previous completed batch: insider process + two calculated additions

| Field/process | Status | What changed / next evidence |
|---|---|---|
| Average Dollar Volume (20D) | Implemented; next new output check | Mean of daily Close × Volume over 20 completed sessions including target session, in dollars/day. Requires 20 valid observations; missing/negative/nonfinite volume stays missing. No extra provider calls. |
| ATR % | Implemented; next new output check | Existing 14-session Wilder ATR divided by target close × 100, in percentage points; invalid/nonpositive close stays missing. Existing ATR is preserved. |
| Insider Transactions % Est / % Basis and SEC insider family | Open; general XML repair implemented | Remove SEC xslF345X display directory to request raw ownership XML; support optional namespaces; reject invalid/missing documents instead of aggregating partial history. Cache schema is now 4 with denominator-input checks; raw XML repair remains applied. Raw SEC sample and actual-function offline tests pass. Broad population, ownership-change equivalence, filings limits, historical coverage and amendments remain open. See BATCH_3_RESULTS_2026-10-08.md. |

## Existing fields still needing work

| Order / group | Exact output fields | Status and next step |
|---|---|---|
| 1: insider / active R18 input | Insider Transactions % Est; Insider Transactions % Basis; Insider Activity Flag; Insider Source | Open. Inspect next new current-profile output after XML fix; separate access failures, filing-limit exclusions and parse failures. Next source pass must resolve complete eligible history and amendment handling, plus establish whether P/S-based ownership estimate is adequate for R18. Finviz total ownership change is not assumed identical. Keep native/canonical prompt behavior unchanged. |
| 1: related insider outputs | Insider Buy Count 180D; Insider Sell Count 180D; Insider Buy Shares 180D; Insider Sell Shares 180D; Insider Net Shares 180D; Insider Buy Value 180D; Insider Sell Value 180D; Insider Net Value 180D; Latest Insider Transaction Date; Latest Insider Transaction Type; Latest Insider Name; Latest Insider Relation | Open, same source/process as above. Improve together, not 12 isolated ticker fixes. Validate transaction dates, missing shares/prices, security classes, and all eligible filings before claiming completeness. Corresponding SECInsider merge-suffix columns are retained; do not use their existence as proof of successful canonical enrichment. |
| 2: shares / ownership comparison | Shares Outstanding; Float %; Insider Ownership; Institutional Ownership | Later; calculation/source-attribution repairs complete in batch 4. Current export lacks direct Shares Outstanding; 18 bounded public quote checks were unavailable. Saved same-provider candidate: 238/282 Float % within 0.5 pp, 260/282 within 1 pp; ownership comparisons 106/283 and 23/283 within 0.5 pp. Reopen source accuracy only with a new general basis or dated evidence, not another identical comparison. Accepted Market Cap and Shares Float remain closed. |
| 3: institutional history | Institutional Transactions % Est; Institutional Transactions Source | Later. Quarter/as-of alignment and comparable ownership basis; no invented current-to-historical baseline. |
| 4: ratios | Quick Ratio; Quick Ratio Source; Quick Ratio Period End; Quick Ratio Filed; Total Debt/Equity; LT Debt/Equity; LT Debt/Equity Source | Later. Existing values/fallbacks retained. Saved current comparison Quick 67/269, Total Debt/Equity 212/253, LT Debt/Equity 8/24 within report tolerances; diagnose a shared provider/definition rule before spending another batch. Low coverage of LT Debt/Equity alone is not justification for deletion. |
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
- Current-profile insider flags/population and R18 input availability using cache schema 4, without substituting missing values.
- Digest statuses and current-candidate AI priority.
- Frozen strategies still receive current-profile data only.

## Planned additions — retained for future batches

Not implemented yet: SPY/IWM/sector relative strength; drawdown measures; independent split/dividend events; delisted-security outcomes; 7–90-session forward outcomes. Broad archive and raw daily OHLCV are implemented foundations, not substitutes for these fields or point-in-time fundamentals.

Follow-on batches should continue existing source repairs alongside low-cost additions. Do not let future features replace the existing-field queue.
