# Streamlined screener

This is a separate implementation. Preserve the legacy production collector.
The approved design uses TradingView for the broad universe, Finviz bulk
screener for selected rows, Yahoo for intraday calculations and RSS titles,
and existing Alpaca credentials for aligned completed SIP daily trade counts.
Do not replace Finviz values with TradingView equivalents in the selected tab.
No digest, generated summaries, article bodies, paid services or schedules.
Missing data must not block independent sources. Save partial outputs and raw
provider responses without credentials. Never claim offline tests prove live
provider availability. A build authorizes offline validation only. Starting
a live test or full run requires an explicit run request. Do not monitor
GitHub repeatedly after launching; deliver the run link.
