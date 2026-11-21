# Streamlined screener

A separate manual screener. The existing full screener and its workflows are unchanged.

## Output

One Excel workbook with exactly four tabs and matching CSV files:

| Tab | Stocks | Data |
| --- | --- | --- |
| Micro | Below $300 million | TradingView mapped fields and useful additions |
| Small | $300 million to below $2 billion | Same TradingView fields |
| Mid | $2 billion through $10 billion | Same TradingView fields |
| Finviz | Up to 500 selected from those groups | Direct Finviz screener values, 26 unique TradingView additions, Yahoo calculations and Alpaca trade count |

The broad views contain 98 configured data columns and four identification/provenance columns. The Finviz view has 180 columns including all mapped Finviz fields, source statuses, source times and up to eight dated news titles and URLs. A configured field may have no value. No digest or article summary is generated or displayed. Raw source responses may contain provider supplied digest text.

The default full universe is limited to 2,000 US Nasdaq/NYSE stocks with cap at most $10 billion, price above $2, 90 day average volume above 100,000 and positive monthly performance. Collection is paginated and ordered by ticker. If the provider reports more than the requested cap, the manifest says the universe was capped; the alphabetical cut is not a representative market sample. There is no duplicate combined universe sheet. Unknown or out of range caps are excluded by this profile rather than silently put into a fifth sheet.

## Selection

Uses the supplied stricter profile: cap $100 million to $10 billion, price above $2, average volume above 100,000, float 7.5 million to 140 million, relative volume at least 0.7, weekly performance between minus 5% and minus 1%, positive monthly performance. Sort weekly performance ascending, break ties by symbol, take at most 500. Missing required selection values exclude a candidate. No automatic relaxation or padding. If fewer than 500 qualify, save them and report the shortfall.

These are approximate TradingView filters: its 90 day average volume, 10 day relative volume, and performance windows may differ from Finviz. The Finviz fetch is a ticker list from this selection, not a second independent selection. Finviz differences do not cause silent substitution or reranking.

Finviz is fetched in batches of 20 tickers, one screener page per batch, at most 25 pages for 500 stocks. No individual Finviz quote, dilution, news or article page is requested. Selected rows never receive TradingView replacements for missing Finviz values. Raw available fields, including ones not mapped to visible columns, remain in compressed response files. Shelf registrations and offerings are not claimed to be available on this bulk screener.

## Manual use

Install `streamlined_screener/requirements.txt`. Only openpyxl is needed beyond Python 3.12's standard library.

Small live test, only when requested:

```sh
python -m streamlined_screener.run --universe-limit 100 --selection-limit 20
```

Full live collection, only when requested:

```sh
python -m streamlined_screener.run --universe-limit 2000 --selection-limit 500
```

GitHub Actions: select **Streamlined Screener** and choose the sizes. Default is a small 100/20 test. No schedule. For an explicitly requested ChatGPT launch, adding exactly one new JSON file in `streamlined_screener/requests/` with `universe_limit` and `selection_limit` starts one run on main. A build commit does not launch collection. Never create a request file during setup. Results download from that run's artifact, retained for three days. A request never resumes an earlier run automatically.

## Safety of results

Initial empty files are saved before requests. CSVs and a compressed authoritative state checkpoint are replaced atomically after each TradingView page, each 20 ticker Finviz batch and each 20 ticker Yahoo batch. At most 19 completed stocks between Yahoo checkpoints may be lost on a hard process kill. Normal termination saves the final partial state. The Excel file is built at the end, while CSV checkpoints are available earlier. GitHub always attempts to upload partial files, even when collection fails. Provider failures or zero rows are visible in status.json. Individual missing fields are NA.

Source circuits stop on 401, 403 or 429; there is no header rotation or block bypass. A first 5xx may receive one retry. Other failures are bounded. Four workers share pacing, a 1,500 request budget and a 20 minute time budget. No AI calls, GPT monitoring, paid APIs or generated digests. Existing `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` secrets are used only as request headers. Missing credentials leave trade counts unavailable. A 500 stock run can use about 1,035 source requests, primarily one Yahoo chart plus one RSS request per selected ticker; costs depend on actual coverage and delays.

## Validation status

Offline fixture tests cover source separation, cap boundaries, filtering, pagination, Finviz batches, four hour calculations, early market closes, partial bars, after hours volume, aligned SIP counts, news buckets, partial recovery and workbook layout. They do not prove current live provider access, complete coverage, data equivalence or GitHub execution. No live request or new workflow run was performed during this build.
