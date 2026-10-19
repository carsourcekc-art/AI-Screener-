# 500 ticker run review (Run 14)

Run: [GitHub Actions #39106662123](https://github.com/thedukeryan/AI-Screener-/actions/runs/39106662123)  
Session: 2026-10-16. Collection finished 2026-10-18. Runtime: 58m 54s.  
Code used for the run: `2457c5eb698ec852266f2b2c09c63821510eec0b`.

## What happened

- GitHub workflow: **success**. The data report says **PARTIAL** because some fields were blank; it kept all 500 rows.
- The first-pass list had 2,574 candidates. The test chose 500 for slower lookups. It saved all 2,574 basic records.
- Price-history batch: 500 requested, 17 requests, all HTTP 200. Three tickers had no technical/detail row: CTY, RTSN, RZAI. Remaining technical/detail rows: 497.
- Yahoo detail collection: 1,962 requests, all HTTP 200, no rate-limit responses.
- NewsData and Alpaca news used 20 and 8 requests respectively, all HTTP 200. Those are the screener's configured per-run caps, not evidence that either provider ran out of account credits.
- Keyless website/news search visited 497 tickers and found headlines for 89. It made 2,066 requests; the search phase had 934 requests and about 22 minutes left in its configured budgets when it ended. The 239 HTTP errors were source-level errors and do not mean 239 tickers failed.
- Gemini generated 61 daily digests. Its status was partial/no-match for most other rows.
- Market report completed. SPY: -1.11% day / -1.97% week; QQQ: -2.50% / -5.52%; IWM: -1.69% / -3.05%. 141 of 500 rose. Energy led sectors (+2.52%); technology was weakest (-3.02%).

## ChatGPT / web sourcing

ChatGPT web/plugin sourcing did **not** run during this GitHub workflow. The saved report records zero web calls, zero articles verified, and zero fields applied. The workflow produced a handoff file for outside ChatGPT review; that is not an automatic connection to ChatGPT. A separate 20-ticker ChatGPT sourcing trial was run on Oct 17 and saved separately; it found 9 verified headlines after the review pass. That small trial did not validate sourcing on all 500 tickers.

## All fields in the 72-column screener export

Counts are populated rows out of 500. A blank is counted as missing. The old export had empty lifetime-high/low columns; those are being replaced for future runs by actual 5-year high/low prices.

| Exact field title | Populated | Coverage |
|---|---:|---:|
| No. | 500/500 | 100.0% |
| Ticker | 500/500 | 100.0% |
| Company | 500/500 | 100.0% |
| Sector | 476/500 | 95.2% |
| Industry | 476/500 | 95.2% |
| Market Cap | 500/500 | 100.0% |
| EPS (ttm) | 325/500 | 65.0% |
| EPS Next Q | 424/500 | 84.8% |
| EPS Growth This Year | 419/500 | 83.8% |
| Sales Growth Quarter Over Quarter | 293/500 | 58.6% |
| EPS Growth Quarter Over Quarter | 392/500 | 78.4% |
| Sales | 402/500 | 80.4% |
| EPS Surprise | 430/500 | 86.0% |
| Revenue Surprise | 395/500 | 79.0% |
| EV/EBITDA | 402/500 | 80.4% |
| Shares Float | 492/500 | 98.4% |
| Float % | 492/500 | 98.4% |
| Insider Ownership | 327/500 | 65.4% |
| Insider Transactions | 0/500 | 0.0% |
| Institutional Ownership | 327/500 | 65.4% |
| Institutional Transactions | 0/500 | 0.0% |
| Short Float | 493/500 | 98.6% |
| Short Ratio | 494/500 | 98.8% |
| Short Interest | 497/500 | 99.4% |
| Current Ratio | 308/500 | 61.6% |
| Quick Ratio | 438/500 | 87.6% |
| LT Debt/Equity | 401/500 | 80.2% |
| Total Debt/Equity | 279/500 | 55.8% |
| Gross Margin | 454/500 | 90.8% |
| Operating Margin | 462/500 | 92.4% |
| Profit Margin | 327/500 | 65.4% |
| Performance (4 Hours) | 473/500 | 94.6% |
| Performance (Week) | 497/500 | 99.4% |
| Performance (Month) | 497/500 | 99.4% |
| Performance (Quarter) | 491/500 | 98.2% |
| Performance (Half Year) | 482/500 | 96.4% |
| Performance (YTD) | 478/500 | 95.6% |
| Performance (Year) | 473/500 | 94.6% |
| Beta | 485/500 | 97.0% |
| Average True Range | 497/500 | 99.4% |
| Volatility (Week) | 497/500 | 99.4% |
| Volatility (Month) | 497/500 | 99.4% |
| 20-Day Simple Moving Average | 497/500 | 99.4% |
| 50-Day Simple Moving Average | 494/500 | 98.8% |
| 200-Day Simple Moving Average | 478/500 | 95.6% |
| 50-Day High | 497/500 | 99.4% |
| 50-Day Low | 497/500 | 99.4% |
| 52-Week High | 491/500 | 98.2% |
| 52-Week Low | 491/500 | 98.2% |
| All-Time High | 0/500 | 0.0% |
| All-Time Low | 0/500 | 0.0% |
| Relative Strength Index (14) | 497/500 | 99.4% |
| Earnings Date | 315/500 | 63.0% |
| Change from Open | 497/500 | 99.4% |
| Gap | 497/500 | 99.4% |
| Analyst Recom | 436/500 | 87.2% |
| Average Volume | 500/500 | 100.0% |
| Relative Volume | 497/500 | 99.4% |
| Volume | 500/500 | 100.0% |
| Trades | 0/500 | 0.0% |
| Prev Close | 500/500 | 100.0% |
| Open | 500/500 | 100.0% |
| High | 500/500 | 100.0% |
| Low | 500/500 | 100.0% |
| Price | 500/500 | 100.0% |
| Change | 500/500 | 100.0% |
| After-Hours Close | 404/500 | 80.8% |
| After-Hours Change | 404/500 | 80.8% |
| After-Hours Volume | 300/500 | 60.0% |
| News Time | 89/500 | 17.8% |
| News Title | 89/500 | 17.8% |
| Daily Digest | 61/500 | 12.2% |

## Full detail file

The 368-column extended dataset and field-by-field coverage guide are saved with the run:
- [Extended dataset](https://github.com/thedukeryan/AI-Screener-/blob/main/outputs/research/2026-10-16/39106662123/extended.csv)
- [Field guide with every extended field and count](https://github.com/thedukeryan/AI-Screener-/blob/main/outputs/research/2026-10-16/39106662123/field_guide.csv)
- [Health and coverage report](https://github.com/thedukeryan/AI-Screener-/blob/main/outputs/research/2026-10-16/39106662123/health.json)
- [News/search report](https://github.com/thedukeryan/AI-Screener-/blob/main/outputs/research/2026-10-16/39106662123/keyless_news_report.json)
- [Market report](https://github.com/thedukeryan/AI-Screener-/blob/main/outputs/research/2026-10-16/39106662123/market_report.md)

## Changes made after reviewing the run

- Future standard screener exports use **5-Year High** and **5-Year Low** (both were available for 497/500 in the run's extended data).
- Removed lifetime high/low fields and lifetime high/low dates/source/period/distance fields from future published research outputs.
- Raised the bounded NewsData request cap from 20 to 40 and the Alpaca news cap from 8 to 16. Both providers reached their local caps with successful HTTP responses; no API quota error was recorded. Overall news request and time budgets remain unchanged.
- Automatic schedules remain off. Desired cadence is one run shortly after market open and one at 8:00 p.m. Central / 6:00 p.m. Pacific. At the measured 58m54s per run, two weekday runs would consume roughly 2,600 GitHub Actions minutes per month before overhead. Cache/reuse and separate morning/evening refreshes should be measured before enabling that cadence. Slow-changing data such as 5-year highs/lows and company fundamentals should be reused; live price/performance should refresh each run.
- The morning/evening times and the 20-ticker ChatGPT source trial are documented for follow-up. Automatic ChatGPT sourcing still needs a supported connection/hand-off implementation; no ChatGPT API was used or assumed.
