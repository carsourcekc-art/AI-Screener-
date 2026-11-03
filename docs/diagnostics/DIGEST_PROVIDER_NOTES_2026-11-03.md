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
