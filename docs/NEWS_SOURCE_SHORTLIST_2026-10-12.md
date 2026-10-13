# Current source status after actual keyless tests — October 12, 2026

The following source rows now include executed tests, not only documentation. Read [KEYLESS_SOURCE_RESULTS_2026-10-12.md](KEYLESS_SOURCE_RESULTS_2026-10-12.md) for source-by-source outcomes and all evidence. It supersedes historical follow-up language saying Open News, Google topic RSS, Crawl4AI or newspaper3k were not tested. Five agents completed bounded installs, calls and follow-through repairs. Retain original earlier probes and vendor quota research below; none of the keyed vendors received a new live account test in this phase.

Recommended next combination: maintained issuer/date verifier, verified issuer pages and current wire feeds with rolling storage; direct SEC complete-history catch-up. Optional body extraction works. Google discovery has an unresolved original-link bottleneck; repeated wrappers are not independent sources. Newscatcher personal use is allowed; its refreshed catalog concept is useful. Final automated coverage and daily reliability are still pending. Complete standalone recovery: [CONTINUATION_BACKUP_2026-10-12.txt](CONTINUATION_BACKUP_2026-10-12.txt).

# News source shortlist and continuity record — 2026-10-12

## Decision

This review broadens the earlier investigation; it does not deploy a replacement collector. Keep the current candidate-first collection policy, four-day rolling window, three headline slots, SEC history work, and headline-first/selected-summary plan. Prioritize free Google News RSS, verified issuer/wire feeds, and bounded tests of FreeNewsAPI.io and Massive news. Eulerpool is still a candidate, but its public RSS returned an empty channel in this probe. Use Exa for selected gaps if access is obtained.

API quotas below were checked against provider pages on October 12, 2026. They are advertised allowances, not measured uptime or coverage. No account, API key, paid subscription, or new scheduled job was created. Distinguish source documentation review from successful live collection.

## Small live access probe

Six companies from the earlier 241-row full validation sample: GRC, NGVT, JOE, VIR, STGW, UNFI. These are sample companies, not a new production shortlist. Probe cutoff: 2026-10-12 20:58 UTC; exact four-day lower bound: 2026-10-08 20:58 UTC.

| Source | Result | Meaning |
|---|---|---|
| Google News RSS company-name searches | HTTP200 for all six; 5/4/1/12/9/7 results, 38 total | Search access works on a small sample. These counts are discovery results, not verified articles. |
| Eulerpool public RSS | HTTP200, valid RSS channel, zero items; second format check also zero RSS items/Atom entries | The public feed did not provide usable stories in these two checks. This does not test the keyed ticker API. |
| SauravKanchan business/US JSON feed | HTTP502 | One endpoint attempt failed; no universal outage conclusion. |

Google examples demonstrate why raw counts overstate coverage:
- GRC includes a Graham Corporation quote page and a competitor list.
- JOE's only sampled result is a stock quote/history page.
- STGW includes a MediaPost story labeled October 6, although RSS says October 9. The publisher's October 6 edition confirms it is older than the window.
- NGVT's Simply Wall St article has an October 9 date and an issuer-specific headline; the original publisher URL was recovered with web search. This is a dated company commentary candidate, not a newly verified primary catalyst.
- The initial probe retained Google redirect URLs. Publisher URL resolution and full item relevance checking are pending; no 6/6 usable-news coverage claim.

Evidence: [news_source_landscape_probe_2026-10-12.json](evidence/news_source_landscape_probe_2026-10-12.json).

Publisher checks:
https://www.mediapost.com/publications/mediaposts-agency-daily/edition/2026/10/06/
https://www.mediapost.com/publications/article/418500/sable-ai-is-a-gamechanger-that-should-be-embraced.html?edition=144053
https://simplywall.st/stocks/us/materials/nyse-ngvt/ingevity/news/ingevity-ngvt-just-gave-investors-something-to-think-about

## Sources worth testing

