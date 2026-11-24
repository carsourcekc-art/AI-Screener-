# Streamlined screener

A separate manual screener. Existing production collectors and saved runs remain unchanged.

## Workbook tabs

The workbook has five sheets: Micro, Small, Mid, Finviz and Market Report. Matching CSV files are saved for each data sheet. The Market Report records Finviz sector performance for daily, weekly and monthly periods, plus up to ten current US and global headlines from BBC RSS feeds. Each row includes its source, link, observation time and collection status. Failed feeds are shown as unavailable and do not stop stock collection. These sources are fetched once early in the run to protect them from the stock news request budget. A live run is still required to confirm current provider access.

## Four stock views

| View | Universe and source |
| --- | --- |
| Micro | TradingView stocks below $300 million |
| Small | TradingView stocks from $300 million to below $2 billion |
| Mid | TradingView stocks from $2 billion through $10 billion |
| Finviz | All stocks returned by the supplied Finviz screener filters, with direct Finviz values and 26 useful TradingView additions |

The four stock tabs have matching CSVs. There is no duplicate combined universe sheet. The broad views retain 98 configured data fields plus source identity, capture time and an inclusion marker. Fields may be missing for individual stocks.

## Broad discovery

TradingView filters only country United States, Nasdaq/NYSE, stock security type and market cap up to $10 billion. No price, volume, relative volume or performance restrictions are applied during broad discovery. The default discovery target is 3,000 stocks, ordered by ticker, reflecting the preferred broad size of about 2,500 to 3,000. The manifest reports the provider total and any truncation. This alphabetical limit is not a representative market sample.

Finviz matches absent from this first discovery are requested from TradingView in batches of up to 100 symbols. Returned supplementary stocks with market caps in the three groups are included in those views and marked `Finviz screened supplement`. This can increase the total beyond the discovery limit. TradingView's original country is retained if its classification disagrees with Finviz's US classification. A missing TradingView result never deletes a valid Finviz row; its extras stay NA and its coverage status is explicit.

## Finviz selection

The exact supplied filter string is preserved in config.json and sent directly as `f=` to the Finviz screener. Finviz determines ticker membership, order and values. The program does not reinterpret performance units or apply TradingView thresholds. The incorrect local weekly maximum of minus 1 percent has been removed.

The request includes `ft=3`, weekly performance ordering and the configured columns, with normal screener pagination starting at `r=1`, then 21, 41 and so on. By default it continues through all available matches, including past 500 or 1,000. Matching fields and useful Finviz additions come from the same returned pages. No second per ticker enrichment pass, quote pages or article pages are requested. At 20 rows per page, 500 matches need 25 pages and 1,000 need 50.

The preferred selected size is 500 to 1,000, not a result cap. A screen with fewer matches saves what qualifies; a screen with more saves all of them. Filters are not automatically loosened or rows padded to force a count. Direct Finviz data is not replaced by similar TradingView values. Original Finviz fields and raw source responses are preserved.

## Remaining market data

One Yahoo SPY chart supplies actual US session dates and regular session boundaries, including early closes. Existing Alpaca credentials then request historical SIP five minute bars for selected stocks in batches of 100, with full pagination and a cutoff at least 16 minutes old. These bars supply a defined regular session four hour return and extended prices/volume. One bulk collection supports these measures instead of one Yahoo chart call for every selected stock.

Alpaca share class names are translated at the request boundary: Finviz HEI-A becomes HEI.A. Returned records map back to the original ticker. If Alpaca names an invalid symbol in a 400 response, that symbol is recorded and removed, pagination restarts cleanly for the remaining batch, and other stocks continue. Symbol rejections do not open the provider circuit. Other batch errors affect that batch; later batches continue unless a provider stop or shared budget has been reached. HTTP status and provider message are saved with credentials redacted.

After hours change uses the same date's official regular close from the Finviz Price field, not the final 15:55 interval close. Session and quote dates remain visible. SIP volume is identified as a source defined window sum; treatment of trades in the closing boundary bar has not been validated against Finviz. A lone closing boundary bar cannot prove extended trading, so its after hours values remain NA.

Alpaca daily SIP bar `n` remains the provider's daily trade count for an aligned completed date. Its trade counting rules are not verified as identical to Finviz. The rolling four hour calculation is also explicitly identified as not validated against Finviz's intraday measure. Values are never multiplied or relabeled to force agreement.

If SIP bars are unavailable, Yahoo remains a bounded fallback. The fallback now rejects irregular quote update timestamps, ignores zero volume closing quotes as evidence of extended trading, uses an official close when available, and leaves Yahoo after hours volume NA because saved responses proved it unreliable. Missing data never blocks independent sources.

News uses Finviz's headline and one Yahoo RSS query per selected stock, storing up to two dated stories per weekly bucket for four weeks. No articles, AI research or generated summaries are requested. No digest is displayed; raw provider responses may contain provider supplied text.

## Running

Install `streamlined_screener/requirements.txt`. Python 3.12 and openpyxl are sufficient.

Default full run, only when requested:

```sh
python -m streamlined_screener.run
```

The defaults are 3,000 discovery stocks and all Finviz matches. `--selection-limit all`, `--selection-limit 0` and a null JSON limit mean no ticker cap. Positive selection limits apply only to explicitly requested smaller samples, for example `--universe-limit 100 --selection-limit 20`.

GitHub Actions **Streamlined Screener** also defaults to 3000/all. No schedules are enabled. On an explicit run request, exactly one new JSON file under `streamlined_screener/requests/` can launch the run with `universe_limit: 3000` and `selection_limit: null` or `"all"`. A code update does not launch a collection. Never auto resume an earlier run.

The workflow always attempts to upload complete or partial results. Artifacts are retained for three days. Download snapshots that need longer retention. Credentials are the existing `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` secrets, used only as HTTP headers and never written to outputs.

## Partial saves and validation

Initial files are saved before network calls. Atomic CSV and state checkpoints are written after discovery and Finviz pages, supplementary symbol batches, SIP batches and each 20 stock news/fallback batch. Raw responses are saved per request. A hard process kill can lose work since the last checkpoint; normal termination saves partial state. Excel is built at the end. CSV and state snapshots survive an Excel export failure.

Source circuits stop on 401, 403 or 429. There is no block bypass. Bounded retries, a shared 1,500 request budget, four workers and a 20 minute runtime budget remain. These protect the run and can leave optional enrichment incomplete; they are not a hidden Finviz row cap. All Finviz collection happens before optional per stock work, and partial results remain explicit. No ChatGPT monitoring or paid source is used.

Offline tests and saved public response regressions verify selection separation, paging, missing symbol recovery, official close arithmetic, rejection of misleading Yahoo closing records, bulk SIP plumbing and the four view output. The revised live paths still require a separately requested live run. Nonempty values do not establish Finviz equivalence. COMPLETE_WITH_GAPS remains explicit for unvalidated field definitions.
