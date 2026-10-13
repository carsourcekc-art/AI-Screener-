# Open News live keyless test — October 12, 2026

Research-only test of https://github.com/alphap365/open-news and PyPI `open-news-api==1.0.4`. Installation and public functions were actually exercised, not only documentation-reviewed. No API key, account, paid service, proxy rotation, JavaScript/browser rendering, production change, historical snapshot change or recurring automation was used.

## Decision

**Keep its article extraction capability as a useful optional component. Do not enable the complete library as a trusted daily news source yet.** It successfully read four distinct publisher articles and their original publication dates. Its stock discovery uses the same Google News RSS source as the other wrappers, so installing several wrappers does not create several independent news providers. The default automatic Google link decoder is currently unavailable with the clean dependency installation. A bounded compatibility attempt exposed another dependency incompatibility. No additional fixes were pursued in this experiment.

The DuckDuckGo engine is an exploratory backup, not a validated winner: most hits were wrong-company, quote/forecast pages, stale or had relative dates translated into apparently precise times. One operation reached the enforced eight-second wall deadline. These results should not be counted as completed stock-news coverage.

## Fixed sample and window

Window: `2026-10-08T23:54:12.944591+00:00` through `2026-10-12T23:54:12.944591+00:00`. Ten actual companies from the prior 241-row filtered file: GRC, NGVT, JOE, VIR, STGW, UNFI, ANIX, BCYC, BNED, CYPH. Exact normalized company-name Google queries used `query_mode='exact_phrase'`; local original-date verification was required, because Google calendar-day search is not an exact 96-hour filter.

Controls were the four previously independently verified VIR, NGVT, KROS and JOE articles, plus one known stale VIR Stocktwits article. These controls test extraction capability; they are **not newly discovered coverage**.

## Actual measured results

| Operation | Completed result | Meaning |
|---|---|---|
| Clean virtual-environment install on Python 3.12 | Succeeded within the 60-second install watchdog | Library imports and public article extraction work. |
| Public `open_news.search` on ten companies | 10 completed; 8 returned records; 20 raw records total; GRC and CYPH empty | Twenty discovery records, not twenty verified news articles. All Google redirect URLs remained unresolved. Empty queries do not establish that issuers had no news. |
| DuckDuckGo engine tier on six continuity companies | 5 completed, 1 stopped at eight seconds | Unquoted normalized issuer queries gave substantial irrelevant/stale results. Public `fetch` is category-based; custom issuer query was tested by isolating its actual DDGS tier. No claim of a supported public company-search interface. |
| Public `get_article` on five publisher controls | Five HTTP 200 responses and successful extraction | Titles and usable article text were recovered for all five. |
| Original publisher date verification on four fresh controls | 4/4 verified within the exact window | Investing.com, Simply Wall Street, MarketBeat and Business Wire all provided explicit JSON-LD `datePublished`. |
| Original publisher date verification on stale Stocktwits control | Correctly rejected | Current DOM JSON-LD says February 24, 2026; the prior pilot observed a March 5 visible date. Both are stale. Google rediscovery had previously labelled the story October 11; do not copy that date. |
| One decoder compatibility adaptation, six queries | 6 import errors before network | The current decoder imports a removed/deprecated `selectolax.parser` backend. No successful original-link resolution and no second compatibility attempt. |
| Offline date safety control | Failed library safety expectation | A synthetic article with only `dateModified` was returned as a `publish_date`. Independent original-date gate correctly requires rejection. |

Total: 27 logical live operations, 111.193 seconds for the primary stage plus 7.370 seconds for the compatibility stage, excluding installation and setup. The library added **zero automatically verified newly discovered articles** in this test. The four successful fresh controls prove extraction value, not incremental company coverage.

## Verified extraction controls

| Company | Title | Original publication | Text characters recovered |
|---|---|---|---:|
| Vir Biotechnology | Vir Biotechnology stock hits 52-week high at 11.96 USD | 2026-10-09T17:22:09+00:00 | 2,331 |
| Ingevity | Ingevity (NGVT) Just Gave Investors Something To Think About | 2026-10-09T05:37:51.931000+00:00 | 4,273 |
| Keros Therapeutics | Keros Therapeutics (NASDAQ:KROS) Raised to Sell at Wall Street Zen | 2026-10-10T05:24:33.923000+00:00 | 6,123 |
| St. Joe Company | The St. Joe Company Provides Preliminary Update on Northwest Florida Properties Post Hurricane Isaias | 2026-10-12T21:00:00+00:00 | 4,325 |

Full original URLs, response codes and date metadata are retained in the evidence JSON; full article text is not saved.

## Confirmed reliability defects and useful fixes

1. `open_news.fetch.url_resolver` attempts to import `new_decoderv1`; installed `googlenewsdecoder==0.2.1` exports `gnewsdecoder`. The decoder additionally fails to import because installed `selectolax==1.0.0` removed its old Modest parser backend. Open News catches the import error and silently leaves Google redirect URLs unchanged. The single adaptation mapped the function to `gnewsdecoder`, then exposed the selectolax import error. A future targeted dependency pin or maintained decoder adapter could fix this; that combination was not tested here.
2. JSON-LD extraction tries `datePublished`, then `dateCreated`, then `dateModified` for `publish_date`. The public `get_article` return does not preserve which exact date key supplied it. Therefore library `publish_date` alone cannot safely control four-day eligibility. Require an explicit original article `datePublished` or recognised publisher original-publication metadata, associated with the fetched article rather than a related-story object.
3. Google search returns calendar-day candidates and does not enforce the exact timestamp window. A VIR item dated October 8 at 13:43 appeared in returned results despite being older than our lower cutoff. Local filtering is mandatory.
4. Google defaults to four simultaneous decoding workers. Per-source pacing and a request/deadline supervisor are needed before use in the daily screener.
5. Public fetch has multiple fallback tiers and retry paths; its refresh stream loops indefinitely by design. Neither is an appropriate unrestricted daily-run call. The test disabled streaming and used a disposable process per operation.
6. `get_article` converts many HTTP failures to an empty object. The final adapter must retain request failure status rather than treating missing title/text as proof of no news.

