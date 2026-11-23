# Streamlined screener

This is a separate implementation. Preserve the legacy production collector.
The approved design uses TradingView for the broad universe, Finviz bulk
screener with the original server-side filters for selected membership and values.
Existing Alpaca credentials provide bulk delayed SIP five minute bars and daily
trade counts. Yahoo supplies a shared session context, RSS titles and bounded
price fallback. Do not apply TradingView performance/volume filters to reproduce
Finviz membership. Keep the broad TV universe limited only by country, exchanges,
stock type and market cap. Recover TV extras for missing Finviz selected symbols.
Do not replace Finviz values with TradingView equivalents in the selected tab.
No digest, generated summaries, article bodies, paid services or schedules.
Missing data must not block independent sources. Save partial outputs and raw
provider responses without credentials. Never claim offline tests prove live
provider availability. A build authorizes offline validation only. Starting
a live test or full run requires an explicit run request. Do not monitor
GitHub repeatedly after launching; deliver the run link.

Default launches are full 2000/500 collections. Smaller samples need an explicit
request. A 500 maximum does not authorize filter relaxation when fewer qualify.
Keep unresolved equivalence visible for SIP trade counts, rolling four hour
performance and closing-boundary treatment in extended volume. Never label
these as exact Finviz matches merely because values are populated. Preserve
all original raw snapshots and legacy collectors. Code revisions alone never
authorize a fresh collection.
