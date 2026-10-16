# Field review checkpoint — October 16, 2026

This records the exact field counts in GitHub run **38827008172**, for market session **2026-10-15**. I checked the saved 500-row CSV against its health report. It has **500 unique stocks**, and all 72 reported field counts match the CSV. Count means nonblank values in the exported field, not an accuracy audit.

**This checkpoint stops before the requested review of prior project conversations and historical files.** Wait for Mike to review the field list and give the go-ahead before doing that work.

User’s remembered decisions to check after authorization:
- Four-hour performance was previously calculated from prices at different times and reportedly worked automatically. The last export contains 0 values in that field. Do not treat this export count as proof the old calculation was never implemented.
- For all-time high/low, the user recalls agreeing that “5hr high low” was good enough. Record that wording as provided; verify the intended period and exact method during the authorized history review.
- The latest file separately contains 52-week and 50-day high/low values.

| Full field name | Exact CSV column title | Values found |
|---|---|---:|
| Row number | `No.` | 500/500 |
| Stock ticker | `Ticker` | 500/500 |
| Company name | `Company` | 500/500 |
| Business sector | `Sector` | 440/500 |
| Industry | `Industry` | 440/500 |
| Market capitalization | `Market Cap` | 500/500 |
| Earnings per share (trailing twelve months) | `EPS (ttm)` | 236/500 |
| Earnings per share (next quarter) | `EPS Next Q` | 74/500 |
| Earnings per share growth (this year) | `EPS Growth This Year` | 0/500 |
| Sales growth (quarter over quarter) | `Sales Growth Quarter Over Quarter` | 215/500 |
| Earnings per share growth (quarter over quarter) | `EPS Growth Quarter Over Quarter` | 113/500 |
| Sales revenue | `Sales` | 355/500 |
| Earnings per share surprise | `EPS Surprise` | 74/500 |
| Revenue surprise | `Revenue Surprise` | 0/500 |
| Enterprise value to earnings before interest, taxes, depreciation and amortization | `EV/EBITDA` | 210/500 |
| Shares available to trade | `Shares Float` | 451/500 |
| Tradable shares as a percentage of shares outstanding | `Float %` | 451/500 |
| Company insider ownership | `Insider Ownership` | 237/500 |
| Company insider transactions | `Insider Transactions` | 0/500 |
| Institutional ownership | `Institutional Ownership` | 237/500 |
| Institutional transactions | `Institutional Transactions` | 0/500 |
| Shorted shares as a percentage of tradable shares | `Short Float` | 221/500 |
| Short ratio (days to cover) | `Short Ratio` | 237/500 |
| Shares sold short | `Short Interest` | 237/500 |
| Current assets divided by current liabilities | `Current Ratio` | 227/500 |
| Quick assets divided by current liabilities | `Quick Ratio` | 227/500 |
| Long-term debt to equity | `LT Debt/Equity` | 0/500 |
| Total debt to equity | `Total Debt/Equity` | 209/500 |
| Gross profit margin | `Gross Margin` | 237/500 |
| Operating profit margin | `Operating Margin` | 237/500 |
| Net profit margin | `Profit Margin` | 237/500 |
| Price performance over four hours | `Performance (4 Hours)` | 0/500 |
| Price performance (week) | `Performance (Week)` | 459/500 |
| Price performance (month) | `Performance (Month)` | 459/500 |
| Price performance (quarter) | `Performance (Quarter)` | 455/500 |
| Price performance (half year) | `Performance (Half Year)` | 446/500 |
| Price performance (year to date) | `Performance (YTD)` | 442/500 |
| Price performance (year) | `Performance (Year)` | 437/500 |
| Beta (price movement compared with the market) | `Beta` | 211/500 |
| Average true range | `Average True Range` | 459/500 |
| Volatility (week) | `Volatility (Week)` | 459/500 |
| Volatility (month) | `Volatility (Month)` | 459/500 |
| 20-day simple moving average | `20-Day Simple Moving Average` | 459/500 |
| 50-day simple moving average | `50-Day Simple Moving Average` | 456/500 |
| 200-day simple moving average | `200-Day Simple Moving Average` | 442/500 |
| Highest price (50 days) | `50-Day High` | 459/500 |
| Lowest price (50 days) | `50-Day Low` | 459/500 |
| Highest price (52 weeks) | `52-Week High` | 455/500 |
| Lowest price (52 weeks) | `52-Week Low` | 455/500 |
| Five-year high price field (exported column is titled “All-Time High”) | `All-Time High` | 0/500 |
| Five-year low price field (exported column is titled “All-Time Low”) | `All-Time Low` | 0/500 |
| 14-period relative strength index | `Relative Strength Index (14)` | 459/500 |
| Next earnings date | `Earnings Date` | 231/500 |
| Price change since open | `Change from Open` | 459/500 |
| Opening price gap | `Gap` | 459/500 |
| Analyst recommendation | `Analyst Recom` | 154/500 |
| Average trading volume | `Average Volume` | 500/500 |
| Trading volume compared with average | `Relative Volume` | 459/500 |
| Trading volume | `Volume` | 498/500 |
| Number of trades | `Trades` | 0/500 |
| Previous closing price | `Prev Close` | 498/500 |
| Opening price | `Open` | 498/500 |
| Session high price | `High` | 498/500 |
| Session low price | `Low` | 498/500 |
| Current share price | `Price` | 498/500 |
| Price change | `Change` | 498/500 |
| After-hours closing price | `After-Hours Close` | 0/500 |
| After-hours price change | `After-Hours Change` | 0/500 |
| After-hours trading volume | `After-Hours Volume` | 0/500 |
| News publication time | `News Time` | 28/500 |
| News headline | `News Title` | 28/500 |
| Daily news digest | `Daily Digest` | 0/500 |

## What this count does and does not mean

A zero says that field was blank in this specific exported file. It does not establish that no prior solution exists or that no source can provide it. The historical review is waiting for your go-ahead.

The collector did not finish all stages. The saved run took 23 minutes 44 seconds and was marked partial after one optional company-data request stopped making progress. Do not treat blank later-stage fields as proof they were fully attempted.

## Saved run

- [GitHub run](https://github.com/thedukeryan/AI-Screener-/actions/runs/38827008172)
- [Regular 72-column CSV](../outputs/research/2026-10-15/38827008172/screener.csv)
- [Extended 292-column file](../outputs/research/2026-10-15/38827008172/extended.csv)
- [Health report](../outputs/research/2026-10-15/38827008172/health.json)
- [Run review](RESEARCH_RUN_REVIEW_2026-10-15.md)

**Next:** Mike reviews this exact list. After his go-ahead, inspect every available project conversation, saved file and GitHub record for prior decisions, working methods and missing fields. Do not repeat tests or source calls until comparing them with that record.
