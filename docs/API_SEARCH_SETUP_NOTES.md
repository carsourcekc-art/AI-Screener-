# API search setup notes

- API keys belong in GitHub repository Settings → Secrets and variables → Actions → Secrets → New repository secret. They are plain API key values; do not use the SSH keys page or convert them to OpenSSH format.
- Never store or commit API key values in repository files, logs, prompts, or chat.
- MCP is an optional connector between the screener code and a search service. It does not provide search data or credits by itself. GitHub Actions can call search APIs directly without an AI model; Gemini can summarize the returned article evidence.
- Search requests may consume provider quota even when no useful results are returned. Charging depends on the provider; Linkup documents no deduction for errors or queries with no relevant result, while Tavily charges by request depth.
- Linkup's recurring credit offer is for eligible professional-email accounts; free Gmail/Yahoo eligibility is unclear, so don't rely on it.
- Candidate low-cost search pilot: Parallel API; verify the recurring allowance and set a hard monthly call cap before enabling it.
- Existing screener code review found Marketaux and GNews credentials were passed to workflows but not called by the keyed-news discovery code. Wire/verify the actual collectors before assuming those keys contribute news.
- Do not enable scheduled runs until a manual test confirms secrets are read and the provider response is recorded. Keep schedules off.
