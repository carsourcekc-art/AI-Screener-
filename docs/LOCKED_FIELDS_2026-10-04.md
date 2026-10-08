# Locked screener fields — October 4, 2026

These fields are accepted as close enough for daily use. Stop tuning them to Finviz. This lock does not prevent fixing a system-wide source or calculation error.

- Shares Float
- Short Interest
- Short Float
- Short Ratio
- EPS Surprise
- Revenue Surprise
- Gross Margin
- Operating Margin
- EV/EBITDA
- Analyst Recommendation
- Performance: Week, Month, Quarter, Half Year, YTD, and Year
- After-Hours Close
- Market Cap

Finviz exports are a temporary comparison benchmark only. The daily screener must run without Finviz. Do not add ticker-specific value overrides; fix general source or calculation rules instead.

## October 7 acceptance update — batch 1

The user explicitly prioritizes finishing fields that are comparable for daily screening; rare provider differences are not a reason to keep reopening them. Market Cap is accepted for screening, including minor discrepancies. Do not run a separate market-cap share-class perfection project. Preserve existing general safeguards; gross errors may still be fixed.

These five additional fields are accepted for daily use based on existing saved comparisons, not new downloads:

| Exact field | Existing evidence | Definition / remaining limits |
|---|---|---|
| EPS Growth This Year | 55/58 comparable | Annual forecast EPS growth. Current vendor estimates, not historical consensus. |
| EPS Next Q | 56/58 comparable | Current next-quarter estimate. Fiscal-period alignment is not independently verified for every issuer. |
| EPS Growth Quarter Over Quarter | 51/52 comparable; LFCR fiscal transition subsequently corrected | Legacy output name represents reported quarterly EPS growth year over year. Do not change its meaning or interpret it as consecutive-quarter growth. Rejected broad SEC replacements do not invalidate the retained TradingView source. |
| Beta | 252/266 within 0.05; source supplied 273/275 | Five-year provider beta. Fourteen comparator differences retained; source and benchmark dates differ. |
| After-Hours Change | 9/10 within 0.004 percentage point | After-hours price versus regular close. LTRX differed by 0.4144 percentage point. |

Sources: docs/TESTED_FIELD_ENRICHMENT_2026-10-01.md, docs/REMAINING_FIELD_RESULTS_2026-10-03.md and docs/PARALLEL_FIELD_RESULTS_2026-10-03.md. These numbers are saved test results; the user's approximate examples were not used. Acceptance means useful and close enough, not perfect or fully populated.

Stop listing the accepted fields above as unfinished merely because minority exceptions or unknown provider dates remain. Preserve evidence and conflict flags. Reopen only for a demonstrated material/general defect, not to force every vendor value to match.

Five-year highs/lows are the confirmed replacement for lifetime measurements; implementation and test status are tracked in docs/AI_SCREENER_HANDOFF.md.

Still open: Float %, Shares Outstanding exceptions, 4-hour full-run check, ownership and transaction fields, Quick Ratio broader evidence, Long-Term Debt/Equity, Total Debt/Equity remaining discrepancies, Trades, News/Daily Digest full-run checks, and full-run confirmation of the completed five-year range implementation. Process batches of five; park blocked tasks and continue. User-facing updates show only newly closed, newly changed, and blocked tasks, not the complete backlog.

## October 7 acceptance update — batch 2

After-Hours Volume is accepted for daily use. Saved historical-SIP comparisons passed 10/10 within 1% (largest difference 0.69%). The October 7 full snapshot supplies SIP-backed values for 275/289 rows (95.2%); 14 unavailable rows remain missing rather than fabricated zeros. Definition includes the closing auction and excludes administrative duplicate prints. The 35-second/12-request complete-batch safeguards remain. Source: docs/PARALLEL_FIELD_RESULTS_2026-10-03.md; actual snapshot data/snapshots/evening/2026-10-07_evening_full.csv.

Quick Ratio and Total Debt/Equity are parked for broader comparator evidence; Float % and Shares Outstanding are parked for general source/date/share-class agreement. No ticker-specific repairs were added.
