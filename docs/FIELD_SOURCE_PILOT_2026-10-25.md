# Field source pilot: Finviz vs TradingView

Observed during the October 25 Chicago / October 26 UTC session (web pages report last close Oct 23). This is a small public-page pilot on the requested sample `GHM, NGVT, JOE, VIR, STGW`; figures are point-in-time snapshots, not historical values as of the Oct 25 news cutoff. The news cutoff remains unchanged and was not applied to these fields.

## Receipts and observed values

Finviz ticker page opens succeeded for all five and exposed Float, RSI(14), LT Debt/Equity, EPS this Y, EPS/Sales surprise, and an Earnings field. TradingView symbol pages opened for all five and exposed float shares and upcoming earnings date for four reproducibly; JOE is inconsistent across page extracts (initial find receipt shows Oct 28, 2026, but independent re-open shows an em dash). Four tickers exposed actual EPS/revenue alongside estimates. TradingView HTML did not expose numeric RSI or LT Debt/Equity or EPS growth this year. It exposed qualitative technical ratings only.

| Ticker | Finviz Float (M) | Finviz RSI(14) | Finviz LT Debt/Eq | Finviz EPS this Y | Finviz Earnings field | TradingView float (M) | TradingView next earnings | TV last revenue actual vs estimate |
|---|---:|---:|---:|---:|---|---:|---|---|
| GHM | 11.14 | 25.48 | 0.03 | 37.20% | Nov 05 BMO | 11.14 | Nov 5, 2026 | $71.34M vs $65.60M (8.75% calculated) |
| NGVT | 33.92 | 44.96 | 23.03 | 17.66% | Nov 04 AMC | 33.92 | Nov 4, 2026 | $314.10M vs $312.20M (0.61% calculated) |
| JOE | 54.82 | 54.03 | 0.48 | — | Jul 29 AMC (stale/past) | 54.82 | conflicting: Oct 28 in initial find receipt; blank on independent re-open | not surfaced |
| VIR | 134.07 | 47.83 | 0.09 | 43.95% | Nov 04 AMC | 134.07 | Nov 4, 2026 | $238.95M vs $135.88M (75.85% calculated) |
| STGW | 106.19 | 57.27 | 2.47 | 33.77% | Oct 29 BMO | 106.19 | Oct 29, 2026 | $786.31M vs $754.56M (4.21% calculated) |

`EPS this Y` is Finviz's label and should only be mapped to frozen `EPS Growth ThisYear` after confirming their definitions/period basis. Finviz's `EPS/Sales Surpr.` shows percentage pairs but not enough visible context to establish matched period, actual-vs-consensus inputs or release timing; do not import these as `Revenue Surprise%` without verification. TradingView pages state actual and estimate for a reported quarter and allow calculation for GHM/NGVT/VIR/STGW, but the source page extract did not state the fiscal period in that passage or provide an estimate timestamp; JOE lacked the matched input. These are leads, not accepted values under the frozen field rules.

## Recommendation

1. **Technical RSI and float:** Finviz is a compact single-page source with 5/5 visible RSI and float. TradingView has 5/5 float cross-checks, matching Finviz exactly, but no numeric RSI surfaced in page HTML. Prefer Finviz RSI if its source freshness is logged per fetch; technical indicator should still be code-derived from timestamped bars where bar history is available.
2. **LT Debt/Equity and EPS growth this year:** Finviz surfaced LT Debt/Eq on 5/5 pages and EPS this Y on 4/5 (JOE had a dash for EPS growth), but these are unqualified vendor ratios/forward aggregates. Keep only if they are shown to match the frozen definition; otherwise derive debt/equity from filed components with the required basis and timing.
3. **Revenue Surprise%:** TradingView had inputs for 4/5, while Finviz showed a compact surprise percentage pair but with weak provenance. Treat TradingView as the best public-page lead, not yet approved for import. Require actual and pre-release consensus for the same reported fiscal period and preserve the evidence URL/period. JOE remained missing.
4. **Upcoming earnings:** TradingView's 5 pages were current-looking and consistent with Finviz on four tickers; Finviz showed a past JOE date (Jul 29); TradingView JOE was inconsistent (Oct 28 initially, blank on independent re-open). Use issuer-confirmed announcement or a source with updated date metadata; never accept the stale Finviz calendar value.

## URLs

- Finviz: https://finviz.com/stock?t=GHM ; https://finviz.com/stock?t=NGVT ; https://finviz.com/stock?t=JOE ; https://finviz.com/stock?t=VIR ; https://finviz.com/stock?t=STGW
- TradingView: https://www.tradingview.com/symbols/NYSE-GHM/ ; https://www.tradingview.com/symbols/NYSE-NGVT/ ; https://www.tradingview.com/symbols/NYSE-JOE/ ; https://www.tradingview.com/symbols/NASDAQ-VIR/ ; https://www.tradingview.com/symbols/NASDAQ-STGW/
- Receipt IDs: Finviz opens `turn104view0`–`turn104view4`; Finviz field extracts `turn106view0`–`turn106view19`; TradingView opens `turn104view5`–`turn104view9`; independent JOE re-open `turn109view1` returned blank for the next earnings date; TradingView earnings/revenue extracts `turn107view20`–`turn107view24`, `turn108view5`–`turn108view9`.
