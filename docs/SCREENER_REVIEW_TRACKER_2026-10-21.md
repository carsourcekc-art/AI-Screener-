# Screener tool review and question tracker — 2026-10-21

## Current user goal and authorized scope
Build a reliable repeatable screener/prompt system. Current request is research, saved-progress audit, Daily Digest fallback assessment, and explanation of different research results. Review tools and perform only small tests if useful. No fresh screener run, no old-run research rerun, no production integration, no paid provider calls, no new Gemini calls, no workflow launches, no enabling schedules.

## Recovery entry point
Read this file, docs/SCREENER_STATE.json, docs/SCREENER_PROGRESS.jsonl, AGENTS.md, and docs/SCREENER_RECOVERY.md. Then read the five reports below. Preserve completed outputs at outputs/research/2026-10-19/39392576802/chatgpt/reviewed-002 and receipt outputs/research/full_runs/39392576802.json. Source collection must not be repeated to finish or explain this saved run.

## Assignments
| Agent | Actual selected model | Scope | Saved report |
|---|---|---|---|
| platform_indicators_review | gpt-6-luna low | OpenBB, pandas-ta, alternative ta, TA-Lib | docs/tool_review_2026-10-21/platform_indicators.md |
| news_ai_review | gpt-6-luna low | BeautifulSoup4, feedparser, FinNLP, inferred FinGPT | docs/tool_review_2026-10-21/news_ai.md |
| backtesting_review | gpt-6-luna low | vectorbt and Backtrader | docs/tool_review_2026-10-21/backtesting.md |
| continuity_digest_audit | gpt-6.1-sol high | Durable records and ChatGPT Daily Digest fallback | docs/tool_review_2026-10-21/continuity_digest.md |
| research_difference_audit | gpt-6-luna low | Original versus repaired searches using saved evidence | docs/tool_review_2026-10-21/research_difference.md |

The numbered list omitted product names. Prior context identifies OpenBB, pandas-ta, TA-Lib, BeautifulSoup4, feedparser, vectorbt, Backtrader, FinNLP. Row2 describes an alternative to pandas-ta, so ta is reviewed too. Row9 is treated as FinGPT as an explicit inference.

## Questions and decisions
- Q1 Durable tracking: COMPLETE. Extensive state/receipts/tests exist; exhaustive earlier-chat retention cannot be certified. This index now records every topic in this request with explicit status and report links.
- Q2 Tool recommendations: COMPLETE as documentation/source inspection; no integrations or performance benchmarks were executed.
- Q3 ChatGPT Daily Digest fallback: ASSESSMENT COMPLETE. Feasible in conversation without Gemini/API; existing importer cannot accept Daily Digest. Validated offline digest artifact/import option remains PROPOSED, not implemented.
- Q4 Search result difference: COMPLETE from saved evidence. Earlier narrow source checks and mixed field reasons plus weak receipts/completion counters undermined follow-up; repair used individual discovery, original sources and corrected earnings classification. No causal model comparison established.

## Current saved run facts
500 rows. News115 at baseline; first GPT followup reported7 additions; repaired cumulative additions31, final146. Earnings387 baseline ->429,42added. Financial6added. Total79 unique field additions (News Time follows News Title and is not counted twice). Source-error fields8. Gemini digests0filled,146missing for rows with news. Historical whole-queue independent certification false;314 observation clocks unknown. Strict future source-quality policy tested offline; fresh unattended daily execution remains unproven. Focused code checks139passed. Daily schedules paused.

## Checkpoint
Review complete. All five reports published with this index, shared state and progress. All recommendations below are PROPOSED; no production code, screener data or schedule changes were made. Dependency availability inspections ran; candidate-engine tests did not run because packages/pytest were absent. Prior139 focused tests are historical run-repair validation, not tests of these proposed integrations.

