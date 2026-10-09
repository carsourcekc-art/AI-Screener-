# Batch 17: bounded public news source recovery

`collectors/news_sources.py` adds deterministic RSS/Atom retrieval without API keys,
paid data, AI calls, ticker-specific mappings, or implicit retries. Existing Yahoo
news remains a useful first source; these are independent public fallback sources.

## Stage budget and integration

Construct one `SharedNewsFeeds(issuer_request_budget=30)` before the worker pool.
Pass that same object to all ticker workers and the selected-name retry stage.
The object caches successful and failed requests; another 402 symbols do not cause
another 804 public feed requests. Shared feeds make two requests in total. Issuer
fallback makes at most four requests for an issuer and at most 30 across the
stage. Set its budget to zero to disable issuer requests. A successful RSS feed
with no matching headline is an observed empty source window, not a claim that
no issuer news exists anywhere.

Use `source.items_for(symbol, company_name)` for shared feeds. For a company with
missing dated headlines, use `source.issuer_items_for(symbol, company_name,
verified_company_website)` using the website already returned by Yahoo's existing
fundamentals request; do not introduce another Yahoo request just to get the URL.
The result contains `.items`, `.successes`, and `.failures`. Records in `.items`
are compatible with `parse_news_items` (title, canonicalUrl, timezone-aware pubDate).
Extend the combined raw records once, record each success/failure method in
`NewsAttempts`, and keep existing lookback/future-date/deduplication checks.
Do not count disabled/budget-exhausted issuer discovery as an attempted failure.

Issuer discovery follows advertised investor pages and RSS/Atom links,
prioritizing unvisited IR destinations over corporate blog feeds. It also checks the generic Nasdaq IR platform path `/rss/news-releases.xml`
on verified `ir.`, `investor.`, and `investors.` hosts. This is one platform path
for any issuer, not a ticker-to-domain lookup. Only an actual XML feed qualifies.
Feed matching requires the complete normalized issuer name or an explicit ticker
in parentheses/exchange-qualified ticker. Naked ticker words, peer provider tags,
invalid publisher URLs, aggregator redirect URLs, and timezone-naive timestamps
cannot populate fields. Atom edit times do not substitute for publication times.

## Live evidence and practical coverage

Evidence is saved in `docs/news_sources_live_2026-10-09.json` with collection times,
request outcomes, actual canonical links, titles, and timezone-bearing timestamps.
The current uploaded benchmark has 402 rows. The two shared feeds returned 40
newest records (20 each), all dated and linked, and matched zero benchmark issuers
at the observed morning window. Their small global windows are insufficient to
resolve issuer gaps alone; shared feeds do not establish exhaustive coverage.

Issuer discovery was separately tested with verified issuer IR websites, without
production ticker mappings. Both corporate main websites also recovered the same
headlines using four HTTP 200 requests each: JOE main site -> advertised IR site
-> RSS landing -> feed; DSGR main site -> corporate investor landing -> advertised
IR host -> generic IR feed. Discovery skips self-links and prefers the actual IR
site over a corporate WordPress blog feed. See the evidence file for exact requests. DSGR's primary release is the senior notes offering increase from $700
million to $800 million, published October 7 at 15:30 -0400 (19:30 UTC). JOE's
October 6 custom homesite launch was published at 16:05 -0400 (20:05 UTC).

Yahoo's generic ticker RSS endpoint was also probed for JOE, DSGR, and FTK. All
three returned HTTP 429. It was not added as another production fallback.
Plugin research cannot run inside the unattended GitHub collector and is not a
production source replacement.

## Validation

`python -m pytest tests/test_news_sources.py` passes 29 tests. Coverage includes
thread-safe shared caching (80 concurrent lookups still make two requests), failed
source retention, strict identity, RSS/Atom dates, publisher provenance, bounded
issuer discovery, zero-budget behavior, and a generic IR fallback with an IR
self-link that must not trap discovery on the homepage.
