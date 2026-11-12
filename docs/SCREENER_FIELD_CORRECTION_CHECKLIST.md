# Screener field correction checklist

Updated November 11, 2026. This is the current field queue and replaces the earlier batch order. The [change register](SCREENER_CHANGE_REGISTER_2026-11-02.md) retains historical experiments. The [investigation notes](FIELD_INVESTIGATION_CORRECTIONS_2026-11-11.md) explain the benchmark correction and initial five fields.

Difficulty is an estimate from 1 (easiest) to 5 (hardest). Batches follow priority, with easier work first within each batch. The batches organize corrections. One explicitly approved test can cover all agreed fields, including news and digest.

Filled and blank counts are from [November 10 run 42951849559](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/42951849559). They measure coverage. Confirm accuracy using an independent Finviz export for the same session. The earlier independent comparison shared 23 tickers. Flag single ticker outliers for review and confirm a repeated problem before changing a formula. For blank earnings or news, check whether source data exists before calling it a defect.


## Finviz production update, November 12, 2026

Production implementation commit: [42e1bfe](https://github.com/carsourcekc-art/AI-Screener-/commit/42e1bfe820a91eb81b691366bd12fd4bb956e7c8).

The 24 fields marked Completed below use the Finviz public quote page as the preferred source in the full screener. The caller is `scripts/run_research.py` through `enrich_retained_finviz`; missing values retain other sources. The 100 ticker Finviz-only comparison found exact displayed matches where both the quote page and the supplied Finviz CSV had values. This establishes output parity, not independent calculation accuracy. Offline checks cover mapping, source priority, fallback and weekly article retention; live 500 ticker coverage is not yet verified.

The six fields left open from this comparison are After-Hours Volume, Trades, Revenue Surprise, EPS Surprise, Float %, and Performance (4 Hours): the Finviz-only test did not capture them. News and digest quality remain separate open reviews. Finviz quote pages are a news title and URL backup; up to four articles are retained for each of four weekly periods. Existing weekly digest processing uses the retained articles and existing cache and provider budgets.

## Longer term fields and share supply, November 12, 2026

Added to the full screener working branch. The final CSVs append the new values for the selected ticker rows. `screener_details.csv` retains source URLs, dates and available timestamps. The existing 72 column reference export and saved historical files keep their original format.

| Fields | Source and definition |
| --- | --- |
| PEG, Price/Cash, Price/Free Cash Flow, EV/Sales | Finviz public quote table. Reported multiples. |
| ROIC, EPS Growth TTM, Sales Growth TTM, EPS Growth Next Year, EPS Growth Next 5 Years | Finviz public quote table. TTM figures are reported growth. Future EPS figures are estimates. |
| EPS Growth Past 3 Years, EPS Growth Past 5 Years, Sales Growth Past 3 Years, Sales Growth Past 5 Years | Finviz paired quote values. Each period keeps its own position when its partner is blank. |
| Performance (3 Years), Performance (5 Years) | Finviz quote returns over the published 756 and 1,260 trading day windows. |
| Dividend Yield, Payout Ratio, Dividend Growth (3 Years), Dividend Growth (5 Years) | Finviz quote. Yield uses the reported estimate, with trailing yield as fallback. |
| Dividend Growth (1 Year) | SEC cash dividends declared per common share for consecutive fiscal years, when comparable reported values exist. |
| SEC Reported Shares Outstanding, Shares Outstanding Change (3 Months), Shares Outstanding Change (6 Months), Shares Outstanding Change (12 Months) | SEC point in time issuer share counts with their filing and measurement dates. Each change uses the original count closest to the target horizon within 45 days. The latest count must be within 145 days of cutoff to calculate a change. Counts are as reported and can reflect splits, repurchases or other changes. |
| Shelf Registration Filing Date, Shelf Registered Amount USD, ATM Program Filing Date, ATM Program Amount USD | Most recent matching SEC filing and stated amount when explicit. These amounts describe capacity disclosed in that filing. |
| Offering Announced Filing Date, Offering Priced Filing Date, Offering Completed Filing Date, Warrant Filing Date, Actual Issuance Filing Date, Actual Shares Issued | Most recent matching SEC filing by event type. Actual Shares Issued is the explicitly disclosed count for that filing, when unambiguous. It is not a period total. |

The new quote fields use the same request and source priority as the November 12 Finviz update. Missing values retain any existing source data. The Finviz report records incomplete requests and observation time. Use Finviz snapshots for backtests only after their saved observation time. [Finviz field definitions](https://finviz.com/help/screener)

The SEC pass uses public EDGAR company facts, submissions, and selected filing documents. It prioritizes share facts for all selected tickers and shares one request limit across the SEC pass. The filing scan is limited to eight eligible recent documents per issuer over 365 days, one linked press release per eligible current report, and the stage budget. The report distinguishes partial scans, no matches in scanned filings and unavailable sources. Missing events and amounts remain blank. `sec_financing_events.csv` lists dated evidence by event type, with the filing accession and source URL. [SEC EDGAR data](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)

Live coverage across 500 tickers is pending. The existing news based offering flag stays separate from reported share counts and SEC events.

## Batch 1. Original priority fields

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| After-Hours Volume | 1 | 99 | 1 | Fix on working branch; comparison pending | The saved replay improved median relative error from 622% to 0.42%. Compare with a Finviz export for the same session. |
| Insider Transactions | 2 | 93 | 7 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Institutional Transactions | 2 | 92 | 8 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Institutional Ownership | 3 | 100 | 0 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Trades | 4 | 99 | 1 | Accuracy review | Earlier median relative gap was about 72.5%. Check feed coverage and what counts as a trade. |

## Batch 2. Largest earnings and analyst gaps

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| EPS Next Q | 2 | 79 | 21 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Analyst Recom | 2 | 82 | 18 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| EPS Growth Quarter Over Quarter | 3 | 72 | 28 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Revenue Surprise | 3 | 73 | 27 | Coverage gap | Check actual and consensus revenue for the same reporting period. |
| EPS Growth This Year | 3 | 81 | 19 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |

## Batch 3. Other earnings and financial gaps

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| EPS Surprise | 2 | 87 | 13 | Coverage gap | Check reported EPS and consensus for the same quarter. |
| LT Debt/Equity | 2 | 92 | 8 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Total Debt/Equity | 2 | 90 | 10 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Sales Growth Quarter Over Quarter | 2 | 90 | 10 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| EV/EBITDA | 3 | 87 | 13 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |

## Batch 4. Ratios and margins

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| Current Ratio | 2 | 93 | 7 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Quick Ratio | 2 | 93 | 7 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Gross Margin | 2 | 99 | 1 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Operating Margin | 2 | 99 | 1 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Profit Margin | 3 | 99 | 1 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |

## Batch 5. Ownership, float and short data

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| Short Ratio | 2 | 100 | 0 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Insider Ownership | 3 | 100 | 0 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Float % | 3 | 98 | 2 | Accuracy review | Check share class and float denominator. |
| Short Float | 3 | 100 | 0 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Performance (4 Hours) | 3 | 92 | 8 | Coverage and accuracy review | Check observation times and source prices. |

## Batch 6. Price history and technical calculations

| Field | Difficulty | Filled | Blank | Status | Evidence or next check |
| --- | ---: | ---: | ---: | --- | --- |
| 200-Day Simple Moving Average | 2 | 96 | 4 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| 52-Week High | 2 | 99 | 1 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Performance (Half Year) | 3 | 97 | 3 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Performance (YTD) | 3 | 95 | 5 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |
| Performance (Year) | 3 | 95 | 5 | Completed in screener | Finviz public quote page is primary; earlier source retained when missing. 100 ticker comparison matched where both were populated. |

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

Daily, weekly and monthly market reports exist and still need a quality review. See the November 12 section above for the SEC share supply fields and their coverage limits.

## Record progress

For each field, log the date, sources and formulas tried, test inputs, fill counts, differences versus the independent reference, and what worked or failed. Mark **Resolved** when evidence supports the method. Mark **Completed** only after the method is wired into the actual screener and record the date, commit and caller. The digest dispatcher was integrated November 8 in commit 8badc8e. Its separate quality review remains open. The After Hours Volume code is on the working branch in commit fc8d6dd. Its same session comparison remains open.

Start, rerun or cancel a test or screener only when Mike explicitly instructs that action. Questions, discussion, planning and edits do not authorize a launch.
