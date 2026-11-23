# Field definitions and validation

Finviz controls selected membership using the supplied query. TradingView performs broad discovery and provides additional fields. Provider values are kept distinct.

TradingView's weekly performance uses an opening price a calendar week earlier; Finviz describes five trading days. Their month and relative volume baselines also differ. TradingView thresholds are therefore no longer used to reproduce Finviz membership.

Broad views keep the existing 98 configured data fields. Conversions use TradingView values only: cap, sales and share counts to millions where specified; average volume to thousands; SMA and high/low distances as `(TV close / level - 1) * 100`; previous close from close minus absolute change; candidate analyst scale conversion `2*x-1`. Field catalogue notes retain period and methodology cautions. TradingView last fiscal year EPS growth is never labeled Finviz EPS Growth This Year. Four hour bar change is a distinct extra, not a rolling four hour return.

## Date and session

A single Yahoo SPY response supplies real trading session metadata. No ordinary 4 pm close is invented when metadata is unavailable. SIP requests use a cutoff at least 16 minutes old. Calculations discard incomplete candles and retain actual source/cutoff times. A date without a verified session leaves the corresponding calculation unavailable. The session context is saved in status.json.

## Five non-Finviz measures

| Measure | Definition and remaining limitation |
| --- | --- |
| Performance (4 Hours) | Regular session rolling four hours using completed SIP five minute closes. Baseline must be at or before the exact target and no more than five minutes stale. At completed regular close use the same date's Finviz Price endpoint. This does not establish equivalence to Finviz's unresolved four hour formula. |
| After Hours Close | Last positive volume SIP five minute bar after the closing boundary, through 8 pm New York time and the delayed cutoff. A lone boundary candle is unverified and stays NA. The value is a provider bar close, not a claim of identical eligible trades to Finviz. |
| After Hours Change | Extended price divided by the same date's official regular close, minus one, times 100. It does not use the final 15:55 interval price. |
| After Hours Volume | Sum of reported SIP five minute volumes in the extended window when later extended bars exist. Source defined, includes the closing boundary bar, and explicitly marked `SIP_WINDOW_SUM_CLOSE_BOUNDARY_NOT_FINVIZ_VALIDATED`. Closing auction classification and exact Finviz equivalence need a live comparison. Missing data or boundary-only data stays NA. |
| Trades | Alpaca SIP daily bar `n` on the aligned completed date. Marked `SIP_DAILY_COUNT_NOT_FINVIZ_VALIDATED`; this is not a proven equivalent of Finviz trade count. No scaling factor. The conservative completion cutoff is 8:16 pm New York time. |

Yahoo fallback rejects non-grid terminal quote updates and zero volume closing quotes as evidence of actual extended trading. It leaves after hours volume NA because saved data concentrated positive volume at the close. Official regular close metadata or the same date's Finviz close is used where available. A fallback price is not used to fabricate missing volume.

## Proven evidence

The November 21 run returned 649 broad stocks and 155 selected stocks. The attached Finviz export held 270 stocks with 107 overlapping. Copied Finviz numeric values matched at displayed rounding in 6,113 of 6,114 comparable cells. The sole difference was NWN Insider Transactions. Missing numeric values on the shared stocks were blank in both files.

The prior selected list incorrectly imposed a weekly ceiling of minus 1 percent. Removing it from the saved TradingView selection would give 280, not the 270 Finviz matches, proving that removing this bug alone does not eliminate calculation differences. Current selection instead asks Finviz to apply the original query.

ALGT official close was 91.21, while Yahoo's final regular interval close was 91.39. For the saved extended price 91.04, the official close yields minus 0.19 percent and matches the CSV. Changing only this denominator improved historical shared-stock matches from 17/107 to 91/107. It does not fix the remaining extended price discrepancies.

Yahoo returned irregular terminal records such as ACEL 16:01:24 and repeated closing prices with zero volume. In every one of 38 positive Yahoo extended volume cases among shared stocks, all positive volume occurred at 16:00; later volume was zero. These records are no longer treated as verified extended totals.

## Next live verification

Verify the original Finviz query returns the expected list at the same capture time. Check 21 previously absent symbols through the new TradingView supplement path. Compare SIP endpoints, extended prices/volume, rolling window and count definitions against a same-time Finviz export. Validate venue/session/condition treatment before claiming exact trade count or closing auction parity. Historical data and offline fixtures do not prove new live field coverage.

Primary documentation consulted:

* https://finviz.com/help/screener
* https://www.tradingview.com/support/solutions/43000636536-how-is-performance-calculated-in-the-screener/
* https://www.tradingview.com/support/solutions/43000635874-how-do-we-calculate-relative-volume-and-relative-volume-at-time/
* https://docs.alpaca.markets/us/reference/stockbars
* https://docs.alpaca.markets/us/docs/market-data-faq
