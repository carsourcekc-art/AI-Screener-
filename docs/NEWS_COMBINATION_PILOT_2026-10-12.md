# News combination pilot — October 12, 2026

This is a read-only live pilot with 30 company search attempts completed across two bounded stages; issuer and publication verification remain partial. It does not change production collection, prompts, snapshots or schedules. No complete winning daily combination has been established.

Frozen news window: 2026-10-08T22:36:09.632599+00:00 through 2026-10-12T22:36:09.632599+00:00. Publication time must lie inside this exact four-day interval; discovery time never substitutes for publication.

## Sample and completion

Six previous continuity names plus 24 evenly spaced market-cap order statistics, sorted ascending with ticker tie break; no source-response selection.

Planned sample: GRC, NGVT, JOE, VIR, STGW, UNFI, ANIX, KROS, BCYC, CYPH, BNED, PBYI, PRTH, SCHL, EGBN, CD, HPK, PNTG, MAZE, ATEX, WS, IOSP, COLM, BFAM, PENG, OPLN, MTN, SAIC, VCTR, MUSA.

Stopped at coordinator checkpoint after 19/30 completed company checkpoints, 15 successful Google searches and 4 search failures. Remaining planned companies were not searched: ATEX, WS, IOSP, COLM, BFAM, PENG, OPLN, MTN, SAIC, VCTR, MUSA.

Main run elapsed at last saved checkpoint: 273.315 seconds; 51 logical requests. Additional six normalized-name queries, five catalog feed checks and four publisher date checks are recorded separately. Main stage had a 300-second hard budget, request worker an eight-second wall limit, no retries, incremental saves and progress every five companies. The coordinator stopped the process; saved partial evidence was preserved.

## Measured results

| Strategy | Observed result | Usable coverage meaning |
|---|---|---|
| Google exact legal company name plus stock | 61 raw items; 8 companies with plausible dated discovery after obvious exclusions | Redirect URL and original publisher date remain unverified until resolved; raw hits are not completed news. |
| Normalized company names, six continuity companies | Five searches succeeded, one timed out; Ingevity and St. Joe produced genuinely dated articles missed by strict names | Two additional companies verified manually; this was a small paired discovery test, not daily automation. |
| Existing shared wire feeds | Both feeds loaded, 40 observed items, zero matched fresh sample-company releases | Latest limited global pages are not four-day exhaustive history. |
| Existing issuer discovery | 2 companies reached feed success; zero matched eligible records | Missing verified websites, discovery failures and the global request budget limit coverage. |
| Open-source newscatcher catalog adaptation | Five selected legacy publisher feed endpoints; none returned usable feeds | Adds zero verified article coverage in this bounded test; catalog refresh or another adapter needed. |
| Combined discovery plus manual publisher URL/date resolution | Four companies with one verified article each: VIR, NGVT, KROS, JOE | All four publisher HTTP responses and datePublished metadata verified; automatic Google original URL/date completion remains zero. |

The four manually verified records are selected validation examples from the 19 attempted companies. They are not a claim that all other companies have no news, a full 30-company coverage result, or a guarantee of daily coverage. Comparing this October 12 pilot to October 9 historical coverage would mix different windows.

## Verified original articles

| Ticker | Original publication time | Publisher article |
|---|---|---|
| VIR | 2026-10-09T17:22:09.000+00:00 | https://ca.investing.com/news/stock-market-news/vir-biotechnology-stock-hits-52week-high-at-1196-usd-93CH-4873947 |
| NGVT | 2026-10-09T05:37:51.931Z | https://simplywall.st/stocks/us/materials/nyse-ngvt/ingevity/news/ingevity-ngvt-just-gave-investors-something-to-think-about |
| KROS | 2026-10-10T05:24:33.9230000Z | https://www.marketbeat.com/instant-alerts/analyst-keros-therapeutics-nasdaq-kros-raised-to-sell-at-wall-street-zen-2026-10-10/ |
| JOE | 2026-10-12T21:00:00+00:00 | https://www.businesswire.com/news/home/20261012478634/en/The-St.-Joe-Company-Provides-Preliminary-Update-on-Northwest-Florida-Properties-Post-Hurricane-Isaias |

Issuer commentary and analyst reporting are valid news; a newly announced material catalyst is not required. Investing.com identifies the VIR commentary as AI-assisted and editor-reviewed. Automated commentary must retain that provenance and must not become an invented clinical or trading claim. The JOE record is a primary company release.

## Rejections and reliability findings

