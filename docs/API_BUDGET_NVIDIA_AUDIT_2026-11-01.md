# API budget and NVIDIA audit — November 1, 2026

This initial reset-header review is preserved as history. The current quota,
production receipt and digest review is [API_QUOTA_NVIDIA_REVIEW_2026-11-01.md](API_QUOTA_NVIDIA_REVIEW_2026-11-01.md).

## Findings

The detailed provider receipts available in this checkout are from saved run
`41277256276`; the newer fresh-source note for `41339682868` reports only a
lower-bound total and does not include the same per-provider rate headers.
These are saved observations, not a new provider check.

* Finnhub returned a `60` request-per-minute limit and `39` remaining after
  `21` news requests. The news stage recorded about `18` seconds of pacing
  wait. Financial enrichment made another `13` Finnhub requests in the same
  run. Both paths use the shared persistent `1.25` second slot, which allows
  at most about `48` requests per minute. The receipts do not prove all 34
  requests landed in the same minute. This is a reasonable safety margin;
  there is no evidence that the local 500-request ceiling needs to be raised.
* Marketaux reported `30` requests with `27` remaining after three calls.
  GNews recorded a short-window HTTP 429 despite a local daily ceiling of
  `100`. NewsData made two calls, with the existing `30.1` second spacing.
  These examples show why local daily ceilings are not substitutes for
  provider minute limits. They are also far below their local daily ceilings
  in this sample.
* The persistent budget ledger counts daily and monthly reservations and is
  shared across fresh-source runs. Monthly provider ceilings are paced across
  the remaining calendar days. These values are local guardrails, not verified
  account entitlements. The run needed only a small fraction of them, so there
  is no evidence for increasing daily/monthly ceilings. Alpha Vantage made two
  calls against a 15-call local per-run ceiling and 25-call local daily
  reservation.
* Provider responses saved `X-RateLimit-Reset` values, but a 429 cooldown used
  only `Retry-After` and otherwise defaulted to a fixed delay. The code now
  reads `Retry-After` plus common reset headers for rate-limit cooldowns. A
  per-minute reset does not shorten a daily-quota block; daily quota outcomes
  keep their explicit `Retry-After` or the existing daily cooldown.

## NVIDIA status

The saved comparison at
`outputs/ai_comparisons/compare3-20261031T091551Z/review/REPORT.md` records the
corrected NVIDIA model, `openai/gpt-oss-20b`: all five digest requests
succeeded and 15 of 22 ticker digests passed format/reference validation. The
previous Llama model returned HTTP 410. This establishes that NVIDIA was
correctly configured for that bounded saved-data comparison; it does not
establish factual quality, current free-tier limits, or production readiness.

Production still uses the separate Gemini digest path and its configured
per-run request budget. Groq and NVIDIA are not wired into that path. Keep
Gemini as the selected production provider unless a future change explicitly
adds a disabled provider option, bounded input/call/token limits, and an
approved live validation proposal. No NVIDIA request or production routing
change was made for this audit.

## Offline changes and validation

Changed files:

* `collectors/news_api_budget.py` — shared parser for Retry-After and reset
  headers.
* `collectors/news_provider_discovery.py` and
  `collectors/priority_financials.py` — use reset headers after rate limits;
  preserve daily-quota cooldown behavior.
* `tests/test_news_api_budget.py`, `tests/test_news_provider_discovery.py`,
  and `tests/test_priority_financials_batch6.py` — cover reset parsing,
  persisted rate cooldowns, and protection against treating a minute reset as
  a daily quota reset.

Validation: the three focused offline suites passed (`55 passed`), and the
changed Python files compiled. No provider calls, collection, schedule changes,
or production digest changes were made.
