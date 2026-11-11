# Screener field correction checklist

Updated November 11, 2026. This is the current field queue and replaces the earlier batch order. The [change register](SCREENER_CHANGE_REGISTER_2026-11-02.md) retains historical experiments. The [investigation notes](FIELD_INVESTIGATION_CORRECTIONS_2026-11-11.md) explain the benchmark correction and initial five fields.

Difficulty is an estimate from 1 (easiest) to 5 (hardest). Batches follow priority, with easier work first within each batch. The batches organize corrections. One explicitly approved test can cover all agreed fields, including news and digest.

Filled and blank counts are from [November 10 run 42951849559](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/42951849559). They measure coverage. Confirm accuracy using an independent Finviz export for the same session. The earlier independent comparison shared 23 tickers. Flag single ticker outliers for review and confirm a repeated problem before changing a formula. For blank earnings or news, check whether source data exists before calling it a defect.

## Batch 1. Original priority fields

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| After-Hours Volume | 1 | 99 | 1 | Fix on working branch; comparison pending | The saved replay improved median relative error from 622% to 0.42%. Compare with a Finviz export for the same session. |
| Insider Transactions | 2 | 93 | 7 | Coverage gap | Finviz supplied 93 values. SEC Form 4 buys and sells measure a different quantity. |
| Institutional Transactions | 2 | 92 | 8 | Coverage gap | Finviz supplied 92 values. Check why eight remain blank. |
| Institutional Ownership | 3 | 100 | 0 | Accuracy review | Earlier median gap was 2.12 percentage points. Check source date and share basis. |
| Trades | 4 | 99 | 1 | Accuracy review | Earlier median relative gap was about 72.5%. Check feed coverage and what counts as a trade. |

## Batch 2. Largest earnings and analyst gaps

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| EPS Next Q | 2 | 79 | 21 | Coverage gap | Check whether a next quarter estimate exists for the blank rows. |
| Analyst Recom | 2 | 82 | 18 | Coverage gap | Check recommendation availability and scale. |
| EPS Growth Quarter Over Quarter | 3 | 72 | 28 | Coverage gap | Check whether both comparable quarters are available. |
| Revenue Surprise | 3 | 73 | 27 | Coverage gap | Check actual and consensus revenue for the same reporting period. |
| EPS Growth This Year | 3 | 81 | 19 | Coverage and accuracy review | Check fiscal year and reported versus forecast EPS. |

## Batch 3. Other earnings and financial gaps

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| EPS Surprise | 2 | 87 | 13 | Coverage gap | Check reported EPS and consensus for the same quarter. |
| LT Debt/Equity | 2 | 92 | 8 | Coverage and accuracy review | Align reporting periods and debt definitions. |
| Total Debt/Equity | 2 | 90 | 10 | Coverage and accuracy review | Align reporting periods and debt definitions. |
| Sales Growth Quarter Over Quarter | 2 | 90 | 10 | Coverage and accuracy review | Check the fiscal periods and confirm recurring differences. |
| EV/EBITDA | 3 | 87 | 13 | Coverage and accuracy review | Check valuation date, reporting period and treatment of negative EBITDA. |

## Batch 4. Ratios and margins

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| Current Ratio | 2 | 93 | 7 | Coverage and accuracy review | Compare balance sheet periods. |
| Quick Ratio | 2 | 93 | 7 | Coverage and accuracy review | Compare periods and the assets included. |
| Gross Margin | 2 | 99 | 1 | Accuracy review | Check for recurring period differences. |
| Operating Margin | 2 | 99 | 1 | Accuracy review | Check for recurring period differences. |
| Profit Margin | 3 | 99 | 1 | Accuracy review | Investigate the large prior gaps and confirm the period and sign. |

## Batch 5. Ownership, float and short data

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| Short Ratio | 2 | 100 | 0 | Accuracy review | Check volume basis and report date. |
| Insider Ownership | 3 | 100 | 0 | Accuracy review | Check date and shares outstanding basis. |
| Float % | 3 | 98 | 2 | Accuracy review | Check share class and float denominator. |
| Short Float | 3 | 100 | 0 | Accuracy review | Check the short interest report date and float used. |
| Performance (4 Hours) | 3 | 92 | 8 | Coverage and accuracy review | Check observation times and source prices. |

## Batch 6. Price history and technical calculations

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| 200-Day Simple Moving Average | 2 | 96 | 4 | Coverage and accuracy review | Check sufficient history and split adjustments. |
| 52-Week High | 2 | 99 | 1 | Accuracy review | Check price history and adjustments. |
| Performance (Half Year) | 3 | 97 | 3 | Accuracy review | Check adjustment for splits and distributions. |
| Performance (YTD) | 3 | 95 | 5 | Accuracy review | Check starting price and adjustments. |
| Performance (Year) | 3 | 95 | 5 | Accuracy review | Check adjustment for splits and distributions. |

## Batch 7. News and first digest window

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| News Title | 2 | 90 | 10 | Quality review | Week 1. Check full headline, link, publisher, date and ticker. |
| News 2w | 2 | 80 | 20 | Quality review | Check dates, ticker matches and duplicate stories. |
| News 3w | 2 | 72 | 28 | Quality review | Check dates, ticker matches and duplicate stories. |
| News 4w | 2 | 69 | 31 | Quality review | Check dates, ticker matches and duplicate stories. |
| Digest 1w | 3 | 89 | 11 | Integrated; quality review | Daily Digest also filled 89. Check summary facts against available articles or clearly labeled snippets. |

## Batch 8. Remaining digest windows

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| Digest 2w | 3 | 80 | 20 | Integrated; quality review | Check article support and reuse of saved summaries. |
| Digest 3w | 3 | 72 | 28 | Integrated; quality review | Check article support and reuse of saved summaries. |
| Digest 4w | 3 | 69 | 31 | Integrated; quality review | Check article support and reuse of saved summaries. |

## Parked and planned items

The tracked batch fields all had some data. Analyst Target Mean and Analyst Target Upside were 0 of 100 in the detailed output and were outside the original correction queue. Determine whether they are intended output fields and whether source data exists before assigning them to a batch.

Earnings Date (96 filled), EPS (TTM) (99 filled), and Market Cap (100 filled) were in the old proposed batches. Keep them parked pending evidence of a repeated issue. 50 Day High remains accepted at Mike's direction.

Daily, weekly and monthly market reports exist and still need a quality review. Structured dilution, shelf capacity, ATM offerings and actual issuance remain planned additions. The existing offering flag is a signal only.

## Record progress

For each field, log the date, sources and formulas tried, test inputs, fill counts, differences versus the independent reference, and what worked or failed. Mark **Resolved** when evidence supports the method. Mark **Completed** only after the method is wired into the actual screener and record the date, commit and caller. The digest dispatcher was integrated November 8 in commit 8badc8e. Its separate quality review remains open. The After Hours Volume code is on the working branch in commit fc8d6dd. Its same session comparison remains open.

Start, rerun or cancel a test or screener only when Mike explicitly instructs that action. Questions, discussion, planning and edits do not authorize a launch.
