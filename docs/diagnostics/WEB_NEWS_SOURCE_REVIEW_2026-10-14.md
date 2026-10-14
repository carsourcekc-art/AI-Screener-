# Public web news source review — October 14, 2026

## Purpose
Compare a small public-web source set for adding recent issuer news to the compact Finviz-style screener. This is a discovery test only; it did not change production code or write news into the screener CSV. Bigdata and paid financial-data APIs were not used.

## Ten-ticker test
Tickers: GRC, NGVT, JOE, VIR, STGW, UNFI, SHOO, LYTS, SBH, INSP. Four-day window ended October 14, 2026 at about 5:38 p.m. Central.

| Ticker | Result |
|---|---|
| GRC | No recent issuer news surfaced |
| NGVT | No recent issuer news surfaced |
| JOE | October 12 company property update found |
| VIR | October 14 Gilead collaboration found |
| STGW | October 14 ServiceNow collaboration found |
| UNFI | No recent issuer news surfaced |
| SHOO | No verified story inside the window surfaced |
| LYTS | No recent issuer news surfaced |
| SBH | No recent issuer news surfaced |
| INSP | October 10 legal-probe story surfaced; exact time could not be checked against cutoff |

This means three clearly dated results, one date-only candidate, and six with no result surfaced. A search miss is not evidence that no news exists.

## SHOO source check
Searches restricted to Zacks, Yahoo Finance, MarketBeat and Simply Wall St found different kinds of coverage, but did not verify four-day news from all four:
- Zacks and Yahoo results showed a Steven Madden/Dolce Vita story marked about five days old, likely outside the test's four-day window; verify its original timestamp before use.
- MarketBeat's SHOO page showed recent October 7 coverage, outside the window, plus older stories from multiple publishers.
- Simply Wall St's directly opened SHOO story was dated September 18.
- Search results can surface ticker lookalikes such as SHOE, so the issuer name must be checked.

## Other field coverage
Finviz pages were readable for all ten sample tickers and displayed many requested screener fields, including float, ownership percentages, earnings dates and ratios. For example, GRC showed a 20.77M float, 1.82 quick ratio, 2.81 current ratio and 0.62 debt/equity. The page did not provide separate ownership reporting dates, so those values still need freshness checks.

## Assessment
A broad web search can find stories that one screener page misses. The strongest next design to test is:
1. Use a broad search across a few public sites to discover candidate stories.
2. Verify the issuer, original publisher, original publication date/time and link before saving.
3. Deduplicate syndicated copies.
4. Use Finviz for screener fields it exposes, while labeling the underlying reporting-date gap.

Yahoo Finance, MarketBeat and Zacks are good candidates for the next source comparison. Yahoo and Zacks may repeat the same syndicated article. MarketBeat aggregates broadly but can include automated or irrelevant items. Simply Wall St appears more useful for company analysis than breaking news in this sample. This is preliminary evidence, not a final coverage ranking. A larger saved-response test is needed before choosing the production top 1–3 sources or estimating cost and coverage.

## Evidence links
- Finviz GRC: https://finviz.com/stock?t=GRC
- St. Joe October 12 company release: https://ir.joe.com/news-releases/news-release-details/st-joe-company-provides-preliminary-update-northwest-florida-properties
- Reuters VIR October 14 story: https://www.reuters.com/legal/litigation/vir-gilead-team-up-solid-tumor-cancer-therapies-up-19-billion-deal-2026-10-14/
- Stagwell October 14 company release: https://www.stagwellglobal.com/stagwell-stgw-closes-the-ai-marketing-execution-gap-with-servicenow/
- MarketBeat SHOO page: https://www.marketbeat.com/stocks/NASDAQ/SHOO/news/
- Simply Wall St SHOO article: https://simplywall.st/stocks/us/consumer-durables/nasdaq-shoo/steven-madden/news/steven-madden-shoo-could-be-54-below-fair-value-as-q2-beats

## News success standard and rollout recommendation
A ticker does not need to have a new story every day. A relevant-news rate near one-third can be a promising result for this small-cap universe; the earlier 44/132 result is preliminary because the visited rows were marked partial/limited and have not been validated over repeated sessions. Do not increase the headline count with low-value, promotional, namesake, duplicate, or stale items.

For every candidate, keep these outcomes separate:
- Relevant, issuer-matched news found, with original publisher and publication time.
- Search completed; no relevant recent news found.
- Search incomplete, source blocked/failed, or ticker not checked.

Keep verified items in the rolling four-to-five-day window, deduplicate syndicated copies, and add genuinely new items if the ticker returns in a later run. Evaluate the process over multiple daily runs using unique relevant stories, source failures, completion rate, runtime, and provider usage—not the raw count alone.

Recommended order:
1. Fix quote-pagination instability and the advanced-fundamentals no-progress stop.
2. Record each provider's account quota/reset information and per-run request/credit usage. Screener request caps are not provider account quotas.
3. Add only complementary, permitted sources: existing APIs for broad discovery, a public-web search/feed route as a supplement, and issuer/SEC pages for original-date verification. The manual web-search tool used in this review is not yet connected to GitHub Actions; an automated search route needs a supported feed/API and its own limit/cost record. Bigdata remains paused pending billing clarification.
4. Run one planned 100–150 candidate test after the relevant daily quota reset, then repeat across multiple sessions before choosing sources or calling coverage reliable.

The 44/132 result should be judged as a promising initial yield, not proof that every remaining ticker lacks news or that all source coverage is complete.
