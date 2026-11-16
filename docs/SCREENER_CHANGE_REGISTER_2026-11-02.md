# Screener Change Register and Test Policy
Updated: November 15, 2026
Working branch: planning/api-improvements-20261029-oul8h6


## Full 500 ticker run review, November 16, 2026

[Run 43827279831](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/43827279831) finished collection and uploaded its [CSV artifact](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/43827279831/artifacts/14215188614). It retained 500 tickers with 170 of 171 primary columns populated at least once, including 1,211 weekly digest cells. ATM Program Amount USD remained empty. Verified news took 3,588 seconds, five year ranges 999 seconds, and fundamentals 771 seconds. The preceding run stopped fundamentals after 480 seconds and skipped later stages.

Publishing failed because the publisher still treated prior verified partial run 43716599154 as an unfinished owner. The launcher guard had been updated, but the publisher guard still disagreed. Pending repair: use consistent ownership rules and recover the saved artifact without repeating collection. Review the news time budget separately. The digest receipt recorded 13 Gemini, 17 Groq and 23 OpenRouter requests. Requests and runner time do not establish actual charges.

## Full 500 ticker run review, November 15, 2026

Run [43716599154](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/43716599154) saved 500 rows for the November 13 cutoff. The Actions job succeeded, but the source receipt says PARTIAL_SOURCE_SAVED and collection_complete=false. The final `finviz.csv` has 171 columns. The code repairs below have offline checks; a fresh collection has not been authorized by this review.

| Issue | Confirmed cause and scope | Repair and validation |
| --- | --- | --- |
| Collector watchdog | The fundamentals stage has a soft deadline of 420 seconds and a hard watchdog of 480 seconds. All 500 tickers were submitted, but two futures still lingered. At exactly 480.021 seconds the watchdog sent SIGKILL to `collectors/smcolab_extended.py`, after the 498 row checkpoint. Yahoo recorded 440 HTTP 200 requests and no rate limit responses. | Scale the stage window for 500 rows and allow a clean drain or partial completion before the hard watchdog. Verify subsequent stages run and checkpoints remain usable. Do not infer a provider quota failure from this evidence. |
| Downstream fields skipped | Revenue Surprise, EPS Surprise, five year high and low distances, Performance (4 Hours), and after hours price, change and volume are calculated in later collector routes. They did not run after the early kill. | Restore the stage progression first; then verify those fields with saved data and a later explicitly authorized live validation. No separate mapping defect has been established. |
| Digest evidence mismatch | The digest receipt retained 544 eligible weekly summaries, but final exports have zero. `rebucket_news_frame` converts pandas NaN summaries into literal text `nan` while building eligible stories, changing every evidence signature. The safe overlay refuses to copy the digests. | Normalize missing summaries before rebucketing. Preserve the original evidence binding, provider, method and warnings. Test all four buckets and final export using saved fixtures without new model calls. |
| Finviz final pass status | The pass attempted all 500 quote requests. It reports PARTIAL when any field value is missing; this label alone does not mean rows were skipped or a Finviz outage. The 95 to 104 counts for Sector, Industry, Sales, EPS (ttm), Beta, Short Interest and Earnings Date originate in earlier collector financial/profile routes, not this Finviz module. | Report attempted, visited, parsed and missing values separately. Trace earlier collector field coverage after restoring its full stage flow. |
| SEC filing coverage | The SEC pass recorded 1001 JSON and 4009 document attempts in about 500 seconds, with 797 of 5993 candidate filings scanned. Many issuer scans were partial because of the eight filing cap and stage time budget. ATM Program Amount USD remains zero despite 11 ATM dates. | Preserve per issuer partial status and scanned count. Review matched filings for explicit amounts; blank event fields may be legitimate and must not be filled from inferred capacity. |
| Sparse dividends and news | Dividend Growth one, three and five years has 107, 185 and 169 values. Primary news weeks one through four have 143, 169, 143 and 89. | Separate true nonpayers or no qualifying story from partial source coverage. Keep source dates, matched issuer and evidence URL. |

### Repair status, November 15

The working branch now contains the narrow code fixes and offline checks:

- Digest rebucket normalization and regression: commits d60dec5 and 8f17288. Replay of the saved 500 ticker artifact retains and exports all 544 digests, with four weekly bucket counts 143, 169, 143 and 89. Evidence signatures and statuses match. No new model calls were made.
- Collector stage budget and regression: commits 53819e3, b905160 and 2b9218d. For 500 detail rows the fundamentals hard watchdog is 900 seconds and the request gate is 720 seconds, leaving 180 seconds for in flight work to finish. Three focused offline tests and compilation passed.
- Finviz and SEC coverage reports and fixture checks: commits 76952ed, fe29d86, 3be7498 and eb8b97f. Finviz reports visited rows separately from missing fields. SEC reports attempted, scanned and unvisited candidate filings and reasons for partial scans. Five focused offline fixtures passed. This does not increase the SEC per issuer filing cap or prove ATM amounts exist.
- The downstream zero fields still require a later full collector run to verify coverage. No new collection was started, and schedules remain off.

Next validation: on an explicitly authorized live run, confirm fundamentals reaches later routes, compare field coverage and inspect digest values in the final CSV. Keep the November 13 partial snapshot unchanged.

## Finviz primary fields and weekly articles, November 12, 2026

