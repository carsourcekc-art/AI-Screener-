# API inventory and valid source tests
Checked October 28, 2026, America/Chicago.

8 distinct API keys cover 8 providers. They are stored under 12 secret names.
Alpha Vantage has two names for the same key. Marketaux has three names for the same key.
Alpaca also needs a separate secret. These duplicate names do not create extra allowance.
FMP, Finnhub and Tavily have no configured credentials and received zero requests.

| Provider | Published free allowance and reset | Tested result | Screener use |
| --- | --- | --- | --- |
| Alpaca | 200 requests/minute; account headers confirm200. No daily cap established. | Five of five tickers returned OHLCV/trade counts. News batch returned14 records. | Prices, volume, eligible trade counts, dated news. Define desired trading session before importing Trades. |
| NewsData | 200credits/day;30credits/15minutes. Daily reset clock unconfirmed. |10 news records; includes duplicates and unrelated stories. Header instead reports60/15min; retain conservative documented pace. | Recent news only: free48hour window and12hour delay. Cache for future weekly columns. |
| GNews |100requests/day,00:00UTC reset;10articles/request,30day archive,12hour delay. |4 dated articles. | Current and older weekly news gaps. |
| Marketaux |100requests/day;3articles/request. Daily reset clock unconfirmed. |3 dated articles after correcting date format;14 matches reported,3returned. | Financial news by ticker. Rate header30 is a separate window, not daily balance. |
| Alpha Vantage |25requests/day; exact daily reset clock unconfirmed from primary docs. |HSHP returned21 historical quarters, including EPS actual/estimate/surprise. OVERVIEW and NEWS_SENTIMENT explicitly rejected as premium. | Earnings surprise; reserve scarce calls for missing financial fields. |
| Parallel |Conditional monthly5dollar credit, up to5000 cheapest searches; eligible organization/card required. Actual account eligibility/balance unknown. |10 links after removing unsupported max_results request parameter. | Web discovery for news and published financial figures; verify original pages. |
| Linkup |Conditional eligible monthly top up to20dollars, about4000 standard raw searches if fully available. Actual eligibility/balance unknown. |Broad query returned44 links with obvious irrelevant LinkedIn results. Controlled single company query returned20links; full relevance details not retained. | Provisional search backup. Actual key was saved as LINK_UP_API_KEY and missed by workflow. |
| Gemini |Model/project specific; daily quotas reset midnight Pacific. No verified500/day allowance. |Model listing accepted. Old2.5 model rejected; provider recommended3.5-flash-lite, which returned a generation candidate from supplied text. | Summarize supplied verified headlines. No search tools used in these tests. |

Record counts are returned records, not unique qualifying headlines or filled CSV fields. News tests use a current rolling window and do not certify the older October23 historical screener.

## Allocation recommendation
Use Alpaca batches first. A500symbol first pass needs10news calls when batching50.
For two daily source runs, allocate NewsData80+80calls with40reserve, Marketaux40+40with20reserve, GNews40+40with20reserve. Subtract actual shared account use and apply rate pacing.
Allocate Alpha Vantage20earnings lookups/day with5reserve. Cache each quarter until a new release.
Keep automatic bulk Parallel/Linkup budget at zero until actual free balance/eligibility is established.
Gemini should batch supplied verified headlines within actual project limits.

## Field routing
Alpaca: OHLC, volume, Trades, price based calculations, news.
Alpha Vantage: EPS Surprise tested. Fundamentals OVERVIEW and news unavailable on this key.
Alpaca, GNews, Marketaux: tested dated news.
NewsData: latest news for caching, cannot freely backfill all four historical weeks.
Parallel/Linkup: web discovery only; no direct structured EPS Next Q, Revenue Surprise or Analyst Recom source proved.
Gemini: summaries only in this workflow.
Yahoo, SEC and TradingView were not retested in this API credential audit.

## Execution evidence
16requests:11data responses and5API error responses across three targeted audit jobs.
First job40808937515: credential inventory and capability checks.
Repair job40809132113: corrected Marketaux/Parallel calls, discovered Linkup alias, Gemini compatibility check.
Final job40809292414: Linkup controlled query and available Gemini model both returned data; workflow failed at report push due to branch advancement. Compact outcomes were recovered from logs without repeating calls. Full final title details and generated summary text remain unavailable.
Remaining provider credit balances are unknown. The local ledger only tracks some screener reservations and does not include all external usage or these audit calls.

Repairs are saved on this test branch: Marketaux dates, actual Linkup/Marketaux secret aliases and conflict retries for report saving. Main has not been merged.

## Official sources
* https://docs.alpaca.markets/us/v1.1/docs/about-market-data-api
* https://docs.alpaca.markets/us/docs/market-data-faq
* https://newsdata.io/documentation
* https://newsdata.io/documentation/api-rate-limit
* https://gnews.io/pricing
* https://www.marketaux.com/pricing
* https://www.marketaux.com/documentation
* https://www.alphavantage.co/support/
* https://parallel.ai/blog/free-tier-parallel
* https://docs.linkup.so/pages/documentation/platform/pricing
* https://ai.google.dev/gemini-api/docs/rate-limits

Machine evidence: outputs/provider-audit/combined_audit.json.
