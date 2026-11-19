# Lean screener rules

This is a separate screener. Do not import or execute the legacy collector.
Use Finviz first, Yahoo second, TradingView third. Scraping and unofficial
interfaces only. No paid service, credential, AI agent, digest or summary.
Collect titles, URLs and original publication dates only. Do not fetch articles.
Missing or restricted fields remain NA and cannot abort independent collection.
Never label unattempted work as no result. Never infer that a shelf means cash
was received, or that an offering was completed from its registration alone.
Preserve real source times, provider attribution and immutable run snapshots.
Keep schedules off. A build request authorizes offline checks and bounded page
inspection, not a new full run. On a future explicit run request, create one
unique JSON file under lean_screener/requests and return the Actions link.
Do not poll, supervise or research gaps in ChatGPT after launching.
