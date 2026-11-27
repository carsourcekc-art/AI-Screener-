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
No digest, generated summaries, paid services or schedules. The market report may extract paragraphs from the approved market briefing pages. Do not crawl unrelated news articles.
Missing data must not block independent sources. Save partial outputs and raw
provider responses without credentials. Never claim offline tests prove live
provider availability. A build authorizes offline validation only. Starting
a live test or full run requires an explicit run request. Do not monitor
GitHub repeatedly after launching; deliver the run link.

Default launches discover 3000 TradingView stocks and collect ALL Finviz matches.
There is no default Finviz ticker cap. A null/zero selection_limit or "all"
means uncapped. Positive limits are only for explicitly requested samples.
The preferred Finviz count is 500 to 1000, not a hard ceiling or permission to
relax filters. The desired broad count is roughly 2500 to 3000; supplemental
Finviz qualified TradingView rows can raise the total beyond the discovery target.
Normalize Alpaca share class symbols (HEI-A to HEI.A), map response keys back,
and isolate named rejected symbols without ending other batches. Save provider
error messages with credentials redacted; authentication/rate limits still stop
the affected provider. Do not silently change the supplied screening filters.
Keep unresolved equivalence visible for SIP trade counts, rolling four hour
performance and closing-boundary treatment in extended volume. Never label
these as exact Finviz matches merely because values are populated. Preserve
all original raw snapshots and legacy collectors. Code revisions alone never
authorize a fresh collection.
