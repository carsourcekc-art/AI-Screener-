# Screener repair worklist — 2026-10-21

**Current implementation update:** News/history, offline reviewed ChatGPT digests, prompt/resume consistency and saved-window verification are now implemented and tested offline. See [implementation and test report](NEWS_HISTORY_AND_FINISH_REPAIR_2026-10-21.md). GitHub job admission is blocked by the account payment/spending condition, diagnosed from the actual run UI. No large run started; schedules remain paused. Other field/provider and optional backtest proposals below remain pending.

**Historical planning purpose:** Prepare an ordered, reviewable plan for repairing the prompts, GitHub workflow and weak or missing fields. This document records recommendations only. No production code, prompts, saved CSVs, schedules or screener workflows were changed for this plan.

**Starting point:** Run `39392576802` is saved as `COMPLETE_WITH_GAPS`: 500 rows, 79 accepted field additions, 146 news rows, 429 earnings dates, 8 source-error fields and 146 missing digests. The saved outputs are pinned at `ef34716e66703a20b5b2fd26f224fcbc76a9846e`. Historical queue certification is incomplete (314 observation times unknown). Preserve these files; future corrections should create a new reviewed revision. Daily schedules stay paused.

## Group 1 — Make starting, resuming and finishing clear

**Priority: first.**

1. **Fix conflicting prompt and status instructions.** Review `AGENTS.md`, `RUN_FULL_SCREENER.txt`, full-run/recovery procedures, state, tracker and completion receipts together. One short “current status and next action” section should take precedence over older historical notes. Add explicit paths for (a) start a new run, (b) resume a saved run and (c) finish after the GitHub job. A “continue/finish” request must resume the saved task, not recollect stocks.
2. **Separate permission from the checklist.** Each entry point should state the run ID, what the user authorized, source and cutoff, frozen inputs, current saved checkpoint, available tools/model and next allowed action. A model request is not evidence that the platform actually switched models. User holds and paused schedules must be carried forward.
3. **Use evidence for completion.** Track separately: items attempted, terminal outcomes, accepted values, unresolved source errors and historical proof quality. “All queue rows have a status” does not mean all fields were successfully researched. Never invent missing call times or mark an unobserved field as a verified no-result.
4. **Resolve GitHub Actions failure `39484731640`.** Inspect its annotations, check-suite/job metadata and runner-start details to learn why it failed before its first step. The actual cause is unknown. GitHub file access and Actions runner access are separate. Do not edit workflow permissions, secrets or billing assumptions until the error identifies the cause. If current access cannot expose the details, record exactly what is unavailable; avoid repeating the same launch without new diagnostics.

**Acceptance check:** In three offline examples, correctly choose resume-complete, resume-interrupted-research or start-new-authorized-run; preserve the saved run and make no workflow launch during those checks.

## Group 2 — Repair missing fields at their source and preserve their meaning

Create a field map before coding: definition, unit, period, cutoff, source, missing-value reason, export column and proof needed. A source outage, a genuinely unavailable value, a field-mapping omission and an undefined metric need different remedies.

| Field | Proposed repair | Guard against false values |
|---|---|---|
| **Daily Digest** | Add an offline reviewed-digest input to the existing finish/import step; explicitly select ChatGPT or Gemini. Bind each digest to ticker, run, cutoff, input/source references and file hashes. Validate partial batches and export to both CSVs. Include existing eligible news rows as well as newly added headlines. | Current importer does not accept Daily Digest. Never label ChatGPT text as Gemini output or put a digest in News Title. Keep existing good digest text. Mark headline-only summaries as headline-only. |
| **News Title / news gaps** | Keep per-company searches, verify original issuer/filing/source dates, and record distinct results for confirmed item, searched/no eligible item, source blocked, outside window and technical error. Measure each domain’s usable additions, duplicates and failure rate. | An issuer archive alone cannot prove “no news.” A failed source is not a no-result. Reject unrelated company matches and out-of-window articles. |
| **Earnings Date** | Accept confirmed dates from issuer announcements or equivalent original records; distinguish results release from call date and confirmed from estimated. Retry only after a relevant source or parser repair. | Do not promote an estimate to confirmed, accept a similarly named ticker, or use after-cutoff pages as historical evidence. |
| **Revenue Surprise %** | Pair reported revenue with a consensus estimate for the same period, currency and accounting definition. Preserve proof the estimate existed before the results release and calculate from those values. | Revenue growth is not revenue surprise. Without a pre-release estimate vintage, leave it unavailable. Verify the main/extended CSV mapping. |
| **EPS Growth This Year** | Pair same-basis annual EPS estimates for consecutive fiscal years and save the estimate date/source. | Do not substitute quarterly growth. A zero/negative comparison base makes percentage growth undefined; keep it blank or add a separately named turnaround metric. |
| **LT Debt/Equity** | Divide long-term debt by shareholders’ equity from the same statement period and accounting scope. | Negative equity is valid under the saved definition; zero equity is not a usable denominator. Do not substitute total debt/equity. |
| **Insider Transactions** | Decide whether the intended measure is buys, sells, net value, share change or a vendor percentage and define its window. Audit extended-column definitions and export mapping. If a new metric is wanted, test SEC Form 4 transaction codes, amendments and filing dates with an explicit formula. | Do not copy a vendor estimate until its meaning matches. Filing-based totals are not complete real-time activity. Current connected Financial Datasets requests failed for lack of access/balance, so those calls showed no coverage result. |
| **Institutional Transactions** | Clarify whether this means quarterly position changes or transactions. A possible public-data alternative is comparing the same filer’s reported holdings across two 13F filing periods, after corporate-action checks. | 13F holdings are delayed snapshots, not exact trade records or real-time buying. Current plugin calls did not return data; coverage remains untested. |
| **Trades** | Define “trades” as executions, transaction prints or another specific measure. Use a provider that returns that measure or remove it from required fields. | Volume is not trade count; indicators and backtesting software cannot fill this data gap. |
| **Eight remaining source-error fields** | Make a ticker/field/source/error/retry worksheet; fix only demonstrated access, parser, identity or mapping errors; allow one bounded retry after the repair. | Keep unresolved errors explicitly labeled. No endless repeated searches or fabricated fallback values. |