| Option | Verified offer or role | Fit / next step |
|---|---|---|
| Google News RSS / pygooglenews | Actual 0.1.3 install and six paired company calls: four raw-feed successes, repeated GET, zero automatically completed original URL/date articles. | Keep one bounded Google discovery adapter; do not add unchanged wrapper. See KEYLESS_GOOGLE_LIBRARY_TEST_2026-10-12.md. |
| GNews Python library | Actual 0.8.3 install/calls: one quote result from six, four timeouts, one error; zero eligible complete articles. | Not daily-ready unchanged. This is not the gnews.io API. Browser resolution untested. https://github.com/ranahaani/GNews |
| Issuer investor-relations feeds, GlobeNewswire, PRNewswire | Already partly integrated, two shared feeds and limited issuer discovery. | Expand reuse of verified feed endpoints; primary releases remain high priority. Business Wire is a source candidate, not a newly validated feed. |
| FreeNewsAPI.io | Advertises 5,000 requests/day, 2 requests/second, no paid tiers, publication filters and original URLs via details endpoint; key required. | Strong new API pilot candidate by allowance. Small-cap coverage, publication accuracy and source quality untested. |
| Massive / Polygon stock news | Official news docs include free Stocks Basic, hourly updates, two years of news, ticker/date filters, up to 1,000 results/page and pagination. | Strong financial-news candidate. Test actual account entitlement and bulk-page coverage; do not assume a few pages cover all companies. |
| Eulerpool | Official news page advertises 100,000 free requests/month, keyed ticker news and public RSS. | Keyed ticker API still worth testing; public RSS was empty in this probe. Own-use access and headline redistribution are separately described by provider. |
| Exa | Official pricing: $10 recurring monthly credits plus onboarding bonus; Fast/Auto search $7/1,000 requests before extra content/results. News/date search documented. | Gap filler rather than 300 individual searches daily. At this rate, $10 covers about 1,428 basic searches; content or other search modes change cost. |
| TheNewsAPI.com | Free 100 requests/day, three articles/request, real-time and historical data; Basic $19/month, 2,500/day, 25 articles/request. | Free gap filler; paid option within prior $30 budget if measured coverage justifies it. Key required; no live test. |
| Currents | Own pricing currently says 250 free requests/day, recent history; paid Builder $69/month. | Possible general-news backup; below 300 one-company daily queries before pagination. Comparison blogs conflict (600/1,000); use current own pricing. |
| NewsData.io | Provider says 200 credits/day, up to ten articles/credit, 12-hour free delay. | Delayed backup, not primary fresh catalyst source. Key required; allowance does not prove 2,000 relevant stock stories. |
| NewsRank | 1,000 free credits/month; search/list calls cost two credits, article detail five. | Limited selected gaps; 500 searches/month before other calls. Entity matching may help; stock coverage untested. |

Primary references:
- https://github.com/kotartemiy/pygooglenews
- https://github.com/ranahaani/GNews
- https://freenewsapi.io/ ; https://www.freenewsapi.io/docs/
- https://massive.com/docs/rest/stocks/news
- https://eulerpool.com/news-agency
- https://exa.ai/pricing ; https://exa.ai/blog/best-free-news-apis
- https://www.thenewsapi.com/pricing ; https://www.thenewsapi.com/documentation
- https://currentsapi.services/en/product/price
- https://newsdata.io/blog/top-free-news-apis/
- https://newsrank.ai/pricing ; https://newsrank.ai/docs/getting-started

## Other user suggestions retained