- Google dated a VIR Stocktwits headline October 11, but the publisher page displayed March 5, 2026. Rejected as outside the four-day window. Publisher URL: https://stocktwits.com/news-articles/markets/equity/why-did-vir-biotechnology-stock-surge-after-hours-today/cZRvizgR4zI .
- NGVT GuruFocus holding-history page, Anixa generic stock-analysis page, stock forecasts, quotes and competitor lists do not count as dated issuer articles.
- Naked GRC discovery returned Graham Corporation quote pages. Company identity must be checked.
- Siam.in stock-signal pages were not accepted as trusted publisher news.
- Strict quoted legal names can hide brand-name articles. Normalize legal suffixes for discovery, retain issuer identity matching, and use ticker plus exchange only as a bounded fallback.
- A one-page broad feed of 40 observed items cannot replace issuer searches or establish a market-wide four-day complete news inventory.

## Newscatcher personal-use clarification

There is no personal-use prohibition identified. Normal installation failed on old feedparser use_2to3; one compatibility attempt with modern feedparser succeeded, then importing failed on missing pkg_resources. Rather than keep installing dependencies, this pilot read the package SQLite feed catalog and checked five endpoints with the bounded reader: Reuters 502, MarketWatch wall timeout, CNBC 403, GlobeNewswire catalog URL wall timeout, Yahoo catalog URL 404. The current screener GlobeNewswire endpoint did load, so an old catalog URL failure is not a provider-wide failure.

Source: https://github.com/kotartemiy/newscatcher . The author warns about reliability in production systems; that is not a commercial-use ban. The old catalog concept remains useful if refreshed and read through a maintained parser.

## Daily combination recommendation and next acceptance gate

Keep current issuer and wire feeds as primary provenance sources, add normalized company-name Google discovery conditionally, and retain Yahoo only as paced fallback. This is a recommendation for the next bounded test, not a validated winner. Before enabling Google for production, implement and measure publisher URL resolution, original-date verification, distinct URL deduplication, and trusted-publisher relevance checks. Keep the persistent four-day story ledger and check for new news on every run even when old stories remain valid.

FreeNewsAPI.io, Massive, keyed Eulerpool and Exa remain untested API candidates. They require actual account entitlement and securely configured keys. Marketaux, Finnhub, TheNewsAPI and NewsData.io were not called in this pilot. No secrets were read or printed. Connected ChatGPT tools remain possible gap fillers, but ordinary GitHub Python cannot call them directly.

Complete the same recorded 30-company sample under the same chosen live cutoff in a later bounded worker, then compare keyed adapters against correctly dated original articles. A cached snapshot membership test is reproducible; its present-day news window should never be backfilled into the immutable October 9 snapshot.

## Harness review

Research harness intended repository location: diagnostics/news_source_pilot.py. It is kept out of production workflow script push filters. Final code disables redirects so requests do not silently multiply, rechecks the stage budget after spacing, rejects naive Google dates and unsafe/oversized XML, and records newscatcher as untested by future generic harness runs. Main live evidence predates those final safeguards: its request count is logical getter calls, not redirect hop count. Side experiments had independent worker spacing and are not claimed globally spaced across overlapping experiments.

Evidence: docs/evidence/news_combination_pilot_2026-10-12.json .

## Bounded continuation: all 30 search attempts completed

The original19-company checkpoint above is preserved as a historical stage result. A separate continuation attempted all remaining11 companies under a150-second hard deadline, eight-second wall timeout, no retries, maximum15 attempts, and the same original cutoff `2026-10-12T22:36:09.632599+00:00`. It finished in 49.955 seconds with 11 successful searches and 0 failures. No publisher crawling, feed fetching or dependency installation occurred in this continuation.

Combined primary searches: **30/30 attempted, 26 searched successfully, 4 failed; 178 raw discovery items**. All continuation records retain unverified publisher URL, original publication and issuer relevance labels. The four previously manually verified companies remain the only verified article examples; automatic Google publisher URL/date completion is still zero. No production coverage percentage is inferred from raw hits.

The remaining11 used normalized company names without the stock term; the first19 used quoted legal names plus stock. This makes the combined result a complete sampling inventory of search attempts, **not a controlled same-query comparison**. A next adapter comparison should use normalized names consistently for all30. The additional paired six-name normalization experiment remains separate from the30 primary attempts.

Continuation companies: ATEX, WS, IOSP, COLM, BFAM, PENG, OPLN, MTN, SAIC, VCTR, MUSA.

Separate checkpointed evidence: `docs/evidence/news_combination_pilot_continuation_2026-10-12.json`. Original stage evidence remains unchanged.