**Digest import checks:** test offline against a 500-row fixture: both output files, row/order preservation, nonblank value protection, allowed ticker validation, source/cutoff/hash mismatch rejection, missing/duplicate citation handling, after-cutoff rejection, partial acceptance and a provenance report. No provider calls are needed for these checks.

## Group 3 — Improve research sources and make recovery reliable

1. **Measure the RSS collector already in the code.** RSS/Atom parsing, issuer-feed discovery, PRNewswire/GlobeNewswire, caching and bounded fetches already exist. Use saved feed responses first; measure eligible verified stories, duplicates, date quality, issuer-match errors, failures and request/runtime cost. Improve the existing path before installing another parser. Add `feedparser` or BeautifulSoup only for a proven fixture-backed parser gap. Consider ETag/Last-Modified caching where supported.
2. **Resolve Gemini access as its own issue.** Check whether a valid authorized key-backed route is available without exposing secrets. A prompt cannot create a key. A GitHub job-start failure does not prove the Gemini cause. Keep ChatGPT, Gemini and skip as explicit choices; a missing optional digest must not invalidate otherwise valid CSV output.
3. **Prove recovery at interruption points.** Offline exercise stopping after import, during digest batches, before save and during saved-file verification. Reuse a checkpoint only when its input signatures match; save accepted work immediately. Distinguish local GitHub file saving from successful Actions execution.
4. **Only then run an end-to-end test, when separately authorized.** Verify collection → individual web/plugin research → reviewed import → chosen digest provider → both exports → manifest → exact saved-commit readback → final receipt. Include actual field counts, sources, runtime, limits and remaining gaps. Regression tests alone do not prove live access or unattended operation.
5. **Keep daily schedules paused.** Before considering them, demonstrate repeated successful complete sessions, bounded runtime/API usage and interruption recovery. Missing optional items should be reported without discarding valid results.

## Group 4 — Optional improvements after reliability repairs

- **Technical indicators:** calculate only a few named features from saved bars; compare values/warmup to existing calculations and measure out-of-sample value. `ta` is a possible lightweight helper; TA-Lib only if speed/parity is needed. Installing a library does not provide market data.
- **OpenBB / FinNLP:** consider only a specific provider or adapter that fills a named field at acceptable cost, with usable timestamps and coverage. Neither framework alone grants provider access.
- **FinGPT-style sentiment:** later test only on verified text with fixed versions, human-labeled examples and abstention rules. It cannot certify facts or predict momentum on its own.
- **Backtesting:** first preserve date-stamped, as-known universes, fundamentals, news, corporate actions and delisted tickers. Then consider vectorbt for fast signal/portfolio tests; use Backtrader if detailed order lifecycle and stops are needed. Include commissions, liquidity and realistic next-trading-time execution; hold out dates for evaluation.

## Small field trials completed for this plan

Four Luna low agents ran small tests; a GPT-6.1 Sol high agent prepared the worklist. No screener run, CSV import, production edit, dependency install, Gemini call or schedule change occurred.

- **News (4 companies):** DOLE had one original-source result dated Oct 19 inside the Oct 15–19 window. AGO’s latest surfaced item was Oct 14; DCTH’s identified SEC record was from February; FLO’s official recall was Oct 2. Only DOLE met the date/evidence rules in this bounded sample. This is not a broad coverage estimate.
- **Earnings (3 companies):** no eligible, historically confirmed date was accepted. Searches exposed stale, ambiguous or after-cutoff material; the notes explain each rejection.
- **Insider (3 companies):** all Financial Datasets calls failed with provider balance `$0.00`; no data was returned. This tests connector availability, not market coverage.
- **Institutional (3 companies):** AAL returned `Unauthorized`; ABCL and ABEO returned balance `$0.00`. No holdings or report periods were available; coverage remains unknown.

See the linked sample reports in `docs/SCREENER_REVIEW_TRACKER_2026-10-21.md`.
