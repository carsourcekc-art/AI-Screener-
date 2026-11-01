# API quota and NVIDIA review — November 1, 2026

## Findings from the saved production run

The latest saved source run is `41339682868` (25 selected tickers). The saved
`keyed_news_discovery_report.json` records 857 raw articles, 108 unique items,
169 ticker matches, 65 eligible headline slots and 409 pending candidates.
The API-backed sources were used well below their configured daily/run
ceilings; this run provides no evidence that consuming more quota would have
improved coverage.

| Source | Requests | HTTP 200 | Run evidence |
| --- | ---: | ---: | --- |
| Alpaca | 4 | 4 | 176 raw, 88 eligible; observed limit 200, 199 remaining |
| Finnhub news | 21 | 21 | 440 raw, 189 eligible; observed limit 60, 39 remaining; 17.37 s paced |
| Marketaux | 3 | 3 | 9 raw, 4 eligible; observed limit 30, 27 remaining |
| GNews | 14 | 14 | 26 raw, 8 eligible; 7.98 s paced |
| NewsData | 2 | 2 | 11 raw, 8 eligible; 29.33 s paced; receipt included `Retry-After: 870` |
| Parallel | 14 | 14 | 140 raw, 61 eligible |
| Tavily | 14 | 14 | 55 raw, 0 eligible |
| Linkup | 0 | — | No key configured |

All recorded requests for the listed sources returned HTTP 200. The source
receipts show demand and relevance constrained collection; they do not show
an exhausted daily quota or a provider 429 in this run. A high published or
configured cap is a ceiling, not a target. The saved financial enrichment
report records 15 Finnhub and 2 Alpha Vantage requests, with 2 and 1 accepted
fills respectively; there is no evidence that simply using the remaining
allowance would add useful fields.

The receipt headers are historical observations. Provider plans can vary by
account and change over time. In particular, the local `CAPS` and `DAILY`
values are protective ceilings, not a claim about the account's entitlements.
Official documentation describes public plan-level limits: Marketaux documents
100 daily requests on its free plan and a 30-request/60-second limit; GNews
documents 100 daily requests and 1 request/second on its free plan; NewsData
documents plan/credit-based limits; Alpha Vantage support describes 25 daily
requests for its free stock API; Alpaca documents 200 requests/minute for its
basic historical market data API. These references do not establish this
account's current remaining balance:

* [Marketaux API docs](https://www.marketaux.com/documentation) and [pricing](https://www.marketaux.com/pricing)
* [GNews rate-limit errors](https://docs.gnews.io/error-handling) and [pricing](https://gnews.io/pricing)
* [NewsData rate limits](https://newsdata.io/documentation/api-rate-limit) and [credit limits](https://newsdata.io/documentation/api-credit-limits)
* [Alpha Vantage support](https://www.alphavantage.co/support/)
* [Alpaca market data API limits](https://docs.alpaca.markets/us/docs/about-market-data-api)

## Code fixes

* Persisted shared request-start pacing now covers Alpaca, Finnhub, Marketaux,
  GNews and NewsData. The configured intervals are conservative local guards;
  they are not represented as universal provider limits.
* Daily/monthly budget reservations happen after pacing and deadline checks,
  immediately before an HTTP attempt. A request skipped by a deadline no
  longer consumes a durable reservation.
* A daily-quota message takes precedence over HTTP 429 classification in the
  news and Alpha Vantage financial paths. A short `Retry-After` or minute reset
  cannot reopen a daily quota block; its cooldown lasts at least until next
  UTC midnight.
* Alpha Vantage's per-run ceiling is 25, matching the existing durable 25/day
  reservation and the documented free stock API allowance. Other local caps
  were left bounded; the saved run gives no reason to raise them.
* Daily Digest remains Gemini-owned. On replay, only completed Gemini digests
  with Gemini provenance are retained. Source summaries remain prompt
  evidence and are not written as a substitute digest after a Gemini failure.

## NVIDIA comparison and production status

The saved comparison `compare3-20261031T091551Z` first used
`meta/llama-3.3-70b-instruct`; all five calls returned HTTP 410. Its corrected
saved-data rerun `compare3-20261031T093658Z` used
`openai/gpt-oss-20b`: all five calls succeeded, and 15 of 22 ticker digests
passed format/reference validation. The report still records content and
attribution issues, so this is evidence that the comparison path worked, not
that its output is production ready.

NVIDIA is available only in the saved-data comparison script. It is not wired
into the production digest path or research workflow. Production remains on
Gemini under the existing policy. A successful comparison does not activate or
authorize production routing, and this audit made no such change. No
provider calls, workflow launches, quota resets or credential reads were
performed for this audit.

## Offline validation

The focused offline suites passed: `tests/test_news_api_budget.py`,
`tests/test_news_provider_discovery.py`,
`tests/test_priority_financials_batch6.py`, `tests/test_news_digest.py`,
`tests/test_sol_news_repairs.py` and `tests/test_gemini_resume.py` (`93 passed`).
The broader review initially exposed old fixture headlines with naked ticker
words that the strict issuer matcher correctly rejects. The coordinator made
those fixture headlines explicitly identify their issuer, preserving the
production matcher and all reviewed-evidence checks. The final combined
validation receipt is in `FINVIZ_API_DELIVERY_2026-11-01.md`. Changed Python modules and tests compile successfully.
