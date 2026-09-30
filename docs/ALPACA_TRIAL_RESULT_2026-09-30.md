# Alpaca access and three-ticker trial — 2026-09-30

Run: https://github.com/thedukeryan/AI-Screener-/actions/runs/36791482411

Evidence: https://github.com/thedukeryan/AI-Screener-/actions/runs/36791482411/artifacts/11132112994

Both ALPACA_API_KEY and ALPACA_SECRET_KEY were present and authenticated successfully. Historical SIP data was retrieved for LTRX, FEIM and SAIC. Four offline tests passed. Market-data requests finished in approximately two seconds. The job succeeded; production main and its schedule were unchanged.

## Follow-up review of raw bars

The trial comparison.csv initially labels the final pre-16:00 minute close as Price and the sum of [09:30,16:00) minute-bar volumes as Volume. These omit closing-auction activity. Do not use those diagnostic columns as authoritative daily close or daily volume. The provider's 1Day bars in bars.json give the following comparison:

| Ticker | Alpaca daily close | Finviz price | Alpaca daily volume | Finviz volume | Volume gap |
|---|---:|---:|---:|---:|---:|
| LTRX | 7.22 | 7.22 | 1,229,762 | 1,229,716 | +0.0037% |
| FEIM | 84.15 | 84.15 | 453,075 | 453,017 | +0.0128% |
| SAIC | 128.21 | 128.21 | 413,630 | 413,477 | +0.0370% |

All three daily closes match exactly. Daily volume differs by less than 0.04%. This is a limited historical sample, not broad validation.

After-hours last prices match all three Finviz values. The trial's [16:00,20:00) minute-volume totals differ by 2.1%, 5.7% and 2.1% respectively. The 16:00 bars contain substantial closing-boundary volume, so session/auction allocation must be settled before promoting after-hours volume. Finviz export quote time is unavailable.

Four-hour and 252-bar yearly return definitions remain unverified against Finviz. Trade counts also disagree and should remain explicitly labeled Alpaca eligible-trade counts. No trial field has been integrated into the production collector yet. No order, trading, account-management or payment endpoints were called.
