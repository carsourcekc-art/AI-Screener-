# News trial — 2026-10-03

Benchmark cutoff: Oct1 2026 03:53 EDT / 07:53 UTC. News window: preceding four days. This test is reconstructed today, not a news snapshot saved at the original time.

- Alpaca raw batch had articles for 2/20 tickers. Strict company relevance leaves SECZ valid; SDGR's HHS and broad portfolio stories should not count as issuer news.
- Tested issuer/web fallback for MRVI, AOUT and LPG. MRVI had zero Alpaca stories but issuer RSS returned an actual Sep29 16:01 EDT subsidiary patent release. One relevant article, correct ticker, URL and timestamp. Subsequent live fetch timed out under the six-second limit: add cached-feed support when deploying; source availability is not yet reliable across runs.
- AOUT: opened investor-news index and buyback article; publication Oct1 16:37 EDT is AFTER cutoff. Previous release Sep3 is outside window. No qualifying company release found.
- LPG: investor-news index available through web search but direct request returned403/timeout. Latest found release Sep4 outside window. Keep SOURCE_ERROR rather than inventing a digest.
- Coverage for strict issuer-specific news improves from 1/20 to 2/20 using the verified MRVI fallback. This is not evidence of universal news coverage.
- Five offline checks pass: real MRVI RSS, future article exclusion, macro tag exclusion, explicit missing result, future update exclusion.

Files: news_records.py bounded collector/parser; test_news_records.py; MRVI_rss.xml raw evidence; ai_digest_sample.json two actual AI summaries and two honest empty results; AI_DIGEST_PROMPT.md reusable agent prompt.

Deploy recommendation: integrate verified issuer feed only for MRVI for now; collect structured records and cache raw feed by fetch time. GitHub collects articles; the existing daily conversation agent uses the digest prompt and web-search fallback. No OpenAI API key or new paid service is required for conversation-generated summaries. Automatic agent execution and collector wiring still require integration; this trial does not claim those are deployed. Keep outputs private; this test saves titles/URLs/timestamps and concise summaries, not article full text.

Verified primary URLs:
- https://investors.maravai.com/news-events/press-releases/rss
- https://investors.maravai.com/news-events/press-releases/detail/132/trilink-biotechnologies-secures-additional-china-patent-for-cleancap-technology-adding-broad-composition-of-matter-protection-to-reinforce-its-global-ip
- https://ir.aob.com/news-releases/news-release-details/american-outdoor-brands-board-directors-approves-10-million-3
- https://www.benzinga.com/news/26/09/62077789/securitize-integrating-adi-chain
