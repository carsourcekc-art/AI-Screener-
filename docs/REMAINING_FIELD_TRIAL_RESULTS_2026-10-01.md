# Remaining field source trials — October 1, 2026

Production main remains 04408358363d2f9fcf3bdfe9d248db1f8a8c5dde. Only alpaca-data-trial was changed.

Final successful workflow: https://github.com/thedukeryan/AI-Screener-/actions/runs/36832253146
Commit tested: 561dcf476ad1c9a96bdb268298193446a281197b
Source/comparison runtime: 1.736 seconds. Artifact: remaining-field-source-trials, ID 11147249924, 1,556,797 bytes; full raw responses retained in the run for 30 days.

## New comparisons on the same predetermined 60-ticker sample

| Candidate | Close / comparable | Missing or exceptions |
|---|---:|---|
| FINRA short interest / TradingView float | 60/60 | Maximum gap 0.00744 percentage points |
| FINRA short interest / Alpaca 63-session average volume | 59/60 | OUST 2.19254 vs 2.07; 5.92% relative difference |
| TradingView EPS Next Q | 56/58 | NHP 0.873333 vs 0.65; IDT 1.03 vs 0.98; CNTN missing both; REX benchmark missing |
| TradingView quarterly EPS growth, year over year | 51/52 | GYRE -358.10% vs -5368.18%; eight source blanks |
| TradingView gross margin TTM | 56/56 | One source blank with benchmark; three both blank |
| TradingView operating margin TTM | 58/60 | HAFC 43.36 vs 27.51; PFBC 66.35 vs 38.25, both banks |
| TradingView EV/EBITDA TTM | 42/45 | ATEN, ROG, IDT differ; 15 both blank |
| TradingView five-year beta | 49/59 | Ten conflicts; one benchmark blank |
| TradingView float percentage | 50/60 | Total-share denominator recalculation produced same result; shares_outstanding column blank for all 60 |
| TradingView market cap | 56/60 | Source vs benchmark dates differ; not isolated share-class test |

Tolerances fixed before final comparison: percentage fields 0.5 percentage points; EPS estimates max $0.02/5%; beta 0.05; ratios and market cap 5% (0.005 rounding floor). FINRA provider days-to-cover passed only 4/60 at the same 5% tolerance; earlier exploratory 17/60 count used a looser 0.5 absolute tolerance. Do not mix those results.

## FINRA access

Official historical file https://cdn.finra.org/equity/otcmarket/biweekly/shrt20260915.csv downloaded without credentials. 22,595 rows including NYSE, Nasdaq NNM/SC, ARCA, BZX, AMEX and OTC; all 60 sample symbols present. Settlement September 15; publicly available by the September 29 benchmark. Calendar publication date should be captured separately before production integration.

Documented consolidatedShortInterest API also returned live data without credentials after adding Accept: application/json. OpenFIGI returned successful US mappings for all five WTTR/CRCT/LTRX/FEIM/SAIC identifiers, without a key. This establishes identifier plumbing, not a solved 13F calculation.

## Beta and news

Alpaca five-year monthly SPY regressions used 60 monthly return pairs September 2021–August 2026; incomplete September excluded. Split-only and all-adjusted variants each close on 4/5, with different exceptions. Provider benchmark/adjustment definition still needs confirmation; do not pick a different formula per ticker.

Twenty-ticker company-news query for Sep28 19:31:58 ET through Sep29 19:31:58 ET returned four distinct articles and no remaining pages. SAIC URL was a generic quote page and is unsuitable as an article reference. Three other items have article URLs; two explicit company event headlines and one MarineMax summary inside a multi-company article. No-news tickers remain blank with explicit status. Article-URL resolution not completed for every item; scheduled AI summarization is not deployed by this trial.

Claude after-hours variants were checked against saved Sept29 full SIP responses: dropping the 16:00 minute gave volume 1,349/870/0 for LTRX/FEIM/SAIC vs benchmark 92,020/28,870/129,888. Keeping T trades and excluding 6/M/9 gave 7,127/4,124/9,774. Neither was close; prior closing-auction-inclusive method remains the better preliminary match. Trade-count and four-hour/year-window alternatives had already been tested and remain bounded preliminary findings, not universally verified definitions.

## Pending

A real SEC contact identity was not configured; no new anonymous SEC requests were repeated. Live shares-by-class, Form4 insider-change formulas, beneficial-ownership reconstruction and 13F institutional-change calculations remain pending this access test. Email is an identification requirement, not an SEC signup or API key, and does not guarantee that a GitHub IP will work.

## Evidence and limits

Checked-in companion JSON preserves benchmark rows, provider field values, FINRA rows, calculation inputs/results, report and news records. Full raw HTTP response snapshots are in the GitHub run artifact. Finviz export session is Sept29; exact export timestamp was not supplied. Current TradingView retrieval Oct1 can reflect later consensus/fundamental/price updates; all values remain marked pending and not approved for production. No Finviz stock data was scraped.
