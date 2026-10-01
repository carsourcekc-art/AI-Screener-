# Public source trial — September 30, 2026

Five tickers: WTTR, CRCT, LTRX, FEIM, SAIC. User-supplied September 29 Finviz export used only as benchmark. Current data retrieved September 30 at 8:28 PM America/Chicago. Finviz quote timestamp and each benchmark fiscal period are not explicit, so these are preliminary numerical comparisons rather than universal equivalence proof.

GitHub run: https://github.com/thedukeryan/AI-Screener-/actions/runs/36801258750

The read-only workflow succeeded in 11 seconds; source requests took 0.101 seconds. Syntax and six comparison checks passed locally. No keys or values from secrets were logged. No Finviz requests were made.

| Field | Result on five tickers |
|---|---|
| Shares Float | 5/5 match at displayed precision; maximum difference 0.002822 million shares, about 2,822 shares |
| Revenue Surprise | 5/5 match at displayed precision; maximum difference 0.004407 percentage points |
| EPS Surprise | 4/5 match at displayed precision; WTTR 78.1767% vs 78.15%, gap 0.026734 percentage points |
| EPS Growth This Year | Offline calculation using retrieved annual EPS inputs matches 5/5 at displayed precision |
| Float % | Different for all five: absolute gaps 0.1081–2.5018 percentage points; retain conflict flag |

## Annual EPS calculation

Use `100 * (earnings_per_share_forecast_next_fy - earnings_per_share_fy) / abs(earnings_per_share_fy)`. A zero or missing baseline must produce missing, not infinity. The vendor `earnings_per_share_fy` basis differs materially from GAAP `earnings_per_share_diluted_fy`; substituting GAAP fails to reproduce these benchmark growth values. The five actual/forecast pairs and fiscal labels are preserved in the evidence. Calendar-year versus fiscal-year labels still need verification before a canonical production mapping. These EPS inputs are current snapshots, not historical consensus available before every backtest cutoff.

## Float discrepancy

Float-share counts agree while percentages use different outstanding-share denominators. TradingView denominators in millions: WTTR 128.943, CRCT 54.6621, LTRX 46.8794, FEIM 11.2733, SAIC 41.8976. Finviz percentages imply approximately 127.0751, 54.5903, 46.5848, 10.9611, 41.9993 respectively. Cause could involve date, dilution, or share-count basis; no provider is declared wrong. Class A shares must not silently replace all-class shares. This trial does not establish a complete share-class map.

## Sources unavailable for live test

Massive: neither MASSIVE_API_KEY nor POLYGON_API_KEY available in the runner.
Form4API: neither FORM4API_API_KEY nor FORM4_API_KEY available in the runner.
EdgarTools: no EDGAR_IDENTITY contact identity available; package/access test skipped. SEC requires no API key, but request identity should include a real name/contact email. Do not invent an email or reuse a GitHub noreply address.

Insider Transactions and trade-count equivalence remain unresolved. Form 4 buys/sells are separate from Finviz's aggregate ownership-change percentage.

Only diagnostic files were committed on alpaca-data-trial; production main is unchanged at 04408358363d2f9fcf3bdfe9d248db1f8a8c5dde.
