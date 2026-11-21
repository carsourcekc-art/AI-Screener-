# Source definitions and differences

## TradingView and Finviz

Matching labels do not prove identical calculations or data suppliers. Earlier samples were captured about seven hours apart, so their differences cannot establish the cause. This build retains capture times and raw responses. A compressed comparison file records same run numeric pairs without adding duplicate TradingView columns to the selected tab.

| Group | Treatment |
| --- | --- |
| SMA and high/low distance | TradingView returns price levels. Broad views calculate `(TradingView close / level - 1) * 100` to express percentage distance. They never use a Finviz price in this calculation. |
| Market cap, sales, float | Broad mapped columns convert dollars or shares to millions to resemble the reference Finviz CSV units. |
| Average volume | Broad mapped Average Volume converts shares to thousands. TradingView's native average and explicit 10, 30, 90 day averages are separate measures. Selection uses 90 days. |
| Analyst recommendation | Candidate scale conversion `2 * TradingView value - 1` from 1 to 3 to 1 to 5, bounded to valid inputs. Provider coverage and methodology may differ. |
| Previous close | Calculated as TradingView close minus its absolute change. |
| Performance windows and beta | Stored with provider definitions. TradingView beta is five year. Finviz period, return horizon, adjustment and quote cutoff may differ; no exact equivalence is asserted. |
| EPS growth this year | Last reported fiscal year growth is not the same as this year analyst forecast growth. The broad field is explicitly named EPS Growth Last Fiscal Year. Only direct Finviz values fill EPS Growth This Year on the selected tab. |
| Four hour bar | TradingView `change\|240` is a four hour bar change, not a rolling four hour return. It is named 4 Hour Bar Change. The selected rolling measure uses Yahoo below. |
| Sector and industry | Provider classifications differ; use TradingView classifications in broad tabs and direct Finviz classifications in the selected tab. |
| Financial ratios, growth and estimates | Reported quarter, fiscal year, TTM, share class and estimate period can differ. Fiscal reporting period fields are retained as useful extras. Weighted diluted shares are not a verified dilution event. |
| Price, volume and extended sessions | Capture times, exchange feeds, delays and session scope may differ. Available data does not establish a shared underlying supplier. |
| 50 day highs/lows, ownership, shorts | No validated direct TradingView matches were found in the prior catalogue review. They are not fabricated in broad tabs; mapped Finviz fields remain in the selected tab. |

The configured TradingView field catalogue includes raw field identifiers, transformations and cautions. Configured fields and populated fields are different counts. Currency amount extras use the provider's native units unless a conversion is specified. Foreign reporting currencies may differ from US quote currency; raw responses remain available for review. No cross currency arithmetic is performed.

## Five selected universe fields

* Performance (4 Hours): Yahoo five minute closes during the latest source identified regular session. A bar closes five minutes after its start timestamp. Endpoint is the last completed close at capture. Baseline is the last positive close at or before endpoint minus four hours, at most five minutes stale. Short sessions and insufficient history return NA. No overnight baseline is substituted.
* After Hours Close: Last completed Yahoo five minute close from regular session end through 8 pm New York time, for the same session date. Before after hours begins, this remains NA.
* After Hours Change: That close versus the regular closing bar. A missing regular closing bar returns NA for the change.
* After Hours Volume: Sum completed extended session volume bars, including the bar starting at regular close. Missing volume or an all zero series remains unverified and returns NA. Values during after hours are session to capture, not a prediction of the final session volume.
* Trades: Alpaca SIP daily bar field `n`, never volume or IEX. It must match the Yahoo price session date. This build conservatively waits until 8:16 pm New York time for the provider reported daily count, with at least 16 minutes delay. It does not assume a daily bar excludes extended sessions. During the current session or when date alignment/access cannot be verified, it remains NA. No previous day's count is silently substituted.

Yahoo regular session boundaries come from returned trading period metadata, including early closes. If absent, calculations are unavailable. Request range is five days, so latest source session may be older on holidays; its actual date remains visible. Yahoo source times and Alpaca session dates accompany the values.

## News

Finviz's bulk screener provides its current headline, URL and source time as supplied. One Yahoo RSS request per selected ticker can provide titles, URLs and publication dates for up to two stories in each of four trailing weekly buckets. No article bodies or digests are fetched separately. RSS may not include older stories even if they exist. Empty buckets mean no qualifying dated items were returned by this feed, not that the company had no news. RSS publication timestamps are provider supplied; original publisher timestamps are not independently verified. Undated Finviz headlines are not assigned to a weekly bucket.

## Remaining validation

Live provider access, GitHub artifact storage availability, free Alpaca SIP entitlement and broad field coverage need a separately requested live test. This build does not establish Finviz's exact 1,000 ticker limit or reset period. At most 500 selected stocks are sent to Finviz; no assumption about avoiding a block is made.
