# Future news summary idea

Recorded October 31, 2026 at the user's request. This is a saved proposal, not an implemented feature or authorization to schedule work.

## User idea

Add daily, weekly and monthly news summaries covering all tickers in the screener. Include a short overview and the most useful company highlights. Groq or NVIDIA could write these summaries.

## Suggested design for later

Reuse the dated news archive and accepted company digests. Keep the original publication dates and source links. Deduplicate repeated and syndicated stories. Use the saved run and its cutoff so later news cannot change an older report.

Show major developments, earnings and guidance, financing, company catalysts, risks, and themes shared across companies or sectors. Keep highlights short and link them to the tickers and supporting news. Clearly describe the covered ticker list; a summary of screener companies does not establish coverage of the entire stock market.

Build separate daily, weekly and monthly windows from saved news. Spend new search requests only on specific missing coverage. Link each report to the relevant run and downloadable CSV. Show which provider and model wrote it, along with incomplete coverage.

A separate broad market report is another future option, requiring its own market news coverage.

## Current discussion, not yet implemented

The user reports adding GitHub secrets named groq_api and Nvidia_api. Credential presence and live functionality have not been verified by this documentation change.

Suggested roles: Groq GPT OSS 120B with browser search for missing fields and additional news; NVIDIA for evidence based company digests; Groq as digest backup; Gemini as a later digest backup. Preserve useful existing data, require dated evidence and URLs for new researched facts, and keep unresolved values missing.

Groq browser search must be explicitly enabled in API requests; Playground controls do not configure GitHub jobs. Search and strict structured output need separate handling because Groq documents them as incompatible in the same request. Code interpretation and additional MCP services are unnecessary for the first search and digest integration.

Groq quotas include daily requests and text volume, as well as requests per minute. Read account limits and response headers rather than assume unlimited usage. NVIDIA confirms removal of the old credit system, but its trial limits can vary with model and traffic. Pace calls and retain errors and successful checkpoints.

No new screener run, live provider call, automatic report or schedule was started when saving this idea. Future tests require the user's explicit start.

## References

https://console.groq.com/docs/tool-use/built-in-tools/browser-search
https://console.groq.com/docs/rate-limits
https://forums.developer.nvidia.com/t/cannot-find-the-amount-of-credits-left-on-nim-api/337051
