# News and insider source pilot — 2026-10-12

The user prioritizes reliable news and the insider inputs actually used by frozen prompts. Exact Finviz equivalence is not required, but changing an input's meaning must be explicit. This is a small read-only source investigation and a concrete implementation plan, not a newly activated pipeline.

## What was tested

Six current-filter sample companies: GRC, NGVT, JOE, VIR, STGW, UNFI. Their sample membership comes from the separate 241-row full validation artifact, not the incomplete two-row production file.

- TipRanks returned eight news records across two batch requests. It supplied publisher URLs and offset-aware publishTime values, including a usable Oct9 VIR headline. It also tagged JOE to an article about Kazia and VIR to an article about Pyxis. Company/ticker tags alone cannot establish relevance. Older Oct8-morning records also fall outside a strict rolling four-day window later on Oct12.
- The Fly returned issuer headlines and a current Oct12 STGW event. Most GRC/NGVT/JOE results were older than the window. The selected STGW story's returned external link was a webinar registration page, not an article canonical URL. Preserve the story ID/date; do not invent a Fly article URL or mislabel a webcast link.
- Bigdata resolved three verified issuer IDs, but the bounded one-chunk-per-entity query returned no documents. This small result does not establish general provider coverage.
- GDELT, a general-news discovery candidate, returned HTTP429 with a five-second request-spacing instruction. It is not yet a verified replacement.
- TipRanks returned 30 NGVT insider records and SEC filing links. Direct raw SEC checks succeeded under both issuer and reporter paths for one linked filing, with XML issuer CIK 0001653477. A path-routing hypothesis was not established: both paths worked.
- Financial Datasets insider calls for GRC and NGVT were blocked because the connected account has zero API credit.

## Proposed news implementation

1. Produce a filtered current-candidate queue before final picks freeze. Include ticker, company, verified issuer ID/domain, snapshot cutoff and missing-news status. Exclude the optional research cohort from the priority queue.
2. Persist individual dated news records across runs. Keep up to three distinct URLs per ticker that remain inside the existing four-day window; sort by actual publication time. New stories naturally move older valid stories to slots two/three, and expired stories drop out.
3. Load broad wire/RSS feeds once and reuse known issuer RSS endpoints. Reuse valid cached articles and fetch missing stories rather than demand three new articles per ticker per day. Shared discovery still checks for new material stories; a cached headline must not hide a new adverse event.
4. Have ChatGPT read the candidate queue, query connected news tools in small batches, validate issuer relevance and publication times, and commit normalized headline/URL/date/source records to a separate dated enrichment input. Connectors are callable by ChatGPT, not directly by a GitHub Actions Python process.
5. Summarize only the initial news-independent candidate union or material alerts, using one brief factual sentence with source evidence. Headlines/links alone are enough to start. Apply the existing final news-dependent rules and freeze picks only after the dated enrichment input is validated or its deadline expires with explicit missing status.
6. Never insert post-cutoff stories into an old snapshot or change already frozen picks. Keep source attempts, no-match results and blocked requests distinct.

The current same-session cache is not the full persistent four-day story ledger described above. Existing public RSS recovery is implemented but limited to two shared feeds and 30 issuer discovery requests. Expanding verified issuer-feed reuse is a separate practical improvement.

## API choices verified from current official pages

- Marketaux is financial news, not a general-news API. Free:100 requests/day, three articles/request. Basic:$29/month, 2,500 requests/day,20 articles/request. Stock and publication-date filters are documented. A free plan does not guarantee coverage of300 companies. No key, subscription or live integration was created in this pilot.
- NewsAPI.org is general news, but its free plan is development/testing only and delays articles24 hours. Its free plan is not suitable for the daily production screener.
- GDELT is a free general-news search candidate, but current response throttling and article relevance/publication checks must be resolved before treating it as a dependable provider.

Official references: https://www.marketaux.com/pricing ; https://www.marketaux.com/documentation ; https://newsapi.org/pricing ; https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/ ; https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data

## Insider priority

V3R18-0213 directly uses the percentile-ranked Insider Transactions numeric input, canonically mapped from Insider Transactions % Est. Focus work on that complete-window source and its documented estimate basis first; ancillary ownership/transaction columns are lower priority.

A plugin's three-month net dollar value or limited newest30 rows is not the six-month percentage input. Awards, tax withholding, gifts and exercises are not automatically open-market purchases/sales. Reuse the existing SEC transaction-code parser and validate whole-window completeness before releasing an aggregate.

Recommended approach: a bounded separate worker that completes the initial six-month history for current candidates, persists verified immutable filings long enough to retain that window, then downloads only new filings. Use plugins' SEC links to discover/recover missing source documents. The present90-second combined stage,20-second issuer allowance,45-day XML TTL and4,000-document cache deserve a measured capacity review; do not merely increase requests without verified progress.

## Decision and remaining work

Recommended order: reliable dated headline ledger and bridge; focused insider history completion; summaries afterward. Full300-company coverage, an automatic ChatGPT/GitHub handoff, Marketaux service access and the persistent story ledger are not claimed implemented by this pilot. Existing production code, schedules, frozen prompts and immutable files remain unchanged.

Sanitized pilot evidence: docs/evidence/news_insider_source_pilot_2026-10-12.json.
