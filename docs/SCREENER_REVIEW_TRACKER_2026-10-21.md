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
- Q1 Durable tracking: audit what is actually retained, gaps in suggestion/topic tracking, and safe recovery pointers. PENDING.
- Q2 Tool recommendations: evaluate existing use, additional fields/catalysts, history/backtest limitations, runtime, complexity, license and future uses. PENDING.
- Q3 ChatGPT Daily Digest fallback: assess feasibility and current import support; no digest generation or implementation authorized in this review. PENDING.
- Q4 Search result difference: distinguish data coverage from accuracy, first-pass versus cumulative additions, and proven process problems from inference. PENDING.

## Current saved run facts
500 rows. News115 at baseline; first GPT followup reported7 additions; repaired cumulative additions31, final146. Earnings387 baseline ->429,42added. Financial6added. Total79 unique field additions (News Time follows News Title and is not counted twice). Source-error fields8. Gemini digests0filled,146missing for rows with news. Historical whole-queue independent certification false;314 observation clocks unknown. Strict future source-quality policy tested offline; fresh unattended daily execution remains unproven. Focused code checks139passed. Daily schedules paused.

## Checkpoint
Review in progress. Each agent owns a report; coordinator publishes shared tracker, state and progress. Results and recommendations must be labeled research or tested or implemented; no recommendation may be represented as deployed.
