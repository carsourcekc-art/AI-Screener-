# Digest provider notes: November 3, 2026

Status: discussion and research notes only. No new summarizer has been integrated or tested.

## Latest isolated comparison

Run: https://github.com/carsourcekc-art/AI-Screener-/actions/runs/41718845557  
Inputs: same saved news evidence for 10 tickers, four weekly digest fields. NVIDIA and Groq only.

- Groq: 10 cases passed citation-format checks, 11 were rejected because the model returned no evidence IDs, 9 were omitted, and 10 had no saved news. The 10 passing cases have not had factual accuracy reviewed.
- Correction: “invalid references” here means missing citation IDs, not IDs that point to nonexistent supplied evidence. Some digest text appears to match the supplied headlines or summaries, but missing citations make it hard to audit.
- Groq used 13,200 tokens. One response receipt showed 1,000 requests/day and 8,000 tokens/minute headers for this project. Treat those as observed account response headers, not a universal quota.
- NVIDIA produced no digest: all 10 requests timed out even after the client timeout was raised to 120 seconds. The client did not record an HTTP status, so this does not prove a 202 response or cold start.
- Gemini was not part of this retest.

Earlier test run: https://github.com/carsourcekc-art/AI-Screener-/actions/runs/41655395572  
Groq rejected most requests because the output token cap was sent as a decimal. The code now sends an integer. The later test confirmed Groq calls worked, but citation omissions remain.

## NVIDIA follow-up

NVIDIA documentation describes 202 “result pending” responses for some model endpoints, with polling by request ID. This is model-specific. Our selected gpt-oss-20b run only showed client timeouts, so test the response handling with a short, bounded request and preserve status, headers, and any request ID. Verify whether this model uses polling or streaming before extending timeouts again.

Official references:
- https://docs.api.nvidia.com/nim/reference/llm-apis
- https://docs.api.nvidia.com/nim/reference/qwen-qwen3-5-122b-a10b-infer

## Summarizer options mentioned

| Option | Current assessment | Next check |
| --- | --- | --- |
| Summarize.Free | Best direct candidate to evaluate. Its pricing page says free API accounts get 100 requests/day. | Confirm API accepts the saved article text or URLs, citation behavior, publisher/date fidelity, and actual account limit. Test on the same saved news. |
| Puter.js | Its “free” summarization approach uses a user-pays model. This is not confirmed as free shared compute for a GitHub Actions screener. | Check authentication, who pays, terms, and whether unattended server-side use is supported. |
| Firecrawl | Primarily fetches or scrapes page content; it would still need a summarizer model. | Check free credits and use only if article fetching or source verification is needed. |
| TLDR API | The specific service and “30 per day” claim were not verified; several unrelated products use similar names. | Identify exact vendor and official API/limit page before considering. |
| Cerebras | Official page describes a free tier with lower rate limits, but the cited public page does not confirm one million tokens/day. | Confirm current free limits and suitable model before adding. |

Official references:
- Summarize.Free pricing: https://summarize.free/pricing/
- Puter user-pays summarization: https://developer.puter.com/tutorials/free-unlimited-summarization-api/
- Puter docs: https://docs.puter.com/
- Firecrawl feature overview: https://github.com/firecrawl/firecrawl
- Cerebras pricing: https://inference-docs.cerebras.ai/support/pricing
- Groq rate limits: https://console.groq.com/docs/rate-limits

## Next comparison proposal

Start with Summarize.Free as a candidate, using the same 10 tickers and the same saved articles. Count API calls before launch because one call per article could use much of a 100-request daily allowance. Check whether the service returns citations linked to each summary and verify a sample against the actual publisher page. Keep it marked “tested” only; do not mark the production screener field complete unless the adapter is added to the main screener and validated.

## Additional options: ApyHub and Hugging Face

Added after the November 3 discussion. Neither option has been tested in the screener.

| Option | What the official docs confirm | Assessment |
| --- | --- | --- |
| ApyHub AI Summarize API | Accepts raw text or a web page URL and returns a summary. Free Starter tier lists 3,000 atoms/month, one API key, and 5 requests/second; no card required. | Promising API candidate. The number of summaries covered by 3,000 atoms is not established here; confirm endpoint atom cost and account usage before the test. |
| Hugging Face Inference API | Has a summarization task; free user allowance is $0.10/month, subject to change. Requests beyond included credits require purchased credits. | Easy to connect, but the free allowance is small. Keep spending blocked after the included credits; not a high-volume option. |
| Free summarizer websites | GitHub Actions can call an official HTTPS API. A website without an API would need browser automation or scraping, which can break on login walls, CAPTCHAs, layout changes, or usage terms. | Prefer a documented API over automating the website UI. |

Official references:
- ApyHub summarizer: https://beta.apyhub.com/apyhub/service/ai-summarize-api
- ApyHub pricing: https://beta.apyhub.com/pricing
- Hugging Face summarization: https://huggingface.co/docs/inference-providers/tasks/summarization
- Hugging Face credits and billing: https://huggingface.co/docs/inference-providers/pricing