## Safeguards used and limits of the evidence

The research harness saves JSON after every operation, pauses at least one second between operations, applies a one-second per-host gate to observable urllib/requests/httpx sends, and terminates operations after eight seconds. Requests use no paid keys and no JS option. Stage budget is 480 seconds; logical operation ceiling is 45. The original stage completed in 111 seconds. The native DDGS dependency sends traffic internally, so actual HTTP hop counts and its internal host spacing are opaque; it was only bounded by the process deadline. Redirect hops may also occur inside transport sends. No globally accurate HTTP request count is claimed. Timeout workers cannot report their final internal request list.

The original-date controls were manually checked against explicit `datePublished` metadata. The harness is a research diagnostic, not a complete production eligibility validator or source allowlist. A production adapter additionally needs canonical article identity, trusted publisher rules, issuer matching, durable checkpoints, exact timestamp window checks, maximum attempts and an overall deadline.

## Final-screener value and next step

- **Add candidate:** bounded article extraction for already trusted, resolved publisher URLs. Successful extraction can supply a short description and exact original-date evidence; full text is optional because Mike prioritises titles and links.
- **Keep but repair:** Google discovery through either this wrapper or a simpler direct RSS adapter. Pick one implementation; independently resolve and verify publisher URLs.
- **Low priority:** DDGS company discovery until quoted-query tests show correct issuer matches and independently confirmed current original dates. Current raw results do not justify enabling it.
- **Do not enable:** unbounded streams, unrestricted fallback retries, modified-date-as-publication logic or multiple wrappers counted as independent source coverage.

Reproducible harness: `diagnostics/open_news_keyless_test.py` (run under an environment with `open-news-api==1.0.4`; `--compat` runs the one recorded bounded decoder adaptation). Evidence: `docs/evidence/keyless_open_news_test_2026-10-12.json`.

## Follow-through: controlled dependency repair and actual decoder calls

The coordinator authorised one additional controlled repair to avoid dismissing a fixable library incompatibility. Original ten searches, compatibility failures and publisher-control evidence above remain unchanged in the original JSON.

The decoder declares `selectolax>=0.4.12` without an upper bound. Its parser import is incompatible with selectolax 1.0.0. A compatible `selectolax==0.4.12` installation restored its legacy parser import. An initially selected 0.4.6 pin conflicted with the declared minimum and was corrected to 0.4.12 before any live decoder call. The scratch environment retained duplicate distribution metadata after pip uninstall; the working legacy parser import was confirmed, but a clean pinned installation remains necessary for production reproducibility.

Three actual Google RSS article links from the original BNED, ANIX and BCYC search records were then passed to current `gnewsdecoder` with a five-second transport timeout, eight-second process deadline and one-second host pacing. These companies were coordinated with the other Google-library agent to avoid duplicate probes. No proxy, browser rendering, search API key or third repair was used.

| Company | Actual decoder result | Original URL obtained |
|---|---|---|
| Barnes & Noble Education | Request error fetching Google parameters: timed out | No |
| Anixa Biosciences | Google returned HTTP 302; decoder could not fetch required data attributes | No |
| Bicycle Therapeutics | Google returned HTTP 302; decoder could not fetch required data attributes | No |

The stage completed all three operations in **15.484 seconds**. Since no publisher URL was resolved, independent publisher-date checks for these three discoveries could not be attempted. This is a **network/Google response failure after the import repair**, rather than evidence that those companies had no news.

Decision remains: Open News article extraction provides tested value; native discovery and current decoding do not yet provide a validated complete stock-news adapter. A dependency pin alone did not unblock original URLs in this environment. Retain the repair findings for a clean reproducible adapter and prefer a source that provides original publisher links directly when available.

Separate continuation evidence: `docs/evidence/keyless_open_news_repair_test_2026-10-12.json`. Reproducible continuation harness: `diagnostics/open_news_repair_test.py`.

## Final different fallback: exact headline plus publisher website search

To test a plausible keyless original-link fallback rather than stop after decoder failure, a separate bounded DDGS general-web search tried three full quoted article headlines restricted to their known publisher websites:

- Ingevity: `"Ingevity (NGVT) Just Gave Investors Something To Think About" site:simplywall.st`
- St. Joe Company: `"The St. Joe Company Provides Preliminary Update on Northwest Florida Properties Post Hurricane Isaias" site:businesswire.com`
- Stale Vir Biotechnology control: `"Why Did Vir Biotechnology Stock Surge 60% After-Hours Today?" site:stocktwits.com`

All three searches reached the **eight-second wall deadline** before returning results. Each disposable worker was terminated and its checkpoint saved. Zero URLs were returned, so no original-URL matches or reused publisher-date validations could be completed. No full article crawling, proxy, extra query, retry or further repair was attempted. The intended validation compared found URLs with the previously independently checked publisher URLs and reused their original JSON-LD dates under the same cutoff.

This is a concrete **bounded reliability failure in this environment**, not proof that an exact-title search can never work or that those articles are absent. Native DDGS transport counts remain opaque. The exact-title fallback does not currently justify inclusion as a daily screener dependency under our eight-second operation allowance.

Separate evidence: `docs/evidence/keyless_open_news_title_fallback_2026-10-12.json`. Harness: `diagnostics/open_news_title_fallback_test.py`. The earlier successful publisher extraction tests and earlier discovery results remain preserved.