| Option | Review status and decision |
|---|---|
| Open-source newscatcher | Personal use allowed. Read 4,505-entry source catalog; old endpoints/package path unreliable; refreshed current Globe endpoint parsed. | Use refreshed registry ideas and maintained parser, not unchanged dependency. See KEYLESS_FEED_EXTRACTION_TEST_2026-10-12.md. https://github.com/kotartemiy/newscatcher |
| Commercial NewsCatcher / free-docs.newscatcherapi.com | Old free documentation host failed to load. Current docs describe sales/trial access for News API, and initial free credits for web search. No verified permanently free quota adequate for this project. https://www.newscatcherapi.com/docs/home ; https://www.newscatcherapi.com/pricing |
| Crawl4AI | Actual 0.9.4 install/API test: HTTP strategy worked on two original pages after normal runtime proxy configuration. Browser call attempted; bounded Chromium installation failed corrupt downloads. | Optional HTTP extractor; browser not validated here. See KEYLESS_CRAWLER_TOOLS_TEST_2026-10-12.md. https://github.com/unclecode/crawl4ai |
| BeautifulSoup | Actual five original publisher page tests recovered original publication dates, four fresh/one stale. Generic identity normalization checked offline. | Add lightweight original-date/canonical/issuer verifier; not an independent news provider. https://www.crummy.com/software/BeautifulSoup/bs4/doc/ |
| newspaper3k | Actual 0.2.8 downloads/parses: three of three pages with readable body; built-in date absent all three. | Optional body fallback with independent date gate. See KEYLESS_CRAWLER_TOOLS_TEST_2026-10-12.md. https://github.com/codelucas/newspaper |
| free-news-api/news-crawlers | Comparison of news-please, fundus, news-crawler, news-crawl and newspaper4k, rather than a guaranteed live free service. https://github.com/free-news-api/news-crawlers |
| SauravKanchan/NewsAPI | Hosted endpoint 502; raw GitHub follow-through loaded 64 records newest May 5, 2022. | Exclude observed stale dataset from current news; code concept separate. https://github.com/SauravKanchan/NewsAPI |
| public-apis/public-apis | Directory of services, useful for discovery, not a single provider or a coverage guarantee. https://github.com/public-apis/public-apis |
| GNews API (gnews.io) | Official pricing/docs verified:100 requests/day, up to10 articles/request,12-hour delay and30-day archive. Free plan explicitly allows noncommercial projects, so Mike's personal-use case is not rejected for commercial restrictions. Keep as a dated-news backup candidate; no live keyed calls yet. Different service from GNews Python RSS wrapper. https://gnews.io/pricing ; https://docs.gnews.io/ |
| NewsAPI.org | Free100/day, 24-hour delay, development/testing only including restriction outside development. Preserve earlier rejection as daily production source. https://newsapi.org/pricing |
| NewsAPI.ai | Different service from NewsAPI.org. Own page offers2,000 initial searches, then paid; not recurring unlimited access. https://newsapi.ai/plans |
| InsightSentry | Pricing lists news under $15/month plan. Free news entitlement was not established; do not infer it from general free-plan marketing. https://insightsentry.com/payment |
| Sentimentick | Free dashboard, up to three ticker lookups/day; REST API listed on Developer $49/month, above prior budget. https://www.sentimentick.com/ |
| Webz.io | Current news/search product pages reviewed; recurring free access adequate for this workload not established. Retain for later rather than promise it is free. https://webz.io/products/news-search-api/ |
| oruk.ai | Current official site is a speech-understanding API, conflicting with older third-party news descriptions. No verified current news endpoint. https://oruk.ai/ |
| Headlinefeed.dev | Site title resolves to Headliners, but readable pricing/docs were unavailable. Unverified; not rejected permanently. https://headlinefeed.dev/ |
| Peixe.io | Page inaccessible in this retrieval; current product/quota not verified. https://peixe.io/ |
| Juhe first-news-api | Corrected apparent typo firat→first. Directory page loaded but did not expose usable news endpoint or quota. https://freeapis.juheapi.com/apis/first-news-api |
| lite.cnn.com | Single publisher lightweight site, not a broad ticker API; source access here unverified. Can be optional article extraction, lower priority for small caps. |
| Open News Python library | Actually installed/executed open-news-api 1.0.4. Ten searches, eight with raw results, zero automatic original URLs. Five known articles extracted; independent date gate needed because library accepts dateModified. | Optional bounded extraction only. Decoder repaired then failed on real links; exact-headline DDGS fallback three timeouts. https://github.com/alphap365/open-news ; https://pypi.org/project/open-news-api/ |
| Long Google RSS topic link | Corrected news.google.com/rss/topics link actually parsed: 46 records, zero sample-company matches. | Accessible, not core issuer coverage. Exact URL: https://news.google.com/rss/topics/CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx1YlY4U0FtVnVHZ0pWVXlnQVAB?hl=en-US&gl=US&ceid=US:en . |
| Exa / RealtyAPI comparison posts | Read both. Useful leads, not final authority for another provider's quota or plan. RealtyAPI appears to be the intended spelling of realityapi.io. https://exa.ai/blog/best-free-news-apis ; https://www.realtyapi.io/blog/free-news-apis |

## Earlier options remain in scope

Read [NEWS_AND_INSIDER_SOURCE_PILOT_2026-10-12.md](NEWS_AND_INSIDER_SOURCE_PILOT_2026-10-12.md), which records live connected-tool findings and preserves the original implementation plan.

