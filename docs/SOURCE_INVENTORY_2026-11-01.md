# Screener source inventory

Latest review: see [source recovery](SOURCE_RECOVERY_2026-11-01.md). Saved run
41277256276 improves field coverage versus the same earlier 25 tickers. New
repairs retain usable fallback articles, verify undated search links at their
publisher, correct duplicate request counting and record adapter requests.
TradingView detail enrichment ran in the saved test; only its optional broad
discovery path was unused. Fresh source testing is now a separate cache option.
These repairs have offline checks only and no new source run.

Sol has since corrected the Finviz final pass and digest handling and added
optional TradingView discovery. See [the current implementation review](SOL_BATCH_REVIEW_20261031.md).
The measurements below remain the saved earlier run, rather than new live results.

Checked November 1, 2026 against the working branch and the latest saved source run, [41245900496](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/41245900496). It took 8 minutes 53 seconds total; collection itself took 8 minutes 11 seconds. Its [full field counts](https://github.com/carsourcekc-art/AI-Screener-/blob/a6d2a98891ae8aa4bdbc8ede34d7365615288694/outputs/research/2026-10-30/41245900496/health.json) are in the saved health report; the saved CSV is [here](https://github.com/carsourcekc-art/AI-Screener-/raw/a6d2a98891ae8aa4bdbc8ede34d7365615288694/outputs/research/2026-10-30/41245900496/screener.csv).

“Code present” means the screener contains a route for the source. “Tried” means the saved run has a receipt for it. “Filled” means the source receipt names a value accepted into a field. A key name or installed package alone does not prove a working source. No key values are listed here.

## What the latest run shows

| Source or route | What it can supply | Latest saved evidence | Status |
|---|---|---|---|
| Yahoo discovery | Fresh filtered US ticker list and basic quote facts | 13 requests: 12 succeeded and one returned 404; 2,573 basic rows saved | Working for the current filtered universe, not every US listing |
| Yahoo collector | Price history, technicals, company and financial fields | 56 requests, all HTTP 200 | Used; per-field source fills are not fully counted yet |
| Alpaca historical data | Batched daily price and volume history | One request; 23 tickers accepted, CTY lacked usable history and PAGP failed a volume comparison | Fast and useful first check; Yahoo filled remaining price work |
| Alpaca news | Dated company headlines | 2 requests, 50 raw records, 32 passed the screener's date/type checks; response showed limit 200 and 199 remaining | Useful in this run; those records are not all unique or verified articles |
| TradingView | Float and selected market/ratio fields | Code is called from `collectors/smcolab_extended.py`; no separate per-field request/fill report was saved | Integrated, but its actual contribution is not measured clearly; it is not yet the broad first scan |
| Finviz | Float, insider/institutional ownership, short float and short ratio backups | Package and route are present. The production report says 0 attempts and 0 fills | Not proven in production. Fixing which retained tickers reach it remains for Sol |
| SEC | Company filing facts, shares, balance sheet data, Form 4 insider activity | XBRL and filing routes exist; the latest run did not save a complete SEC request total | Used in some fields; exact request count and per-field fills need better reporting |
| FINRA | Existing OTC short-interest archive/history path | Code is present, but this does not prove coverage of listed stocks | Listed-stock coverage needs a separate check. Daily short-sale volume must stay separate from short interest |
| Finnhub and Alpha Vantage | Financial field fallbacks and company news | Financial stage recorded 13 combined requests and one accepted Analyst Recom fill from Finnhub. The run marked Finnhub and Alpha Vantage configured; FMP was not configured | Useful for at least one field; test each provider's fills separately before relying on it |
| Financial Modeling Prep | Optional financial and calendar fields | Run report says not configured | No live result to rate |

## News search and digest

The news API report's “eligible” count only means the result passed basic date and record checks. It does not mean a person verified the story or confirmed the company match.

| News source | Requests | Raw records | Eligible records | What happened |
|---|---:|---:|---:|---|
| Alpaca | 2 | 50 | 32 | 199 of 200 limit remaining in the observed response |
| Finnhub | 24 | 516 | 246 | 36 of 60 remaining in the observed response; waited about 21 seconds |
| Marketaux | 3 | 9 | 3 | 27 of 30 remaining in the observed response |
| GNews | 4 | 0 | 0 | Received HTTP 429 and stopped because of request rate |
| NewsData | 2 | 9 | 9 | Both returned HTTP 200; a response also reported `Retry-After: 868` |
| Parallel | 13 | 130 | 38 | No quota header in the saved report |
| Tavily | 13 | 112 | 0 | Returned records, but none passed the screener's checks |
| Linkup | 0 | 0 | 0 | Credentials missing in the run |
| Publisher and web page reads | 234 | Not comparable | Not comparable | 232 completed; 62 HTTP errors, one timeout and one worker error. These are page reads across sites, not 234 separate API providers |

Gemini made one request under an eight-request run limit. The final rows had 22 current-news matches; 11 received an accepted digest, 11 did not return one, and three rows had no matched news. The missing summaries were not caused by the eight-request limit being used up. ChatGPT research was off for this run.

## Keys and model providers

The GitHub workflow uses Yahoo's keyless route and passes credentials to Alpaca, Finnhub, Alpha Vantage, FMP, Gemini and news providers when those secrets exist. The run receipts are the safe way to tell whether a key was actually available and used. Secret values must never be copied into reports.

Request count is not the same as credit use. One request can return many records, and each company sets its own credit rules. The inventory shows observed request limits or response headers only when the saved run recorded them; it does not guess remaining credits.

Groq and NVIDIA are **not connected to the production screener workflow yet**. The settings on their websites do not change the GitHub screener. A key added to GitHub is not used until the workflow and screener code read that exact secret and a saved run measures the result. No Groq or NVIDIA call was made in this run.

## Field gaps from the latest 25-row file

| Field | Rows filled |
|---|---:|
| Insider Transactions | 0 of 25 |
| Institutional Transactions | 0 of 25 |
| Daily Digest | 11 of 25 |
| News Title | 22 of 25 |
| Analyst Recom | 23 of 25 |
| Shares Float | 24 of 25 |
| Insider Ownership | 24 of 25 |
| Institutional Ownership | 24 of 25 |
| Short Float | 24 of 25 |
| Short Ratio | 24 of 25 |
| Short Interest | 24 of 25 |
| Earnings Date | 24 of 25 |

These counts describe this 25-ticker sample only. They do not guarantee the same coverage on a different list.

## Reporting gaps and next owner

The main measurement gap is that not every source saves its request count, failures, retries, cache use, elapsed time and accepted field fills in one place. The Luna work adds a saved run report for this. Some routes, including TradingView and SEC, may still show “not reported” until their collectors save those details.

Sol's next batch should fix Finviz eligibility for every retained selected ticker, improve source-specific field receipts, and then decide whether TradingView should become the faster first scan. No source order, filter or API call was changed by this inventory.
