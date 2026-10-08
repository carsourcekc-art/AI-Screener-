# Field batch 8 — daily-use acceptance and recent news, October 8, 2026

## Result

**Accepted for daily use:** Shares Outstanding, Float %, Total Debt/Equity. Their ordinary repair/comparison tasks are closed. Acceptance includes the documented source exceptions below; it is not a claim that every value matches Finviz or that current fundamentals reconstruct historical data.

**Still needing evidence:** Quick Ratio source comparability and LT Debt/Equity next-new-output population. Their completed batch7 process repairs remain completed.

**News:** completed a bounded AI-assisted web-search trial and fixed a demonstrated shared issuer-name parser defect. Daily AI web search is not enabled by this batch. Existing Gemini digest generation still summarizes collected dated headlines. News remains an active, bounded improvement task.

## Five-field decision

| Field | Decision | Saved evidence and limits |
|---|---|---|
| Shares Outstanding | Accepted: daily listed-share basis with source exceptions | Saved 289/289 populated. Same-response TradingView share/float pairing is already implemented and tested; dated SEC fallback and reviewed class scopes remain. Indirect reference derived from Finviz float shares / float percentage: 252/281 provider counts within 1%. The upload has no direct Shares Outstanding column, so this is not an independent direct validation. |
| Float % | Accepted: daily use with source exceptions | Tested research replay gives 288/289 valid; 260/282 within 1 percentage point, median difference 0.0311 pp. There are 22 outside that tolerance, largest 43.4553 pp. Invalid float/share pairs remain missing and flagged; no clamp, zero fill or ticker adjustments. |
| Total Debt/Equity | Accepted: broad daily screening with source exceptions | Saved 260/289 populated. Paired 253; median absolute ratio difference 0.00361. Broad threshold agreement: 249/253 below 0.5; 248/253 below 1; 250/253 below 2. Ordinary small differences usually preserve broad debt classifications. Precision is weaker: 212/253 at previous strict tolerance; 230/253 within greater of 0.02 ratio units or 10%. Largest difference 8.06815 remains material. |
| Quick Ratio | Source comparability retained for a future evidence batch | High population alone is insufficient: 286/289 populated, but only 67/269 within previous tolerance; median absolute difference 0.144 and large minority outliers. The strict SEC formula/sample tests are completed; broader provider values remain unaccepted. |
| LT Debt/Equity | Next-new-output coverage check, then source comparison | Old Oct7 output has only 28/289 values and 8/24 paired values within previous tolerance. It predates the batch7 dated calculation/cache and missing-only SEC fallback. Do not judge the new fallback from that old output or overwrite the output to manufacture a check. |

These are purpose-based acceptance decisions following Mike's instruction to lock in useful approximate fields. The broad debt cutoffs above are research comparisons, not new selection rules. No production filter, frozen prompt, numeric provider or accepted value is changed in this batch.

Shares/float research evidence is the already saved source probe and actual-helper regression, not a new live snapshot. Source scopes and minority discrepancies remain documented limitations; they do not automatically reopen accepted fields. A specific newly demonstrated process defect may reopen a field.

Full metrics and input checksums: [batch8_daily_acceptance_2026-10-08.json](evidence/batch8_daily_acceptance_2026-10-08.json).

## News result

The upload has a latest headline for all 297 stocks, while Oct7 has 118/289 recent collector headlines. However, **206/297 Finviz latest headlines are older than four days** at an Oct7 23:59:59 ET calendar cutoff; only 91 are within that calendar window. This age check is not an exact collector capture-window comparison: the collector caps its own window at the actual run time, and later headlines may be unavailable then. Do not insert months-old news into a recent-news field just to obtain full population.

A bounded search of seven issuers found mostly old stories or routine filing notices in the first five. Two targeted checks confirmed recent issuer releases missing from the saved collector:
- St. Joe: October6 release; company website confirms 4:05 PM EDT.
- Distribution Solutions Group: October7 release confirmed in issuer press archive; exact 15:30 timestamp is from the supplied export, not independently verified on the blocked release-detail page.

Verified sources:
- https://thestjoecompany.gcs-web.com/news-releases/news-release-details/st-joe-company-announces-launch-custom-homesite-sales-its-newest
- https://investor.distributionsolutionsgroup.com/news/press-releases

**Shared defect:** saved company names can contain a moved article, e.g. "Company (The)", or a cut-off comma-delimited legal ending, e.g. "Group, I". The old exact issuer alias then rejects an otherwise valid issuer headline.

**Fix:** normalize only those article/legal-ending forms before existing exact issuer-name matching. Core company words and word boundaries stay required. Related-ticker peer stories remain excluded; publication-date and URL requirements remain unchanged. No ticker-specific routing, fallback values, new provider requests or request-budget increases.

Tests use the two source-verified titles in explicitly synthetic Yahoo-shaped wrappers, plus generic positive/negative names, peer stories, undated dates and unsafe URLs. They establish parsing behavior, not actual live Yahoo retrieval or full headline coverage.

AI web search is practical as a small targeted supplement when a selected stock lacks recent issuer news; this trial does not justify searching the whole archive every day. Google documents a grounded search API with citations, and bills search separately depending on model: https://ai.google.dev/gemini-api/docs/google-search and https://ai.google.dev/gemini-api/docs/pricing. No new paid search setting or daily automated search integration is enabled.

A bounded optional TradingView ratio probe could not complete because network approval was cancelled; no new ratio source evidence or replacement is claimed. The field decisions above use saved evidence.

## Validation / next step

Targeted actual-parser and existing collector checks passed (39 cases). The full local suite passed 225 tests and 22 subtests in 8.18 seconds. Full GitHub code/integration checks and eight frozen prompts are recorded after saving. Passing parsing tests does not establish new live provider coverage.

Next: check the next genuinely new output once for LT fallback/ratio metadata, shares source pairing, insider/institutional source coverage, news and digest statuses, and archive files. Keep the three accepted fields closed. Continue a bounded ownership/transaction source batch while these live checks await new data. Keep targeted AI news recovery active if the next file still misses dated issuer stories; do not recycle the completed alias repair.


Post-save verification: implementation `2ff3a44ceed54496acc5fd73a5ab8c7789f3fe04` is applied on main. Both GitHub checks passed: [Daily Automated Screener](https://github.com/thedukeryan/AI-Screener-/actions/runs/37787272081) and [Quick Enrichment Verification](https://github.com/thedukeryan/AI-Screener-/actions/runs/37787271942). Logs confirm 225 tests and 22 subtests, eight frozen prompts verified, and immutable Oct7 evening output skipped. Eight implementation/evidence/checkpoint files read back exactly. No new daily population or whole-universe news coverage is claimed.
