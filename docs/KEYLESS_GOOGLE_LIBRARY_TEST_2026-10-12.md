# Actual Google RSS library comparison — October 12, 2026

This read-only test ran installed Python APIs, not only their documentation. **Neither shipped wrapper produced a complete automatically resolved original publisher URL and verified original publication date.** Google discovery still has value, but these wrappers do not by themselves finish the news problem.

Frozen publication interval: October 8, 2026 at 23:54:12.944591 UTC through October 12, 2026 at 23:54:12.944591 UTC. Sample company identities came from the existing 241-stock validation file; no historical screener file was rewritten with new news.

## Installed and executed

- pygooglenews 0.1.3: `GoogleNews().search(normalized_company_name, when='4d')`.
- ranahaani/GNews 0.8.3: `GNews(max_results=1, period='4d', max_retries=0).get_news(normalized_company_name)`.
- googlenewsdecoder 0.2.1: two attempted imports, one controlled dependency correction, and two real URL decoding attempts. This extra open-source helper specifically tests the previously unresolved original-URL step.

Both wrappers installed successfully into an isolated directory within a 60-second cap. The decoder initially failed because its selected selectolax 1.0 parser removes the old backend. One repair used selectolax 0.4.12 from the other research agent's isolated environment, meeting the decoder's declared dependency. The repaired decoder imported and executed; it still did not resolve the two selected news URLs. No proxies, CAPTCHA bypass, login or paid service was used.

## Shipped wrapper results

| Company | pygooglenews | GNews |
|---|---|---|
| Gorman-Rupp | 5 raw RSS items | Ten-second wall timeout |
| Ingevity | Network timeout | Explicit NetworkError: feed object has no status attribute |
| St. Joe | 38 raw RSS items | Ten-second wall timeout |
| Vir Biotechnology | 11 raw RSS items | Ten-second wall timeout |
| Stagwell | Ten-second wall timeout | Ten-second wall timeout |
| United Natural Foods | 7 raw RSS items | One returned item, a quote page with unresolved Google URL |

pygooglenews returned feeds for **4 of 6** paired companies and 61 discovery records. GNews returned a result for **1 of 6**, but that quote page is not an eligible article. **Completed automatic title + original URL + original publication date coverage: 0 of 6 for each wrapper.** Raw RSS dates and Google URLs must not be counted as completed news.

Six additional planned comparison names — Anixa Biosciences, Keros Therapeutics, Bicycle Therapeutics, Cypherpunk Technologies, Barnes & Noble Education, Puma Biotechnology — were not searched by this agent. The source stage deliberately stopped after the six paired names to reserve the 50-request allowance for original publisher and decoder checks. Other agents cover independent company samples; do not pool overlapping companies as independent evidence.

GNews's one-item limit was deliberately conservative because its per-item original URL resolver can perform network calls. This is not an exhaustive discovery-coverage comparison. It does reveal actual timeout costs in its shipped completion path.

## Original date and link checks

All five known original publisher URLs loaded with HTTP 200. These were known URLs from the prior pilot, **not automatically resolved by either wrapper**.

| Company | Publisher metadata publication time | Verdict |
|---|---|---|
| Vir Biotechnology | Investing.com: 2026-10-09T17:22:09+00:00 | Inside frozen window |
| Ingevity | Simply Wall St: 2026-10-09T05:37:51.931Z | Inside frozen window |
| Keros Therapeutics | MarketBeat: 2026-10-10T05:24:33.923Z | Inside frozen window |
| St. Joe | Business Wire: 2026-10-12T21:00:00+00:00 | Inside frozen window |
| Vir Biotechnology, old Stocktwits article | Stocktwits datePublished: 2026-02-24T01:58:13Z | Reject as old |

The old Stocktwits page previously displayed a March 5 date, while this fresh response exposed February 24 JSON metadata. Both dates are outside the four-day interval. This discrepancy is preserved and must not become a fresh story merely because Google returns a recent feed date.

The normalized St. Joe query returned school sports, local news and an old obituary alongside company releases. Legal-suffix normalization improves discovery but increases ambiguity; identity and article-type checks remain mandatory. Vir's Google feed timestamp for the Investing article was 17:44:40 UTC, while the publisher reported 17:22:09 UTC. Use original publication, not ingestion time.

## Resolver follow-through

After the dependency correction, googlenewsdecoder executed on two plausible actual discovered stories: the St. Joe preliminary hurricane update and the Vir Investing.com article. Both returned explicit `success: false`, missing Google decoding attributes. A separate bounded inspection of those same signature URLs recorded a St. Joe network timeout and a Vir HTTP 302 with zero body bytes and no signature attributes. This is a real resolver failure in this runtime, not a successful feed count mislabeled as article coverage.

GNews's documented automatic resolver tries optional Playwright and falls back to an HTTP HEAD request. Playwright and a browser binary were not available in this test; no large browser installation was attempted. HEAD did not establish original URLs. Browser-backed resolution remains untested, and cannot be claimed reliable or free of additional daily runtime cost.

## Safeguards and limits

47 HTTP attempts total, under the 50-attempt cap. Primary paired stage saved all six companies in 102.138 seconds; publisher, compatibility and diagnostic stages saved separately into the same evidence file. Every source operation ran in an isolated process with a ten-second wall deadline and five-second network timeouts. Hung workers were killed as process groups. Completed company checkpoints survived intentional stage stopping. No retries were enabled.

Nominal one-second per-host pacing was shared across this agent's workers; the recorded minimum Google start spacing was 0.999117 seconds because trace recording occurred slightly after the pacing timestamp. The harness now uses one timestamp for both. Other agents made overlapping requests, so this is not a claim of a globally paced team run. No rate limit was evaded.

The local runtime rejected multiprocessing.Manager sockets. The research harness was corrected to use file-backed sequential checkpoint state, and rerun. This was a harness compatibility issue, not a news-source failure. Dependency installation and all test phases were finite; no persistent background collector was created.

## Decision for the final screener

- **Retain Google RSS as conditional discovery**, combined with explicit issuer checks and original publisher verification. A maintained feedparser/requests adapter with bounded workers gives more control than adopting either wrapper wholesale.
- **Do not add pygooglenews unchanged.** Its shipped parser makes the same GET twice and can make an additional feedparser fetch after an empty parse; it does not resolve publishers or verify their dates.
- **Do not add GNews's shipped automatic completion path unchanged.** Four of six wall timeouts and zero usable completed articles do not establish reliable daily behavior. Its explicit exceptions and retry configuration are useful patterns.
- **Do not rely on googlenewsdecoder unchanged** until its parser dependency and Google attribute/redirect failures are solved in a realistic bounded test. One compatibility correction alone did not recover a story URL.
- Preserve the original publisher verifier: four fresh known records and a genuine stale rejection succeeded. Integrate it after discovery only when safe original links are available.
- The two wrappers share the same Google source; they are not independent fallback providers. Retain company releases, wire feeds, SEC exhibits and the other agents' non-Google sources as real complementary sources.

Evidence: `docs/evidence/keyless_google_library_test_2026-10-12.json`. Research harness: `diagnostics/google_keyless_library_test.py`. No production code, frozen strategies, canonical files or schedules changed.
