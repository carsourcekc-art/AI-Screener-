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
