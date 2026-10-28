# Collection and handoff revision — 2026-10-27

Status: code saved for a future explicitly authorized small test. No provider
API call, screener collection, workflow dispatch, schedule or old-run resume
was started as part of this revision. Offline checks do not prove live access.

## GitHub collection

- Keep broad free Yahoo/SEC/TradingView/price-history calculation paths for
  technical and fundamental fields; preserve exact definitions and useful values.
- Broad feeds and the verified rolling ledger precede monthly search fallbacks.
  Alpaca reads additional pages within its shared request/time budget. Marketaux
  and GNews credentials now reach actual collectors. NewsData is spaced at least
  30.1 seconds and supplies recent discovery, not free historical backfill.
- Research local ceilings: Alpaca 50 requests per run; NewsData 200, Marketaux
  100 and GNews 100 requests per UTC day across runs. Requests still stop early
  for missing credentials, errors, rate limits, stage deadlines or no useful jobs.
  45% of the news stage is reserved for bulk discovery so verification can run.
- Only unresolved weekly news buckets trigger one company-wide fallback query
  per provider across the whole 28-day window. Parallel Fast, Tavily Basic and
  Linkup raw search results are supported when their named keys are available.
  Generated provider answers, deep search and raw article bodies are disabled.
- Monthly local ceilings: Parallel 5000, Tavily 1000, Linkup 4000 search attempts;
  each allowance is spread over the remaining month. These are conservative
  local counters, not live provider balances or proof of free-tier eligibility.
  Usage elsewhere on an account is not visible. No billing/autorecharge setting
  is enabled or changed. Provider errors/quota responses stop that route.
- Every attempted request, including empty/error responses, reserves a slot in
  state/news_api_usage.json before HTTP work. Day/month periods use actual UTC
  time, never the research cutoff. Corrupt usage state disables keyed calls
  while public feeds and cached articles remain available.
- Search snippets are candidates only. Original publisher identity and original
  date still must verify before a news field is filled. Unknown remains unknown.
- Verified original stories retain dates in state/rolling_news_v1.json for35
  calendar days and populate the correct0–7/8–14/15–21/22–28 day buckets anew.
  Accepted ChatGPT news is also copied into that ledger after reviewed import.
  No blind shifting of text columns or treating yesterday's coverage as today's.
- Shared workflow concurrency plus latest-main checkout prevents two collection
  workflows on separate runners consuming stale copies of the quota ledger.
  Reusable state is pushed after success/failure and restored even if the Actions
  cache expires. GitHub state pushes use skip-ci commits; schedules remain off.

## GPT/Gemini work

- User status at30-minute intervals plus handoff, completion and action-required
  blockers, subject to higher-priority platform requirements. Use agent events
  and sparse Actions status reads. Do not repeatedly read or relay machine logs.
- Machine heartbeats/checkpoints remain frequent to protect watchdogs; those
  Python checks do not invoke an AI model or consume GPT tokens themselves.
- Worker plans request Luna medium coordination, Luna low research and Luna max
  only for major repair. A prompt cannot provision missing controls or switch
  the current parent model. Log actual IDs/models/attempts, not requested labels.
- The recovery helper uses only pending ticker/field pairs, caps chunks at20,
  permits at most3 launch attempts/2 replacements, avoids duplicating running
  agents and chooses coordinator fallback once retries/controls are exhausted.
  The conversation must execute actual agent calls. It is not a hosted agent
  service and cannot automatically revive a stopped conversation.
- No automatic restart/resume of an ended run. A resume needs the exact run ID.
  Pending work cannot pass the completion/import gate as no-result.
- Gemini wrapper batches now match its adapter limit, capped at40tickers, with
  existing character limits, bounded retries and same-run success checkpoints.
  500 eligible rows typically need about13 batches instead of100 five-row
  batches, before retries/character splitting. Gemini receives supplied evidence
  only. Its actual account quotas/model access remain unverified.

## Offline validation

149 tests and6 subtests passed covering budgets, news discovery, date aging,
cache persistence/reviewed import, HTTP guards, Gemini checkpoint/batching,
worker recovery, existing research merge and workflow checks. Python syntax and
YAML checks passed; none of the four changed workflows has a schedule trigger.
No strategy prompt, universe filter, historical source CSV or saved run was edited.