Production implementation commit: [42e1bfe](https://github.com/carsourcekc-art/AI-Screener-/commit/42e1bfe820a91eb81b691366bd12fd4bb956e7c8).

The full screener prefers Finviz public quote page values for the 24 fields that matched the supplied November 11 Finviz CSV in the 100 ticker comparison. `scripts/run_research.py` calls `enrich_retained_finviz`, and keeps prior source values when Finviz is missing. The checklist records each field as completed in the screener. Six uncaptured fields remain open: After-Hours Volume, Trades, Revenue Surprise, EPS Surprise, Float %, and Performance (4 Hours).

Finviz is a backup for news titles and links. Four articles per ticker are retained in each weekly bucket and displayed with links, dates and age in the main CSV. Existing digest code accepts up to four articles per bucket and keeps its provider limits and caching. Offline checks only; a live 500 ticker run and actual provider coverage remain unverified. No run was started as part of this update.

## Current field queue

Use the [Screener Field Correction Checklist](SCREENER_FIELD_CORRECTION_CHECKLIST.md) for the ranked batches, difficulty grades, blank counts and current status. It supersedes the older batch order and the six field comparison below. That comparison used an export generated by the screener. Start, rerun or cancel tests only on Mike's explicit instruction.

## Production digest dispatcher, November 8, 2026

**Status: integrated in the actual screener on this working branch.** Commit: [8badc8e](https://github.com/carsourcekc-art/AI-Screener-/commit/8badc8e53495cd746b2d40187ec08b7e9e23aa80).

- Gemini, Groq and free OpenRouter share work in parallel. Missing digests move through other providers, then Summarize.Free, GitHub article extraction, Sumy and saved snippets or headlines.
- A ticker or provider error does not stop unrelated work. Returned text is retained with its status and warnings.
- Digest results are reused by matching ticker, article evidence and cutoff. Daily quota records are kept outside the temporary cache and fail closed if an interrupted run leaves an active marker.
- Local request caps are guards, not account entitlements: Gemini up to 64 requests per local day (also limited by the source run budget), Groq 100 requests and 200,000 tokens per rolling 24 hours, OpenRouter 50 requests per rolling 24 hours, Summarize.Free 100 requests per rolling 24 hours, and up to 300 local URL fetches each for GitHub and Sumy. Actual account balances, external use, 500 ticker runtime and full coverage are unknown.
- Model APIs summarize saved headlines and previews. GitHub and Sumy attempt article text. The offline checks passed, including a simulated 500 ticker by four week run. **No live provider test has been run through this integrated path.** Digest is marked Completed in the screener on November 8 at the user's direction. Live provider coverage and factual quality are tracked separately as not yet validated.
- Mistral is excluded from future comparisons. This does not claim it has no free plan. NVIDIA remains comparison only after prior timeouts.

This supersedes older sections below that describe the dispatcher as planned, Gemini-only, or not integrated. Historical run results remain unchanged.

This is the durable source of truth for screener field changes, isolated tests, API status, credits and future suggestions. Read it at the start of every screener continuation. Append test results; do not erase failed attempts.

## Current testing plan

Read docs/SCREENER_TEST_PLAN_2026-11-03.md before new work. Digest testing is closed. No new test fields are designated yet. The initial six-field batch is accepted for output-level Finviz comparability; reconcile the saved source snapshot before any retest, then choose the next batch from field-wide gaps. The current digest only test workflow must be extended before any field API calls. Reuse saved receipts first and record field level gap fills.

## Financial field status correction, November 9, 2026

**Current decision: none of these six fields is confirmed as needing a screener-wide calculation fix.** I previously mixed a ten ticker saved-source comparison with the final 100 ticker screener CSV and incorrectly promoted an individual outlier as field-wide work.

A direct comparison of the final 100 ticker `screener.csv` against its matching Finviz CSV shows all populated values for these six fields match at displayed precision, and the same rows are blank in both files:

- Revenue Surprise: 76/76 populated rows match.
- EPS Next Q: 80/80 match at displayed precision.
- EPS Surprise: 88/88 match.
- Analyst Recom: 82/82 match at displayed precision.
- EPS Growth This Year: 81/81 match.
- EPS Growth Quarter: 71/71 match.

These six are therefore **Accepted for now** as output comparisons and removed from the formula-fix queue. This does not establish that values were calculated independently of Finviz; the run included a Finviz missing-field backup. The saved ten ticker source-level comparison reports different candidate values for some fields. That conflict is now a source-snapshot/provenance question, not a reason to label an entire field broken or to fix individual tickers.

Do not start a new test on these six until a field-wide issue is demonstrated across multiple tickers or a broad coverage gap exists relative to Finviz. Pick the next screener batch from aggregate field-level evidence.

## Next correction batch selected, November 9, 2026

These are the next five fields to investigate at the screener level. Selection uses field-wide differences or repeated missing/inconsistent coverage, not a single ticker outlier. This is a test queue only; no field has been corrected yet.

1. **Insider Transactions**: 0/25 populated in both the previous and latest snapshots of the November 1 source-recovery comparison. Field-wide missingness.
2. **Institutional Transactions**: 0/25 in the November 1 source-recovery comparison, but 92/100 populated in the October 30 final output. Route and coverage are inconsistent between runs.
3. **After-Hours Volume**: 99/100 populated, but median relative difference was about 622%; the session/source definition does not match Finviz.
4. **Trades**: 96/100 populated, but median relative difference was about 72.5%; source definitions are not comparable.
5. **Institutional Ownership**: 100/100 populated, median absolute difference was 2.12 percentage points across the sample.

For this batch, compare screener-wide coverage and value distributions, source definitions, and source receipts. Do not make ticker-specific corrections. If field-level evidence shows a value was only copied from Finviz, record that as output parity rather than independent source validation.



**Saved CSV baseline comparison, November 9, 2026:** Test `financial-six-baseline-20261109`, ten tickers `ULCC, FTRE, HTB, ABG, BUSE, SB, UGP, ACRS, AMC, SITC`, cutoff October 30 after close. Compared Finviz with saved production run41422503234. API calls:0. Revenue Surprise 9/9 paired display matches; EPS Next Q 9/9, worst gap $0.004833; EPS Surprise 10/10; Analyst Recom 10/10, worst gap0.003846; EPS Growth This Year 4/9 display matches, mean gap0.216667 and worst0.79 percentage points; EPS Growth Quarter 7/7. UGP and SB had blank EPS Growth Quarter values; UGP also had other missing fields. This is a saved source-level baseline, not a live API test. It conflicts with the final CSV comparison; the six fields remain Accepted for now at the output level, while source provenance is unresolved. Full rows: `outputs/field_tests/financial-six-baseline-20261109/results.csv`.

## Status meanings

| Status | Meaning |
| --- | --- |
| Open | Needs research or repair. |
| Isolated test | Tested separately. Production has not changed. |
| Resolved for integration | Evidence supports a source or formula. Record exact method, sample, coverage and gaps. Queue for the next actual screener update. |
| Completed in screener | Added to the real working screener branch. Record date, commit and production caller. A test, preview or local patch never counts. |
| Accepted for now | Existing production field is close enough for current use. State evidence and limits; do not retest without a specific reason. |

Keep tested, resolved and completed separate. Record live run validation separately from implementation.

## Work and credit rules

1. Use an isolated test with ten fixed tickers and only the selected fields/sources. Use the supplied October 30 Finviz file until a new reference is available. Repeat only for a specific repair or unanswered question. Compare all suitable high allowance sources, including those useful only for remaining blanks.
2. Call only APIs relevant to those fields. Group fields served by the same request. Reuse valid saved responses. Repeat a test only if the earlier result was invalid, the source changed, or a named question remains unanswered.
3. Each test records date, test ID, input file/hash, tickers, field, API/source, local cap, verified provider allowance, observed quota headers, attempts/retries, formula version, values returned and accepted, missing count, source dates, result, strengths, weaknesses and next step.
4. Keep provider allowance, observed response limit, local cap and actual use as separate values. Write UNKNOWN when not verified. Request counts are not credits.
5. Once resolved, queue the field for the next grouped update to the real screener. Mark Completed in screener only after confirming its production caller on the working branch. Save commit and date.
6. Use Luna for simple reviews and documentation. Use Sol when difficult code changes require it. Avoid paid APIs and GPT API. Keep schedules off. Confirm large new tasks before starting.
7. After starting a run, provide its confirmed child run link, then stop monitoring until Mike asks or reports completion.

## Small test screener design

Build or use a dedicated test workflow that takes a pinned Finviz CSV, ten selected tickers, an explicit field list, an explicit API/source list and one fixed cutoff. It must skip discovery and unrelated collectors. Save field by field comparisons, source dates, returned/accepted values, missing counts, source receipts and quota use. Test results go into this register. They change production only after review, then enter the next production batch. No isolated test was launched while creating this policy.

**Implementation status:** small comparison tool implemented in src/screener/field_lab.py and field_lab_providers.py, with workflow field-lab.yml. It uses config/field_lab/digest_ten_template.json and a pinned evidence file. Four weekly digest windows and three text providers are implemented first. Other fields require explicit adapters. See docs/FIELD_LAB_README.md and docs/SCREENER_SOURCE_DIRECTORY.md. Mike authorized one ten ticker digest comparison; the production dispatcher is integrated as documented above; live validation and quality review remain open.

## Historical field register from 100 ticker run 41422503234

The statuses in this November 3 snapshot are historical and are superseded for the six earnings fields by the November 9 correction above.

Reference: supplied Finviz CSV for October30 after close. Run cutoff: October30,2026 close. Twenty three tickers overlapped. The run retained100/100 rows and completed collection, but health was PARTIAL. Of1,380 paired numeric values,877 matched exactly at display precision (63.6%). Exact match is strict; the differences below are in percentage points for percent fields and native units otherwise.

| Field | Status as of Nov 3 | Results and next action |
| --- | --- | --- |
| 50-Day High | Accepted for now | In production,99/100 populated. EXPO: Finviz +1.52%, screener -3.51%, a 5.03 percentage point gap. Mike accepts this for now. |
| Revenue Surprise | Open | 76/100 populated;22/22 paired values exact. TradingView provides matched reported and consensus revenue; the output includes actual, estimate, period and release date. |
| EPS Next Q | Open | 80/100 populated;20/21 paired values exact; remaining difference0.01. TradingView is the primary route; Finnhub calendar EPS estimate is an implemented fallback. Per ticker source attribution is missing in this run. |
| EPS Surprise | Open | 88/100 populated;13/21 exact, max difference0.13. TradingView is primary; Alpha Vantage EARNINGS.surprisePercentage supplied six accepted fallback fills. Other retained values lack per ticker source attribution. |
| Analyst Recom | Open | 82/100 populated;21/22 exact. TradingView recommendation_mark is rescaled to 1–5; Finnhub recommendation counts supplied one accepted fallback fill for SITC. Other retained values lack per ticker source attribution. |
| EPS Growth This Year | Open | 81/100 populated; max paired gap92.74 percentage points. Align estimate period and source. |
| EPS Growth Quarter | Open | 71/100 populated;20/22 exact, one gap35.33 points. TradingView maps earnings_per_share_diluted_yoy_growth_fq. Preserve same quarter year over year meaning; per ticker source attribution is absent from the export. |
| Sales Growth Quarter | Open | 91/100 populated; most close, max gap17.10 points. Review outlier tickers and periods. |
| Float % | Open | 98/100 populated; HLI differs22.08 points. Check share class and float basis. |
| Insider Ownership | Open | 100/100 populated; median gap0.32 points, max23.13. Align source dates and denominator. |
| Institutional Ownership | Open | 100/100 populated; median gap2.12 points, max25.71. Align reporting period and denominator. |
| Institutional Transactions | Open | 92/100 populated; max gap2.48 points. Verify source definition and window. |
| Short Float | Open | 99/100 populated; max gap26.60 points. Verify source date and listed versus OTC scope. |
| Short Ratio | Open | 99/100 populated; max gap1.40. Verify denominator and source date. |
| Performance 4 Hours | Open | 95/100 populated; median gap0.48 points, max1.78. Align observation times and price source. |
| Performance Half Year | Open | 98/100 populated; SITC gap20.45 points. Check adjusted prices and distributions. |
| Performance YTD | Open | 96/100 populated; SITC gap17.71 points. Check adjusted prices and distributions. |
| Performance Year | Open | 96/100 populated;20/23 paired values exact after formula correction. SITC remains31.88 points off; investigate adjustment. |
| 52-Week High | Open | 99/100 populated; SITC max gap28.14 points. Check adjusted history. |
| 200-Day SMA | Open | 97/100 populated; max gap17.86 points. Inspect outlier history and split adjustment. |
| Profit Margin | Open | 99/100 populated; max gap48.09 points, including TUSK and PSBD. Check sign and period handling. |
| Gross Margin | Open | 99/100 populated; max gap6.98 points. Inspect unmatched periods. |
| Operating Margin | Open | 99/100 populated; max gap10.76 points. Inspect unmatched periods. |
| EV/EBITDA | Open | 88/100 populated; SITC max gap3.75. Check negative EBITDA and value period. |
| Current Ratio | Open | 93/100 populated; max gap1.77. Inspect SITC and PSBD. |
| Quick Ratio | Open | 93/100 populated; max gap1.87. Inspect SITC and TUSK. |
| LT Debt/Equity | Open | 89/100 populated; max gap0.20. Verify input period. |
| Total Debt/Equity | Open | 89/100 populated; max gap0.69. Verify debt and denominator definitions. |
| Trades | Open | 96/100 populated; median relative difference about72.5%. Sources are not comparable yet. |
| After-Hours Volume | Open | 99/100 populated; median relative difference about622%. Source/session definition is incompatible so far. |
| News 1w/2w/3w/4w | Open | Present in screener output by run41422503234 (code commit19e9257). Coverage89/64/60/60. Article legitimacy/date/issuer and Finviz headline matching have not yet been audited; save URL, publisher, issuer match, publication timestamp/time zone, duplicate status and Finviz match per article. |
| Digest 1w/2w/3w/4w | Completed in screener; live validation open | Provider dispatcher is integrated by commit8badc8e. The earlier Gemini only run41422503234 saved0/100; do not treat that historical failure as a test of the new stack. Saved statuses show 1w:88 GEMINI_ERROR_503,1 GEMINI_ERROR_429,11 NEWS_SOURCE_PARTIAL_NO_MATCH; 2w:29 GEMINI_ERROR_429,35 stopped after 429,36 no qualifying news; 3w and 4w:60 stopped after 429 and40 no qualifying news each. Earlier25 ticker daily run had21/25 digests. |

Good for now in this sample: Shares Float, Short Interest, RSI14, ATR, Price, Change, Prev Close, Open, High, Low, Performance Week and Month, 20-Day SMA, 50-Day SMA, 50-Day Low, Change from Open and Gap. Regular and Relative Volume differences were small; accept provisionally with source timing noted. Five year ranges replace Finviz lifetime ranges and are not directly comparable.

## Historical digest provider status at run 41422503234

At the time of this run, Gemini was the only production digest provider. Run41422503234 recorded16 attempts and zero saved digests. Per ticker saved statuses confirm provider failures, primarily HTTP 503 for 1w and HTTP 429 followed by the provider stop for longer windows. This explains the empty output in this run; it does not prove why the earlier daily digest run succeeded or whether the same provider quota was available then. The evidence points to provider availability/rate limiting, rather than a digest merge failure.

NVIDIA passed only a small saved data comparison and is not in the current production digest stack. It can be reconsidered after evidence and output checks. Groq is not used to search screener fields. Its unbounded browser route stays disabled. Groq was not enabled in production at that time. The current dispatcher now uses Groq for bounded digest work; NVIDIA remains comparison only.

## Source/API ledger for run 41422503234

The source report does not prove field by field attribution for every field. Limits below are observed receipts, not verified account entitlements. UNKNOWN means the account allowance was not established.

| API or source | Run usage | Limit evidence | Status, strengths and weaknesses |
| --- | --- | --- | --- |
| Yahoo screener and detail/history | Discovery13:12 HTTP200,1 404; details/history706 HTTP200 | Account allowance UNKNOWN | Broad keyless list and data; one lookup failed; provider definitions may differ from Finviz. |
| Alpaca historical SIP | 4 HTTP200 | Not recorded | Fast batched bars; some ticker histories were partial. |
| Alpaca News | 11 HTTP200 | One response showed limit200, remaining199 | Dated news; eligible records still need issuer and article verification. |
| Finnhub News | 91 HTTP200 | One response showed limit60, remaining16; calls span resets | Broad news and financial fallback; pacing needed; accepted field fills not fully mapped. |
| GNews | 66 HTTP200 | No quota header recorded | News search; accepted field contribution not mapped. |
| Marketaux | 14 HTTP200 | One response showed limit30, remaining16 | News search; result relevance and contribution need tracking. |
| NewsData | 9 HTTP200 | One response showed limit60, remaining51 and Retry-After657 seconds | Respect retry delay; daily credit entitlement UNKNOWN. |
| Parallel | 65 HTTP200 | No limit header recorded | Broad search; verify results and accepted fills. |
| Tavily | 19 HTTP200; run marked quota budget | Allowance UNKNOWN | Attempts recorded; accepted field contribution not mapped. |
| Linkup | 0; credential missing | Not applicable until configured | Not working in this run. |
| Alpha Vantage | 17 HTTP200 in priority financial stage | Account allowance UNKNOWN; local budget is separate | Financial fallback was called; field specific accepted fills are not mapped. |
| FMP | 0; not configured | Not applicable until configured | Not working in this run. |
| Finviz | 100 calls in missing field backup | Per call response status absent | Useful comparison/fallback; period and per field fill attribution need receipts. |
| Gemini | 16 digest attempts; zero saved digests | Local run budget16; provider limit UNKNOWN | Production attempt failed to deliver output. |
| TradingView scanner | 1 HTTP200; local chunk size200 tickers | Provider allowance UNKNOWN | Working in run. Mapped to Revenue Surprise, EPS Growth Quarter, EPS Next Q, EPS Surprise and Analyst Recom, among other fields. Revenue Surprise output includes matched actual/estimate/period/date. Per ticker accepted fill receipts remain incomplete. |
| Groq | No production calls in run | Provider allowance UNKNOWN | Comparison only; unbounded web search disabled. Not used for field searching. |
| NVIDIA | No production calls in run | Provider minute allowance not verified here | Comparison only; not wired into production. |

### Field source attribution and verified routes

The production code maps Revenue Surprise to TradingView `revenue_surprise_percent_fq`; the saved screener output labels its source `TradingView reported vs consensus` and carries matched actual, estimate, period and release date for populated values. EPS Growth Quarter maps to TradingView `earnings_per_share_diluted_yoy_growth_fq`. EPS Next Q maps to TradingView `earnings_per_share_forecast_next_fq`, with Finnhub calendar/earnings `epsEstimate` as a fallback. The output does not carry per ticker source receipts for these TradingView values, so row level attribution is still incomplete.

EPS Surprise maps to TradingView `eps_surprise_percent_fq`; the receipt proves six accepted fallback fills from Alpha Vantage `EARNINGS.surprisePercentage`. Analyst Recom maps TradingView `recommendation_mark` to a 1–5 scale; the receipt proves one Finnhub `stock/recommendation` fallback fill for SITC, period 2026-10-01. Most retained values in those fields have no per ticker provider receipt.

The run summary lists76 Finnhub and17 Alpha Vantage priority financial requests, plus100 Finviz backup requests. These aggregate request counts do not establish which provider supplied each retained value. Preserve UNKNOWN for any row without a source receipt.

## Feature integration and follow-up register

| Item | Integration status | Evidence and remaining work |
| --- | --- | --- |
| News headlines, weeks1–4 | Present in the screener by run41422503234, code commit19e9257; validation open | Coverage89/64/60/60. Audit URLs and publishers, ticker/issuer match, publication dates and time zones, duplication/syndication, and headline/date overlap with Finviz. |
| News digests, weeks1–4 | Completed in screener November 8, commit8badc8e; live validation open | Run41422503234 saved0/100 under the earlier Gemini-only path. The integrated multi-provider repair has only passed offline checks; live coverage and factual quality are still unverified. |
| Daily, weekly and monthly market reports | Present in the screener and generated in run41422503234 by code commit19e9257 | Files recorded: `market_report_daily.md`, `market_report_weekly.md`, `market_report_monthly.md`. Review ticker/sector/market event coverage and citations; implementation exists, evidence quality review remains open. |
| Offering/Dilution Flag | Present in the screener, signal only | Current caller is `collectors/smcolab_extended.py`. Keyword/news signal does not prove shares issued or dilution amount. |
| Structured dilution and ATM data | Planned; not implemented | Add dated shelf/ATM capacity, offerings announced/priced/completed, actual share issuance, and share count changes as separate fields with SEC/source dates. |
| API allowance and spend tracking | Partially implemented | Current usage and observed headers are recorded, but user account entitlements and some tokens/credits are unknown or unmetered. Keep confirmed allowance, observed headers, local cap and actual use separate. |
| Isolated field/source test mode | Digest comparison tool retained; financial CSV comparator added November 9 | New comparator covers the six queued fields and accepts source CSVs, but does not call APIs. Add and cap field specific source adapters before live tests. No field changes are marked resolved. |

All dates above refer to observed screener integration or saved run evidence. Statuses for new fixes remain open until they are actually added to the production caller; isolated test results alone do not complete them.

## Earlier proposed field batches

The current plan starts with digest on ten tickers. The earlier financial first queue below is retained as history; use docs/SCREENER_TEST_PLAN_2026-11-03.md for the current order. None was started by this document. When a test resolves a field, record the evidence and queue it for the next real screener update. Batch1:
1. Revenue Surprise
2. EPS Next Q
3. EPS Surprise
4. Analyst Recom
5. EPS Growth This Year

Batch2:
1. News 1w
2. News 2w
3. News 3w
4. News 4w
5. Digest 1w

Batch3:
1. Digest 2w
2. Digest 3w
3. Digest 4w
4. Earnings Date
5. Performance 4 Hours

Batch4:
1. EPS Growth Quarter
2. Sales Growth Quarter
3. Float %
4. Insider Ownership
5. Institutional Ownership

Batch5:
1. Institutional Transactions
2. Short Float
3. Short Ratio
4. Performance Half Year
5. Performance YTD

Batch6:
1. Performance Year
2. 52-Week High
3. 200-Day SMA
4. Profit Margin
5. EV/EBITDA

Batch7:
1. Current Ratio
2. Quick Ratio
3. LT Debt/Equity
4. Total Debt/Equity
5. Trades

Batch8:
1. After-Hours Volume
2. Gross Margin
3. Operating Margin
4. EPS (TTM)
5. Market Cap

Fields already accepted for now are not retested without a new specific discrepancy. 50-Day High is accepted and excluded from future batches.

## Handoff checklist

At each continuation, read this file, AGENTS.md, SCREENER_CURRENT.md, the feature registry and latest run summary/evidence. State the next batch and what is still unknown. Never mark a field complete based only on a test. Record date, commit and production caller after it is added to the actual screener. Do not make API calls merely to recreate a report that saved receipts can answer.

## November 3 field comparison build

User authorized Luna build agents and Sol final review, followed by one ten ticker digest comparison. Ten tickers: ABG, AYI, BV, HLI, ITRI, JAKK, LCII, PSBD, SITC and TUSK. All overlap the supplied Finviz file. Saved source run41422503234 contains40 selected weekly cases,30 with evidence. The pinned source and input hashes are checked before calls. Source directory: docs/SCREENER_SOURCE_DIRECTORY.md. Main screener digest repair remains Open; this tool only records comparisons. The workflow appends the actual provider outcomes and run URL below when it ends.

Build integration receipt: docs/diagnostics/FIELD_LAB_BUILD_2026-11-03.md. Isolated tool code commit 9336f3a79e9326ed34e8721e1ed07549842fc665. Sol review GO;36 focused offline checks passed. Authorized pending request fieldlab-20261103T143536Z. This completes only the testing tool build; production digest repair remains Open.

<!-- field-lab:fieldlab-20261103T143536Z -->
## Isolated digest comparison fieldlab-20261103T143536Z

Recorded UTC: 2026-11-03T14:58:56.039307+00:00
Run: https://github.com/carsourcekc-art/AI-Screener-/actions/runs/41655395572
Status: FINISHED_WITH_ERRORS
Stage: Isolated test. Production integration and factual quality review are pending.
Tickers: ABG, AYI, BV, HLI, ITRI, JAKK, LCII, PSBD, SITC, TUSK
Fields: Digest 1w, Digest 2w, Digest 3w, Digest 4w
Saved source run: 41422503234; input SHA256: da6bded7e4e41ffc3093f55ba4cb93adcb6f9573afb902d03a1e0bce8941876c

| Provider | Case outcomes | Format valid | HTTP attempts | Reserved token upper bound |
| --- | --- | --- | --- | --- |
| nvidia | {"NO_SOURCE_EVIDENCE": 10, "REQUEST_OUTCOME_UNKNOWN": 30} | 0 | 10 | 59420 |
| groq | {"FORMAT_VALID": 3, "HTTP_400": 26, "MODEL_OMITTED_FIELD": 1, "NO_SOURCE_EVIDENCE": 10} | 3 | 10 | 59420 |
| gemini | {"HTTP_503": 21, "NO_SOURCE_EVIDENCE": 10, "REQUEST_BUDGET_EXHAUSTED": 9} | 0 | 12 | 78190 |

Reservations are local spending guards, not measured provider credits. Source account allowance remains separately documented.
Detailed results: outputs/field_tests/fieldlab-20261103T143536Z/REPORT.md and results.csv. Raw responses and quota headers are saved beside them.
No field is marked resolved or completed by this automated record.
<!-- /field-lab -->

<!-- field-lab:fieldlab-20261103T210631Z -->
## Isolated digest comparison fieldlab-20261103T210631Z

Recorded UTC: 2026-11-03T21:27:14.135167+00:00
Run: https://github.com/carsourcekc-art/AI-Screener-/actions/runs/41718845557
Status: FINISHED_WITH_ERRORS
Stage: Isolated test. Production integration and factual quality review are pending.
Tickers: ABG, AYI, BV, HLI, ITRI, JAKK, LCII, PSBD, SITC, TUSK
Fields: Digest 1w, Digest 2w, Digest 3w, Digest 4w
Saved source run: 41422503234; input SHA256: da6bded7e4e41ffc3093f55ba4cb93adcb6f9573afb902d03a1e0bce8941876c

| Provider | Case outcomes | Format valid | HTTP attempts | Reserved token upper bound |
| --- | --- | --- | --- | --- |
| nvidia | {"NO_SOURCE_EVIDENCE": 10, "REQUEST_OUTCOME_UNKNOWN": 30} | 0 | 10 | 59420 |
| groq | {"FORMAT_INVALID_REFERENCES": 11, "FORMAT_VALID": 10, "MODEL_OMITTED_FIELD": 9, "NO_SOURCE_EVIDENCE": 10} | 10 | 10 | 59420 |

Reservations are local spending guards, not measured provider credits. Source account allowance remains separately documented.
Detailed results: outputs/field_tests/fieldlab-20261103T210631Z/REPORT.md and results.csv. Raw responses and quota headers are saved beside them.
No field is marked resolved or completed by this automated record.
<!-- /field-lab -->


## November 5, 2026: isolated digest comparison preparation

Status: isolated test preparation only. No provider or live comparison was run, and no production digest field is resolved or completed.

The disabled ten ticker template now selects NVIDIA, Groq, Gemini, Cerebras, Mistral, Summarize.Free, OpenRouter and a GitHub local extractive summary. NVIDIA supports bounded pending response polling and a 120 second configured timeout. Provider request caps, token reservations, pacing and no blind replay are documented in docs/FIELD_LAB_README.md. OpenRouter is restricted to free model IDs. Account tiers and balances are unknown; free account status must be confirmed before live use. The local option records whether it used article text, a snippet or a headline. Summarize.Free is limited to 30 URL requests and stops on quota or authentication errors. Other chat APIs use saved headline/snippet evidence rather than full article bodies, so comparison results must state this difference. Per-test caches do not establish a persistent production article cache.

Offline verification: 50 focused checks passed, including provider and summary behavior; an eight provider ten ticker preflight passed without API requests. GitHub secret names and provider account access have not been verified. No paid API is authorized. An explicit user start remains required for the live comparison. Successful solutions must be reviewed, then added to the actual screener before marking completed.

<!-- field-lab:fieldlab-20261105T205616Z -->
## Isolated digest comparison fieldlab-20261105T205616Z

Recorded UTC: 2026-11-06T05:04:20.548610+00:00
Run: https://github.com/carsourcekc-art/AI-Screener-/actions/runs/42163192499
Status: FINISHED_WITH_ERRORS
Stage: Isolated test. Production integration and factual quality review are pending.
Tickers: ABG, AYI, BV, HLI, ITRI, JAKK, LCII, PSBD, SITC, TUSK
Fields: Digest 1w, Digest 2w, Digest 3w, Digest 4w
Saved source run: 41422503234; input SHA256: da6bded7e4e41ffc3093f55ba4cb93adcb6f9573afb902d03a1e0bce8941876c

| Provider | Case outcomes | Format valid | HTTP attempts | Reserved token upper bound |
| --- | --- | --- | --- | --- |
| nvidia | {"FORMAT_INVALID_REFERENCES": 2, "MODEL_DUPLICATE_FIELD": 1, "MODEL_OMITTED_FIELD": 3, "NO_SOURCE_EVIDENCE": 10, "REQUEST_OUTCOME_UNKNOWN": 24} | 0 | 10 | 59420 |
| groq | {"FORMAT_INVALID_REFERENCES": 7, "FORMAT_VALID": 15, "MODEL_OMITTED_FIELD": 8, "NO_SOURCE_EVIDENCE": 10} | 15 | 10 | 49180 |
| gemini | {"FORMAT_INVALID_REFERENCES": 7, "FORMAT_VALID": 17, "MODEL_OMITTED_FIELD": 6, "NO_SOURCE_EVIDENCE": 10} | 17 | 10 | 49180 |
| cerebras | {"HTTP_401": 30, "NO_SOURCE_EVIDENCE": 10} | 0 | 10 | 49180 |
| mistral | {"NO_SOURCE_EVIDENCE": 10, "UNKNOWN_429_STOPPED": 30} | 0 | 1 | 5444 |
| summarize | {"MISSING_CREDENTIAL": 30, "NO_SOURCE_EVIDENCE": 10} | 0 | UNKNOWN | UNKNOWN |
| openrouter | {"MISSING_CREDENTIAL": 30, "NO_SOURCE_EVIDENCE": 10} | 0 | UNKNOWN | UNKNOWN |
| github | {"FORMAT_VALID": 30, "NO_SOURCE_EVIDENCE": 10} | 30 | 30 | 0 |

Reservations are local spending guards, not measured provider credits. Source account allowance remains separately documented.
Detailed results: outputs/field_tests/fieldlab-20261105T205616Z/REPORT.md and results.csv. Raw responses and quota headers are saved beside them.
No field is marked resolved or completed by this automated record.
<!-- /field-lab -->


## OpenRouter, digest samples and follow-up reminders (November 6, 2026)

### OpenRouter correction

The user provided https://openrouter.ai/openrouter/free. The previous test did NOT test this router: it used the fixed model ID meta-llama/llama-3.3-70b-instruct:free, and the run had no OpenRouter credential, so it made zero calls. Update the isolated test config to use model ID openrouter/free. Keep it free-model-only. Current user supplied limits: 20 requests/minute, 50/day, rising to 1,000/day after at least $10 credit purchase. Failed requests count toward daily quota. The user has not yet purchased the credits, so assume the 50/day cap until they confirm. A negative balance blocks free model use. Official OpenRouter free model docs confirm these limits and model ID. This does not authorize a live rerun or paid model calls.

### Latest run recap

Run fieldlab-20261105T205616Z completed FINISHED_WITH_ERRORS; production screener unchanged. 40 ticker/week cases, 30 had evidence. Format valid: GitHub local 30/30, Gemini 17/30, Groq 15/30. Gemini and Groq had 7 invalid references each; this is a format failure, not proof of factual error. NVIDIA had 24 unknown outcomes and zero format-valid; do not promote it. Cerebras had 30 HTTP_401 failures. Mistral stopped after one HTTP_429 response. Summarize.Free and OpenRouter each had 30 MISSING_CREDENTIAL and zero requests. Factual support remains pending. Report: outputs/field_tests/fieldlab-20261105T205616Z/REPORT.md.

### Reminder list

Use this as the standing follow-up/to-do list. Mark items complete only when the work is actually completed, and date each completion.

- [ ] Verify news URLs, publishers, ticker match, publication dates/time zones, duplicates, and Finviz title matches.
- [ ] Verify digest claims against source articles, including citation-invalid outputs; separate format errors from factual errors.
- [ ] Produce five readable sample digests each for GitHub local, Gemini and Groq; add Summarize.Free and OpenRouter after credentials work.
- [ ] Retest Summarize.Free and the correct OpenRouter free router after user confirms credentials; cap OpenRouter at 50/day unless $10 credits are confirmed.
- [x] Add the multi-provider digest dispatcher, evidence cache, weekly reuse and fallback statuses to the actual screener. Completed November 8, commit8badc8e.\n- [ ] Live-check digest provider coverage and factual quality separately; preserve all returned text and warnings.
- [ ] Review daily, weekly and monthly market reports for source quality, coverage and citations.
- [ ] Add structured dilution and ATM data: shelf capacity, announced/priced/completed offerings, actual issuance, share-count changes, SEC source and dates.
- [ ] Track provider account allowance, observed rate headers, local cap and actual use separately; avoid paid API use.
- [ ] Add row-level source attribution for financial fields.
- [ ] Continue unresolved field fixes in batches of five; keep 50-Day High accepted for now.
- [x] Add the offline six field CSV comparator and pinned ten ticker input. Completed November 9; zero API calls.\n- [ ] Reconcile final CSV matches with the separate saved-source comparison before deciding whether any of these six fields needs source work.
- [ ] Keep schedules off. After a run starts, provide its link then stop monitoring unless the user asks.

### Quick digest review status

A first review of saved results found that Groq's seven FORMAT_INVALID_REFERENCES were citation-ID/format problems; available saved snippets generally support the claims, but publisher pages were not independently checked. Gemini's seven invalid cases appear to have citation-ID mismatches; only AYI $675M acquisition was confirmed against Acuity's official investor release so far. Do not describe the full requested 10+10+14 factual review as complete until individual cases have been reviewed. GitHub local format-valid is extractive and can include webpage boilerplate, so its 30 format passes are not an accuracy score.


### Digest retention and provider comparison policy (November 6, 2026)

- Preserve every generated daily digest, including outputs marked format-invalid or otherwise not passing checks. Do not delete or suppress a digest because of a citation/format issue unless Mike explicitly asks or the output creates a demonstrated problem. Keep the warning/status alongside the text so questionable output remains reviewable.
- Compare providers on the same ticker and same week whenever examples are requested. Prefer showing multiple aligned samples from each API and GitHub local extraction.
- Factual verification against saved result files and saved receipts makes no provider API calls and uses no provider credits. Fetching live publisher pages may use ordinary web access; it does not call the screener's model APIs unless the verifier explicitly invokes one.

Matched samples from run fieldlab-20261105T205616Z:

**ABG, Digest 1w**
- Groq: Barclays lowered its price target for ABG to $220, maintaining an equal-weight rating. [ABG-1]
- Gemini: Asbury Automotive Group was named to U.S. News & World Report's 2026-2027 Best Companies to Work For list; Barclays maintained Equal-Weight and lowered the target to $220. [Gemini used invalid IDs E1-E3]
- GitHub local: Barclays Maintains Equal-Weight on Asbury Automotive Group, Lowers Price Target to $220 [ABG-1]

**ABG, Digest 2w**
- Groq: ABG sold its Kia of Owings Mills dealership and real estate to Stivers Automotive Group. [ABG-2w-1]
- Gemini: Asbury completed the sale of its Kia dealership and associated real estate to Stivers. [Gemini used invalid ID E2w-1]
- GitHub local: Asbury Automotive Group completed the sale of its Kia dealership and associated real estate to Stivers Automotive Group. [ABG-2w-1]

**ABG, Digest 3w**
- Groq: ABG opened a redeveloped Herb Chambers Toyota dealership in Medford, with 200,000 square feet, 37 service bays and 570-vehicle parking. [ABG-3w-1]
- Gemini: Asbury opened the Medford facility, a 200,000-square-foot site with 37 service bays. [Gemini used invalid ID E3w-1]
- GitHub local: Describes the former five-acre site, expanded showroom, 570-plus parking spaces and 37 service bays. [ABG-3w-1]

**AYI, Digest 1w**
- Groq: Acuity agreed to acquire Parameter Technologies for $675 million, adding monitoring solutions to Intelligent Spaces. [AYI-1][AYI-3]
- Gemini: Acuity agreed to acquire Parameter for $675 million; integration into Distech Controls/Intelligent Spaces. [AYI-1][AYI-3]
- GitHub local: Acuity agreed to acquire Parameter Technologies, a data-center and critical-infrastructure monitoring provider, for $675 million. [AYI-1]

**AYI, Digest 2w**
- Groq: Morgan Stanley kept an Overweight rating and lowered Acuity's target to $380. [AYI-2w-1]
- Gemini: Same rating and target. [AYI-2w-1]
- GitHub local: Morgan Stanley Maintains Overweight on Acuity, Lowers Price Target to $380 [AYI-2w-1]

<!-- field-lab:fieldlab-20261106T164750Z -->
## Isolated digest comparison fieldlab-20261106T164750Z

Recorded UTC: 2026-11-06T16:52:12.105921+00:00
Run: https://github.com/carsourcekc-art/AI-Screener-/actions/runs/42255699601
Status: FINISHED_WITH_ERRORS
Stage: Isolated test. Production integration and factual quality review are pending.
Tickers: ABG, AYI, BV, HLI, ITRI, JAKK, LCII, PSBD, SITC, TUSK
Fields: Digest 1w, Digest 2w, Digest 3w, Digest 4w
Saved source run: 41422503234; input SHA256: da6bded7e4e41ffc3093f55ba4cb93adcb6f9573afb902d03a1e0bce8941876c

| Provider | Case outcomes | Format valid | HTTP attempts | Reserved token upper bound |
| --- | --- | --- | --- | --- |
| openrouter | {"EMPTY_RESPONSE": 19, "FORMAT_VALID": 10, "MODEL_OMITTED_FIELD": 1, "NO_SOURCE_EVIDENCE": 10} | 10 | 10 | 49180 |
| summarize | {"FORMAT_VALID": 18, "HTTP_422": 12, "NO_SOURCE_EVIDENCE": 10} | 18 | 30 | 0 |
| sumy | {"FORMAT_VALID": 30, "NO_SOURCE_EVIDENCE": 10} | 30 | 30 | 0 |

Reservations are local spending guards, not measured provider credits. Source account allowance remains separately documented.
Detailed results: outputs/field_tests/fieldlab-20261106T164750Z/REPORT.md and results.csv. Raw responses and quota headers are saved beside them.
No field is marked resolved or completed by this automated record.
<!-- /field-lab -->


## Digest review correction, November 6, 2026

The Sumy run produced 30 format-valid results but its saved ledger shows zero successful article fetches. Outputs fell back to saved snippets or headlines, so Sumy was not demonstrated on article text. The earlier GitHub local run fetched 3 of 30 pages successfully and used fallback for 27. Formatting passes do not establish accuracy. Gemini/Groq/OpenRouter received saved titles and snippets, not full articles.

Article spot checks: Acuity's Oct 26 Parameter release confirms $675m acquisition and adds expected closing, financing and forecast details missing from digests; HLI's SEC release confirms $692m revenue and $1.85 adjusted EPS; the Oct 15 LCII article adds revenue and margin details missing from digests. These spot checks do not establish overall accuracy. Article links: https://www.globenewswire.com/news-release/2026/10/26/3388087/28689/en/acuity-announces-agreement-to-acquire-parameter-technologies.html ; https://www.sec.gov/Archives/edgar/data/1302215/000130221526000071/a2q27-ex991.htm ; https://finance.yahoo.com/markets/stocks/articles/investors-got-wrong-lci-industries-071234191.html .

Both test and production news digest have 300 character limits. Consider 400–600 where warranted, retaining titles and digest output with warnings, caching by article, reusing results across weekly windows and labeling headline-only fallback. Local adapters choose first article per period; improve article retrieval and priority. No production change completed.

Candidate ordering for evaluation: Groq and Gemini first; Summarize.Free as URL backup; OpenRouter after investigating 7 of 10 calls exhausting output limit without visible text; local snippet or headline as labeled fallback. Sumy article-quality test remains outstanding. NVIDIA remains a future candidate; Cerebras returned 401 and Mistral 429. Groq, Gemini and OpenRouter median response times in these small runs were 0.47, 0.989 and 10.983 seconds; Groq and Gemini were deliberately paced 65 and 15 seconds between calls. Track caps separately from provider account allowances.

For other missing fields, prioritize structured TradingView/Yahoo/Alpaca or SEC data; use bounded AI extraction from retrieved source text as a backup and record field, units, date and URL. Without a search/fetch tool a model cannot retrieve a website on its own. User policy: preserve all generated digest text even if format checks fail. No new test run.


## Digest source comparison preparation, November 7, 2026

User authorized a 100 ticker isolated digest comparison using the saved October 30 screener data. The 600 character target and preservation of returned unverified text with warning are added to the existing Gemini screener path, pending live validation. This was the November 7 pre-integration snapshot and is superseded by the November 8 status above. Groq starts at 10 seconds and Gemini at 15 seconds with quota guards; one attempt per comparison call. All nine providers are compared separately, with caps of 100 for Groq/Gemini, 10 for NVIDIA/Cerebras/Mistral, 20 for OpenRouter/Summarize and 300 source URLs each for the local GitHub and Sumy options. Local URL caps exclude redirect hops; those are reported separately. OpenRouter is restricted to free models. Results record actual article text, saved source previews, headline fallbacks and provider errors separately. Format checks do not verify factual accuracy. Six date-only records are retained with unknown-time warnings. The comparison uses saved news rather than a fresh collection; account limits and daily availability can be lower than local caps. The user requested no continuous monitoring. Review results before constructing a provider stack and do not mark daily digest complete from this comparison.


## Production digest dispatcher, November 8, 2026

The dispatcher is integrated on the working screener branch, with Gemini, Groq and free OpenRouter sharing work in parallel; missing results move to other providers, then Summarize.Free, GitHub article extraction, Sumy and saved previews or headlines. Returned text is retained with warnings. Model summaries use saved headlines and source previews, not full article text; local extractors attempt article retrieval. Evidence matched digest cache reuses results between weekly buckets and reruns. Daily quotas are kept in a branch backed ledger independent of the optional source cache, with a run marker that stops further calls after an interrupted ledger save until recovery. Default local maximums: Groq 100 requests and 200000 tokens in 24 hours, OpenRouter 50 requests in 24 hours, Summarize.Free 100 requests in 24 hours, Gemini up to 64 requests per local day subject to its source run budget and account quota; actual remaining account allowances and external usage remain unknown. Mistral removed from future comparisons; NVIDIA comparison only. Offline mock checks include 500 tickers across four periods, failure isolation, cache reuse, concurrent handoffs and quota recovery. Real provider calls, accuracy, 500 ticker runtime and credit availability remain unverified. Digest is marked Completed in screener as of November 8, commit8badc8e. Keep live production results and quality review open until checked. Frozen prompts and historical outputs remain untouched.


## Finviz only coverage test, November 11, 2026

User approved one isolated test of 100 symbols from the supplied October 30 Finviz export. Run https://github.com/carsourcekc-art/AI-Screener-/actions/runs/43005019659 completed successfully. Finviz quote pages returned for 100/100 tickers in 136.1 seconds, with no request failures. The 30 data fields filled 2,286 of 3,000 cells; four nonoverlapping weekly news windows filled 108 of 400 cells. Four digest fields were excluded at user direction. These are availability counts, not accuracy or independent validation. The script checked the quote page and its mapped labels: a field missing there may exist elsewhere on Finviz or need a different parser. Trades returned an empty value on all 100 pages; this does not establish whether the site provides the field in a different way or at another time. Full saved results and headlines are in the run artifact, expiring December 11, 2026. No production field was changed or marked complete.

```csv
Field,Filled,Finviz Blank,Not Found on Page,No Headline in Window,News Table Missing,Request Failed
After-Hours Volume,0,0,100,0,0,0
Insider Transactions,100,0,0,0,0,0
Institutional Transactions,100,0,0,0,0,0
Institutional Ownership,100,0,0,0,0,0
Trades,0,100,0,0,0,0
EPS Next Q,99,1,0,0,0,0
Analyst Recom,99,1,0,0,0,0
EPS Growth Quarter Over Quarter,99,1,0,0,0,0
Revenue Surprise,0,0,100,0,0,0
EPS Growth This Year,98,2,0,0,0,0
EPS Surprise,0,0,100,0,0,0
LT Debt/Equity,94,6,0,0,0,0
Total Debt/Equity,94,6,0,0,0,0
Sales Growth Quarter Over Quarter,97,3,0,0,0,0
EV/EBITDA,66,34,0,0,0,0
Current Ratio,100,0,0,0,0,0
Quick Ratio,76,24,0,0,0,0
Gross Margin,71,29,0,0,0,0
Operating Margin,97,3,0,0,0,0
Profit Margin,97,3,0,0,0,0
Short Ratio,100,0,0,0,0,0
Insider Ownership,100,0,0,0,0,0
Float %,0,0,100,0,0,0
Short Float,100,0,0,0,0,0
Performance (4 Hours),0,0,100,0,0,0
200-Day Simple Moving Average,100,0,0,0,0,0
52-Week High,100,0,0,0,0,0
Performance (Half Year),100,0,0,0,0,0
Performance (YTD),100,0,0,0,0,0
Performance (Year),99,1,0,0,0,0
News 1w,26,0,0,74,0,0
News 2w,32,0,0,68,0,0
News 3w,24,0,0,76,0,0
News 4w,26,0,0,74,0,0
```
