# Streamlined screener

A separate manual screener. Existing production collectors and saved runs remain unchanged.

## Four views

| View | Universe and source |
| --- | --- |
| Micro | TradingView stocks below $300 million |
| Small | TradingView stocks from $300 million to below $2 billion |
| Mid | TradingView stocks from $2 billion through $10 billion |
| Finviz | Up to 500 stocks returned by the supplied Finviz screener filters, with direct Finviz values and 26 useful TradingView additions |

One workbook has exactly these four sheets. Four matching CSVs are also saved. There is no duplicate combined universe sheet. The broad views retain 98 configured data fields plus source identity, capture time and an inclusion marker. Fields may be missing for individual stocks.

## Broad discovery

TradingView filters only country United States, Nasdaq/NYSE, stock security type and market cap up to $10 billion. No price, volume, relative volume or performance restrictions are applied during broad discovery. The configured discovery limit is 2,000 stocks, ordered by ticker. The manifest reports the provider total and any truncation. This alphabetical limit is not a representative market sample.

Finviz matches absent from this first discovery are requested from TradingView in batches of up to 100 symbols. Returned supplementary stocks with market caps in the three groups are included in those views and marked `Finviz screened supplement`. This can increase the total beyond the discovery limit. TradingView's original country is retained if its classification disagrees with Finviz's US classification. A missing TradingView result never deletes a valid Finviz row; its extras stay NA and its coverage status is explicit.

## Finviz selection

The exact supplied filter string is preserved in config.json and sent directly as `f=` to the Finviz screener. Finviz determines ticker membership, order and values. The program does not reinterpret performance units or apply TradingView thresholds. The incorrect local weekly maximum of minus 1 percent has been removed.

The request includes `ft=3`, weekly performance ordering and the configured columns, with normal screener pagination starting at `r=1`, then 21, 41 and so on. It stops at the available matches or 500 selected stocks. Matching fields and useful Finviz additions come from the same returned pages. No second per ticker enrichment pass, quote pages or article pages are requested. At 20 rows per page, 270 matches need 14 pages and 500 need 25.

A screen with fewer than 500 matches saves all available matches and reports the shortfall. It never relaxes filters or pads the list automatically. Direct Finviz data is not replaced by similar TradingView values. Original Finviz fields and raw source responses are preserved.

## Remaining market data

One Yahoo SPY chart supplies actual US session dates and regular session boundaries, including early closes. Existing Alpaca credentials then request historical SIP five minute bars for selected stocks in batches of 100, with full pagination and a cutoff at least 16 minutes old. These bars supply a defined regular session four hour return and extended prices/volume. One bulk collection supports these measures instead of one Yahoo chart call for every selected stock.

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

The defaults are 2,000 discovery stocks and up to 500 Finviz matches. Smaller samples require explicit sizes, for example `--universe-limit 100 --selection-limit 20`.

GitHub Actions **Streamlined Screener** also defaults to 2000/500. No schedules are enabled. On an explicit run request, exactly one new JSON file under `streamlined_screener/requests/` can launch the run with `universe_limit` and `selection_limit`. A code update does not launch a collection. Never auto resume an earlier run.

The workflow always attempts to upload complete or partial results. Artifacts are retained for three days. Download snapshots that need longer retention. Credentials are the existing `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` secrets, used only as HTTP headers and never written to outputs.

## Partial saves and validation

Initial files are saved before network calls. Atomic CSV and state checkpoints are written after discovery and Finviz pages, supplementary symbol batches, SIP batches and each 20 stock news/fallback batch. Raw responses are saved per request. A hard process kill can lose work since the last checkpoint; normal termination saves partial state. Excel is built at the end. CSV and state snapshots survive an Excel export failure.

Source circuits stop on 401, 403 or 429. There is no block bypass. Bounded retries, a shared 1,500 request budget, four workers and a 20 minute runtime budget remain. No ChatGPT monitoring or paid source is used.

Offline tests and saved public response regressions verify selection separation, paging, missing symbol recovery, official close arithmetic, rejection of misleading Yahoo closing records, bulk SIP plumbing and the four view output. The revised live paths still require a separately requested live run. Nonempty values do not establish Finviz equivalence. COMPLETE_WITH_GAPS remains explicit for unvalidated field definitions.