Suggested next step: compare ApyHub first using the same saved 10 tickers and dated news. Before any live call, determine atom cost per request and cap the test within the free account allowance. Consider Hugging Face only as a tiny sample because its free allowance is $0.10/month.

## Free provider pool suggestions: verified November 4

### Actual test volume

The saved 10 ticker, four week input contains 48 distinct article URLs, or 2 to 6 per ticker across the full four weeks. It is not 48 per day. Groq processed 10 ticker requests and reported 13,200 total tokens. A linear 100 ticker estimate is about 480 articles and 132,000 tokens, only a rough estimate.

### Provider checks

| Provider | Verified facts | Decision |
| --- | --- | --- |
| Cerebras | Official page confirms $0 Free tier with “lower rate limits” and 8,192 context. It does not publish the claimed 1 million tokens/day. | Test after checking the account dashboard. Do not budget around 1 million/day. |
| Mistral | Free mode allows API keys without a card, with included usage and limits shown in the account console. Public docs did not confirm $10/month or 1B tokens/month. | Candidate only if the account console shows useful free usage. Keep pay as you go off. |
| Cloudflare Workers AI | 10,000 free Neurons/day, reset at 00:00 UTC. Neurons are not requests. Its BART summarization model is marked deprecated. | Consider only after confirming a currently supported model and measuring neuron use. |
| OpenRouter free models | 20 requests/minute and 50 requests/day. The 1,000/day level requires buying $10 in credits. | Potential small free backup only. Do not buy credits. |
| GitHub Models | Official docs say the service was retired July 30, 2026. | Remove from candidate list. |
| llmbuffet | Project changelog says it was renamed freellmpool. It claims provider failover and quota tracking, but is a new community project and its provider catalog includes retired GitHub Models. | Inspect its code, quota tracking, provider freshness and secret handling before trusting it. Its architecture may inform our own. |

Official references:
- Cerebras: https://inference-docs.cerebras.ai/support/pricing
- Mistral: https://docs.mistral.ai/getting-started/quickstarts/studio/activate-and-generate-api-key and https://docs.mistral.ai/admin/billing-usage/usage-limits
- Cloudflare: https://developers.cloudflare.com/workers-ai/platform/pricing/ and https://developers.cloudflare.com/workers-ai/models/
- OpenRouter: https://openrouter.ai/collections/free-models
- GitHub Models retirement: https://docs.github.com/en/github-models
- freellmpool changelog: https://github.com/0xzr/freellmpool/blob/main/CHANGELOG.md

### Useful design ideas

Cache each article by URL or content hash, summarize it once, and reuse it across overlapping weekly windows. Send only unresolved items to the next provider. Preserve exact source IDs in summaries. Retry temporary 503 errors with capped backoff, then fail over; do not automatically replay timed out requests with unknown outcomes. Treat a local extractive fallback such as Sumy as lower confidence and label it clearly. Keep schedules off until a manual run confirms cost, quality, and resume behavior.


## November 4 follow-up: requirements and code findings

Status: open. No implementation or live test was performed for these findings. Do not mark a field completed until it is integrated into the actual screener and validated.

- Preserve the complete source headline in the export and digest input. The current Gemini evidence builder truncates titles at 500 characters.
- Cache article summaries with article identity and publication date. Reuse summaries when articles move between the four calendar-age buckets; refresh only when evidence changes. Keep brief summaries and source links.
- Consider extracting article text using Trafilatura and a local Sumy or TextRank summary as a labeled fallback. Remove page clutter such as navigation and ads where possible.
- Current Gemini digest code receives headlines, URLs and source snippets as text. It does not enable URL Context or Google Search. Evaluate URL Context for direct article reading and search for missing sources.
- NVIDIA test adapter: configured 120 second timeout is capped at 60 seconds by the HTTP call. The code does not handle an HTTP 202 pending response by polling its request ID. Previous timeouts did not establish whether a 202 was returned. Fix and verify the applicable NVIDIA endpoint behavior before drawing a conclusion. The test template allows 12 requests per provider with NVIDIA pacing of 4 seconds.
- The isolated test adapter and workflow currently support only NVIDIA, Groq and Gemini. User says Cerebras, Mistral, Summarize and OpenRouter were added; credentials and balances are not visible here. These providers still need adapters and workflow wiring, and must be tested before production integration.
- Keep NVIDIA and other previously selected providers in the comparison. OpenRouter promotional credit amount and expiry are unverified; treat any balance as limited and respect free model and account limits. Do not assume a recurring allowance or enable paid usage.
- Consider Jina Reader for article extraction, GDELT for news discovery and SEC EDGAR for filing events. Existing public feed code includes PRNewswire, GlobeNewswire and issuer feed discovery.
- The built-in Gemini request default is 16 with a hard cap of 64. A fully populated 500 ticker, four period workload can require at least 50 batches at 40 items each, before retries or input size constraints. Check actual run settings and use caching and batching.
- Preserve the complete test record: provider, model, limits, articles supplied, success and failure reasons, credit usage and factual review. Mark resolved after evidence supports the solution, completed only after actual screener integration and validation.

User requested approval before another live test. Do not dispatch a test until approved.