## Tool decisions and useful future features
| Tool/category | Existing use | Recommendation and potential fields/features | Status |
|---|---|---|---|
| OpenBB | Not declared in inspected manifests; no integration found in inspected code | Useful provider integration for financial statements, prices, filings and estimates only when a selected underlying provider offers missing data economically. Does not itself fix missing transaction/trades fields or provide unbiased history. Larger integration; defer. | PROPOSED / DEFER |
| ta and pandas-ta | Neither declared; existing pandas/numpy calculations already supply many indicators | If a concrete feature is wanted, evaluate ta for moving-average convergence/divergence, directional trend strength, Bollinger/Donchian breakout and volume-flow features from existing bars. Current pandas-ta is beta and requires Python>=3.12 versus project>=3.11; verify exact provenance/version before adoption. | PROPOSED / OPTIONAL |
| TA-Lib | Not declared in inspected manifests | Optional fast/parity calculations and candlestick patterns; verify formulas/warmup and binary compatibility. Do not add just to duplicate existing indicators. | PROPOSED / OPTIONAL |
| BeautifulSoup4 | Not declared. Existing collector already uses HTMLParser | Only consider when a real HTML extraction gap is measured; support issuer releases, earnings notices and catalysts using existing bounded client. Not a data source or block bypass. | PROPOSED / DEFER |
| feedparser | Not declared. RSS/Atom ingestion ALREADY IMPLEMENTED with ElementTree | First improve/measure existing source registry, issuer-feed discovery and cache. Add this parser only for demonstrated feed/date-format gaps; conditional requests may reduce unchanged downloads. No feed creates exhaustive coverage. | PROPOSED / EXTEND EXISTING FIRST |
| vectorbt | Not declared in inspected manifests | First future candidate for fast signal/parameter backtesting and portfolio statistics, separate from daily collection. Needs historical as-known inputs and universe, costs and executable timing. | PROPOSED / FUTURE RESEARCH |
| Backtrader | Not declared in inspected manifests | Future alternative for order lifecycle, stops, commissions, cash and portfolio simulation. Evaluate only if that simulation detail is needed. | PROPOSED / FUTURE RESEARCH |
| FinNLP | Not declared in inspected manifests | Mine selected source adapters for filings/news, checking each source cost/availability first. Do not adopt whole framework for bulk scraping. | PROPOSED / DEFER |
| FinGPT (inferred row9) | Not declared in inspected manifests | Future sentiment/event classifier on verified text; training/inference compute and factual evaluation required. Not a news feed or guaranteed momentum predictor. | PROPOSED / DEFER |

Already present in pinned collectors/news_sources.py: PRNewswire/GlobeNewswire public RSS, shared per-stage caching, RSS/Atom parsing through ElementTree, HTMLParser issuer-feed discovery and bounded request controls. This review read the real GitHub file, rather than assuming a partial local checkout was the full repository.

## Priority order for future implementation (not started)
1. Add a reviewed ChatGPT Daily Digest input to the existing completion path, selecting Gemini or ChatGPT explicitly; source/cutoff/hash provenance, known tickers, preserved existing text, separate acceptance/rejection and both export files. Do not mislabel ChatGPT as Gemini or disguise digest text as News Title.
2. Improve existing feed/source coverage using measured per-domain success, issuer identity, dates and accepted additions, not just successful HTTP responses. Cache unchanged feeds and stop restricted routes.
3. Repair concrete missing-data definitions/providers and extended-to-main exports. Indicators/backtest engines do not supply Insider Transactions, Institutional Transactions or Trades data. The extended file has some transaction estimates while main fields are empty; definitions/mappings require separate investigation before copying.
4. Consider only a few approved new technical features calculated from saved bars; measure added predictive value out of sample. No package alone proves momentum prediction.
5. Build immutable daily history and a future backtest lab. An engine is not a reliable historical dataset: require date-specific universe including delistings, as-known fundamentals/news, corporate actions, costs and next-executable-time rules.