- TipRanks: usable issuer news and SEC links, but wrong-company tags; verify each result.
- The Fly: dated headlines, but limited fresh sample coverage and no canonical article URL in selected event.
- Bigdata: bounded sample returned no articles; no universal coverage conclusion.
- Financial Datasets: connected account zero credits.
- Marketaux: financial news,100 free requests/day and three articles/request; Basic$29/month. No live account test.
- Finnhub, Alpha Vantage: keep as backups where actual key entitlement/coverage is verified. Earlier Alpha Vantage run reported request errors; do not claim upgrading a dependency solves them.
- GDELT: prior live429 instructed five-second spacing; retain as experimental discovery, not unlimited dependable access.
- Yahoo: pacing implemented, still optional news fallback; no additional Yahoo news changes here.
- SEC Form4: existing parser bug repaired; complete six-month history and amendment handling still required for strategy input. Four-day news window does not replace the six-month insider window.
- SEC8-K/exhibit releases: primary material-event news fallback; not all filings are catalysts and not all catalysts generate filings.
- Alpaca: suggested by other models; not selected in this review and no existing credentials assumed.
- Form4API, XOOMAR, Equibles, Tracefour, FilingPulse, stockdata.dev, Earnings Feed, Insidewell and OpenInsider: earlier suggested alternatives retained but current quotas/full six-month completeness not verified. Direct SEC remains the authoritative baseline.

## Next bounded implementation and acceptance checks

1. Build an isolated30–50 issuer pilot using actual filtered names, including small caps and quiet companies. Preserve production outputs and frozen prompt rules.
2. Start with paced Google RSS plus known issuer/wire endpoints. Add FreeNewsAPI.io, Massive and keyed Eulerpool adapters only with available secure keys; use Exa for gaps.
3. Measure: successfully searched companies; verified dated issuer articles; distinct publisher URLs; wrong-company/quote-page/old-date rejection; request failures and elapsed time. Report searched-with-no-news separately from blocked/not-searched.
4. Persist individual stories with issuer,ticker,title,publisher,original URL,actual publish time,discovery time and provider. Use last-four-days relative to snapshot cutoff; keep three distinct newest valid stories.
5. Continue checking for new material stories even when valid articles are cached. Never relabel refreshed quote pages or rediscovery times as new publication.
6. Fetch article text only for possible picks or needed date/source verification; brief factual summaries after collection. General feed batching is useful but needs pagination and matching; one global page is not complete coverage.
7. Keep separate SEC background catch-up to complete six months, then incrementally process new Form4 documents. Validate transaction codes and full-window completeness before publishing the existing estimate.
8. Treat the automatic ChatGPT-plugin→GitHub handoff as separate work. It is still not deployed; ordinary GitHub Python cannot directly call ChatGPT connector tools.

## Continuity

This document is the master source shortlist. Update each candidate to documentation-reviewed, live-tested, integrated, validated or rejected with dated evidence. The earlier pilot, Yahoo policy and insider repairs remain valid separate records. Future conversations should read this file and the handoff before repeating research. No new source is marked production-ready solely from a blog, stars, quota, or this small probe.

## Follow-up verification and links — October12,18:31 Chicago request

User asked whether every suggestion had been researched deeply. Accurate answer: all names were retained in the registry; many primary documentation pages were read; only selected sources received live tests. Several uncertain names/links were left unresolved rather than fully traced. This was not a completed live comparison of every listed provider.

Follow-up corrected two gaps: Open News package now identified, and the long Google RSS topic URL recovered from https://www.reddit.com/r/learnpython/comments/1k48um9/any_free_api_for_getting_news/ . GNews personal-use eligibility/100daily×10results allowance checked directly in current pricing and docs. Open News is worth a next keyless test before making vendor keys a blanket prerequisite for further news work. No API account/key was created and no Open News live test is claimed.

Headlinefeed's site title resolves but its readable docs/plan still not verified; Peixe remains unidentified as a news service; Oruk's current speech site conflicts with older news descriptions. These are unresolved findings, not proof the user's intended links/products are unusable. Corrected spelling RealtyAPI (rather than realityapi) and Juhe first-news-api (rather than firat) were already reviewed.

Primary links for API accounts: https://freenewsapi.io/ ; https://massive.com/ ; https://gnews.io/ ; https://newsdata.io/ ; https://www.thenewsapi.com/ ; https://newsrank.ai/developers ; https://eulerpool.com/news-agency ; https://exa.ai/ ; https://www.marketaux.com/ ; https://newsapi.org/ ; https://newsapi.ai/ ; https://www.newscatcherapi.com/ ; https://webz.io/ ; https://insightsentry.com/ ; https://www.sentimentick.com/ . Account sites alone do not establish a successful live source test.
