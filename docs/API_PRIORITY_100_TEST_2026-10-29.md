# API priority setup and 100 ticker test
Run: 40853138985
Branch: api-priority-100-20261029
Code: e2ac8897d2f2455c1355527c1190571ffaca6d6b
Started October29,2026. This is a fresh source collection test using100 tickers, without GPT research or model summaries. Scheduled runs stay off. Older unfinished research runs are not resumed.

## Confirmed credentials and access
Actual secret names added by the user: FMP_API, FINNHUB_API, TAVILY_API. Workflow aliases now recognize them.
Access receipt: outputs/api-priority-preflight/40851971319/access.json.
Finnhub accepted profile, financial metrics, earnings surprises, recommendation counts, insider transaction records, company news and earnings calendar.
Tavily usage endpoint reports Researcher plan,1000credit limit and0used before this test.
FMP profile accepted. Analyst estimates, grades consensus, earnings and stock news did not return parseable JSON in the access check. The main adapter records their HTTP codes and sanitized text before deciding whether to stop those endpoints.

## Source order
1. Existing discovery and bulk TradingView fields.
2. Alpaca batched SIP history for calculations; native technical calculations use those accepted price histories.
3. News: Alpaca, then Finnhub per company across all four weekly buckets. Skip smaller APIs when all relevant buckets already have dated company matches.
4. News gaps: Marketaux, GNews, NewsData. NewsData only searches names missing current news because its free archive does not cover old weekly buckets.
5. Tavily basic news searches for remaining gaps; source publication dates and publisher pages still require verification.
6. Financial gaps: Finnhub metrics, earnings surprises, weighted analyst rating, next scheduled report EPS/date. Identity and currency checks precede import. Existing values stay intact.
7. Alpha Vantage EARNINGS for unresolved surprise values. Small FMP samples on remaining difficult fields, with per-endpoint stop on access failure.
8. Parallel and Linkup bulk calls disabled until free account eligibility and available balance are established.

## Local ceilings for this100 ticker test
Finnhub news100calls, financial calls500maximum, paced at least1.15seconds apart. These are local test ceilings, not provider balances.
Alpaca news10calls. Batch history uses60symbols/request plus paging.
Marketaux25calls, GNews25, NewsData5, Tavily25basic searches.
Alpha Vantage up to15earnings calls, persistent25/day ceiling; FMP35maximum with persistent250/day ceiling. Prior or external account use can leave less.
NewsData spacing remains at least30.1seconds/call, despite a previous account header advertising60/15minutes. No quota bypass.
No new account, subscription, paid upgrade or model API purchase.

## Definitions and limitations
Finnhub financial currency is verified as USD. EPS estimate currency is separately checked when exposed.
Analyst Recom is a transparent count weighted1to5 calculation: strongBuy1,buy2,hold3,sell4,strongSell5. Different providers can have different analyst populations.
EPS Next Q uses the next scheduled report's quarterly consensus with explicit fiscal year/quarter metadata.
Trades uses the eligible trade count from the matching Alpaca SIP daily bar. It is not certified to match another site's trading session definition.
Insider and institutional transaction percentages retain their definition blockers. Raw insider sale records alone do not establish total ownership change.
API record counts, relevant news candidates and accepted screener values are separate measurements.
The test emits a CSV for all selected tickers, every field's coverage, financial gap additions, endpoint failures and raw financial API receipts.
Summaries are intentionally excluded from this collection test and remain unfilled.

## Additional services reviewed
Currents is the strongest next news candidate:250free daily requests,20results/request,30day history; each free query is limited to a7day span. It needs a new key.
Finlight is another candidate:5000requests/month,12hour delay on free plan; ticker/entity filters are not included free.
Twelve Data is a useful price/indicator backup:8credits/minute and800/day, but credit cost is per symbol and endpoint. It duplicates much of Alpaca's current job.
Massive free5calls/minute and2year history mainly duplicates price coverage.
Tiingo's50requests/hour,1000/day and500unique symbols/month are less suitable than Alpaca for this collection. Fundamentals are a separate add-on.
Marketstack100monthly calls and NewsAPI's24hour delay/development restriction are weak priorities.
SEC, Yahoo, TradingView and existing public RSS are already present. Keyless services are still paced and can reject requests. GDELT can be evaluated later for uncovered news; seen timestamps must not be used as publication dates.

## Official references
https://currentsapi.services/en/docs/
https://finlight.me/pricing
https://twelvedata.com/pricing
https://massive.com/pricing?product=stocks
https://www.tiingo.com/pricing
https://marketstack.com/pricing/
https://newsapi.org/pricing
https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