## Answers preserved for future conversations
- Tracking: run IDs, saved evidence, original sources, accepted/rejected imports, changes and test reports are retained. Not every past chat idea can be certified. This current request and all nine tool categories are now explicitly indexed here. New conversations must read the records; they do not automatically inherit all chat text.
- Daily Digest: YES ChatGPT can write it from available verified source facts and import into the CSV through a proposed dedicated validation route. Current code does NOT yet support that offline digest input. Headline-only summaries must be labeled headline-only; article verification cannot be claimed when text was not read. No146-digest generation started.
- First versus second: same saved stock universe and cutoff;115 source news,7 initially reported GPT additions,31 cumulative accepted GPT additions in reviewed result. Difference24 is arithmetic, not a second batch of31. Source checks and earnings definitions improved; old incomplete receipts prevent a universal accuracy or model-quality conclusion. Original LTGO News reason included irrelevant product-revenue-definition language after issuer-archive-only check.87 original Earnings Date outcomes were marked unsupported;80 were specifically rechecked in recovery. Optional source failures must remain separate from no-result.
- Resource scope this review: five actual agents (four Luna low, one Sol high), official documentation browsing, read-only repository/source inspections and documentation/checkpoint GitHub writes. Zero fresh screener runs, zero market-provider API calls, zero Gemini/OpenAI API calls, zero new dependency installs. No production integration, no schedule activation. No new backtest or candidate-package runtime benchmark executed.

## Resume message
Use thedukeryan/AI-Screener-. Read AGENTS.md, docs/SCREENER_STATE.json and docs/SCREENER_REVIEW_TRACKER_2026-10-21.md plus linked reports. Continue only the task I request. Preserve run39392576802 and its verified outputs; do not repeat collection, research or digest generation merely to recover context. Keep daily schedules paused. Clearly distinguish proposed, implemented and tested work.


## Grouped repair plan and bounded field trials — COMPLETE

The GPT-6.1 Sol high repair worklist is saved at `docs/SCREENER_REPAIR_WORKLIST_2026-10-21.md`. It groups recommended work into (1) prompt/resume/GitHub start reliability, (2) field-specific repairs, (3) source measurement and recovery, and (4) optional indicators and backtesting. Recommendations only; no production edits or full run were made.

Small tests used four explicitly selected GPT-6-Luna low agents and one GPT-6.1 Sol high agent. No CSV/imports, full run, dependency install, Gemini call, workflow launch or schedule change. Reports:
- News: `docs/tool_review_2026-10-21/news_sample_test.md` — one eligible DOLE item; AGO/DCTH/FLO did not meet the window/evidence checks.
- Earnings: `docs/tool_review_2026-10-21/earnings_sample_test.md` — 0/3 accepted; ambiguous, stale or after-cutoff evidence.
- Insider: `docs/tool_review_2026-10-21/insider_sample_test.md` — 0/3 provider responses; balance was $0.00, so coverage was not tested.
- Institutional: `docs/tool_review_2026-10-21/institutional_sample_test.md` — AAL unauthorized; ABCL/ABEO balance $0.00. Coverage remains unknown.

Interpretation: the public web sample found a single supported addition in a four-company sample. The connected financial-data plugin could not return the insider/institutional data because access/balance errors blocked the calls; those failures do not establish that records are absent.


## News/history and finishing implementation — 2026-10-21

User-authorized implementation complete and checked offline. See `docs/NEWS_HISTORY_AND_FINISH_REPAIR_2026-10-21.md` for exact columns, code behavior, review-template workflow and941tests/125subtests passed. Current news0–7days; separate2w8–14,3w15–21,4w22–28; each headline/date/age exported. Historical run39392576802 is unchanged. ChatGPT digest import is now IMPLEMENTED and OFFLINE TESTED (this supersedes earlier proposed-only statements). Four Sol high engineering agents and one Luna low prompt agent were used; no full run, market-provider/Gemini call or workflow launch. Daily schedules paused.

The GitHub job-start failure is now DIAGNOSED: signed-in run UI explicitly reported failed recent account payments or spending limit. Exact condition remains unknown; account resolution is still required. See `docs/diagnostics/GITHUB_READINESS_2026-10-21.md`. File saving and local finish are available. Other financial/provider field repairs and optional backtesting proposals remain pending. Offline success does not certify new full live runs or unattended scheduling.
