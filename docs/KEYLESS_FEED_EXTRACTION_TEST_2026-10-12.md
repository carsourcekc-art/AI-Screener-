# Public feed and article extraction test — October 12, 2026

This is actual bounded public HTTP testing, not just a documentation review. It does not change the production screener. The exact shared news interval is October 8 at 23:54:12.944591 UTC through October 12 at 23:54:12.944591 UTC. Publication dates, not discovery or modification timestamps, determine eligibility.

## What was tested

The saved prior 30-company sample was used for local matching of broad feed titles. Six continuity companies were GRC, NGVT, JOE, VIR, STGW and UNFI; the other 24 were market-cap order statistics from the 241-row saved full validation sample. Four known original article URLs plus an intentionally stale control tested extraction. These deliberately selected examples measure extraction correctness, not 30-company news coverage.

| Source or tool | Actual outcome | Value for final screener |
|---|---|---|
| PRNewswire existing public feed | 20 current items parsed; zero 30-company matches | Keep as low-cost shared discovery. Latest page spans only about 84 minutes, not four days. Save successive feed polls in a rolling ledger. |
| GlobeNewswire current public feed | 20 current items parsed; zero sample matches | Keep alongside issuer discovery. Last old newscatcher catalog endpoint failure does not mean GlobeNewswire fails generally. |
| Exact long Google topic feed recovered from Reddit | 46 items parsed, zero sample matches | Accessible, but no incremental company coverage demonstrated. Do not substitute broad top stories for company searches. |
| SauravKanchan static feed | Hosted endpoint returned 502; one documented raw GitHub endpoint repair loaded 64 records, newest May 5, 2022 | Exclude this hosted/static dataset for current daily news. The open-source code concept can be reused, but the observed dataset is stale. |
| Newscatcher package/catalog concept | Installed package without dependencies, read its SQLite source catalog; old selected endpoints remain historical failures; the existing modern GlobeNewswire endpoint parsed correctly | Source catalog is useful as a starting inventory. Refresh endpoint registry and use maintained feedparser. Unmodified package is not a validated production dependency. |
| Official issuer and investor pages | Vir, Anixa and Keros investor pages reached through official company links; Stagwell homepage reached; no RSS links discovered in bounded inspected pages | Keep verified issuer-site map. Add issuer press-release HTML extraction when no feed exists. Missing feed discovery is not proof that the company publishes no feed. |
| Anixa issuer press-release page | Followed official investor link; obtained ten publisher links with visible dates. Newest visible release October 5, outside window | Useful primary issuer index, accurately returns no observed fresh release in this page window. Article original dates still need page verification. |
| BeautifulSoup4 | Five original pages loaded; original datePublished extracted in all five; four fresh examples and one stale control | Add lightweight canonical URL, original publication and issuer validation. Works for headline/URL mode; full-text summary extraction still requires reliable content selectors. |
| newspaper4k | Installed 0.9.6; first import missing requests. One dependency fix installed requests, second import missing tldextract; stopped | Not live tested. Do not classify as working or broken. Full dependency-resolved isolated comparison remains unfinished. |
| newspaper3k | Not installed/tested separately | Older equivalent, retain in registry but no measured added value. |
| Crawl4AI | Not installed/tested | Retain for difficult JavaScript pages if needed. Accessible HTML examples did not require a browser; no measured advantage established. |

## Actual original-article extraction results

| Company | Original publication extracted | Result |
|---|---|---|
| Vir Biotechnology | October 9, 17:22:09 UTC, JSON-LD datePublished | Fresh, company identity matched, canonical URL extracted. Investing.com paragraph selector returned only 71 characters: headline/date usable, full summary not ready. |
| Ingevity | October 9, 05:37:51.931 UTC, JSON-LD datePublished | Fresh, identity matched, canonical URL and 4,281 paragraph characters. |
| Keros Therapeutics | October 10, 05:24:33.923 UTC, JSON-LD datePublished | Fresh, identity matched, canonical URL; generic article paragraphs included 22,620 characters and may include unrelated page sections. |
| St. Joe Company | October 12, 21:00 UTC, JSON-LD datePublished | Fresh, canonical URL extracted. Initial automatic company match failed because CSV says ST JOE Co while article says St. Joe Company; offline normalized legal suffix repair resolves identity. Original rejection remains recorded. |
| Vir Stocktwits stale control | February 24, 01:58:13 UTC, JSON-LD datePublished | Correctly rejected. dateModified was March 5, 19:29:56 UTC; neither is October news. A Google discovery timestamp must not replace original publication. |

Original URL and public response metadata for all attempts are saved in the evidence file. No complete article text or credentials are committed. The example articles retain publisher provenance; commentary should not be treated automatically as a newly announced catalyst.

## Controls, mistakes and limits

The main live worker completed 18 HTTP attempts in 84.085 seconds. Two additional sequential discovery stages made seven and five attempts: **30 total public HTTP attempts**, fewer than the 55-attempt ceiling. Each request had an eight-second subprocess wall timeout, no automatic redirects, no retries, one active request at a time and at least 1.1 seconds after the preceding same-host completion. Stage limits were 420 seconds then two 150-second stages; actual combined live time was well under eight minutes. Dependency installations were isolated and finished promptly.

One initial discovery regex incorrectly selected two Stagwell stylesheet URLs containing “feed.” They parsed zero items. They are rejected, do not count as usable RSS sources, and the saved harness now excludes CSS and JavaScript URLs. A Keros navigation anchor was also rejected in the issuer-index followup. No guessed ticker-specific domain or indefinite endpoint guessing occurred.

A supplemental helper overwrote its own seven-request metadata before the followup. Those outcomes and the 34.653-second stage duration were restored from completed tool output; no per-request headers or times were invented. The original 18-request evidence remained intact, and the next five-request followup is fully recorded. This evidence limitation is explicitly saved.

The BeautifulSoup harness compiled successfully. The later legal suffix and stylesheet fixes were not used to silently rewrite the original live classifications. Four correctly dated known examples do not establish a complete daily provider combination, and zero broad-feed matches do not establish “no news” for all sample companies.

## Recommendation

Add a lightweight maintained feedparser/BeautifulSoup adapter to the planned news pipeline, with verified issuer-site discovery, original publication validation, canonical URLs, company core-name normalization and explicit missing/failed statuses. Keep existing shared wire feeds, but continuously accumulate them into the rolling four-day ledger rather than assume latest 20 entries cover four days. Prefer headlines and links until full article extraction passes content-quality checks. Google company discovery should complement this layer after original URLs can be resolved.

Keep refreshed newscatcher catalog ideas, issuer HTML indexes and lightweight extraction in the final candidate combination. Exclude the observed stale Saurav dataset and broad Google topic feed as core issuer coverage. Keep newspaper4k and Crawl4AI as unfinished optional extraction comparisons, not rejected solutions.

Evidence: `docs/evidence/keyless_feed_extraction_test_2026-10-12.json`.
Research harness: `diagnostics/feed_extraction_keyless_test.py` (18-attempt core experiment; saved evidence separately records the bounded official investor/index followups).

## Coordinator completion note

The later crawler agent actually installed and executed newspaper3k and Crawl4AI. Its report KEYLESS_CRAWLER_TOOLS_TEST_2026-10-12.md supersedes this worker's local not-tested labels: newspaper3k body extraction worked on three known pages; Crawl4AI HTTP worked on two, browser setup failed. newspaper4k remains not fully tested. Master current decisions are in KEYLESS_SOURCE_RESULTS_2026-10-12.md.
