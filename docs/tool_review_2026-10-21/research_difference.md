# Research difference audit — 2026-10-21

## Finding

The saved record supports a process diagnosis, not a model-quality comparison. The first pass reported 430 tickers and 813 queued fields as terminal, but those are completion counters. They do not establish that every field was searched deeply or accurately. The repair phase used a narrower, explicit procedure, added durable receipts, and corrected outcome classification. That difference in method and observability is the strongest explanation available for the better documented recovery; the artifacts do not isolate a causal model effect.

The starting news coverage was 115/500, leaving 385 blank News fields. The original GPT follow-up added 7 News values, leaving 378 blank; it also reported 813 queued fields across 430 tickers. Its retained output did not provide reliable per-call receipts, actual observation times, or enough query/source detail to verify broad individual discovery. Do not infer a news accuracy rate from those counts. The prior Luna trial reused the same 20 tickers in both passes, so its “9/20” cannot be treated as 60 unique stocks.

The approved cumulative output is 146 News values (31 added to baseline 115), 429 earnings dates (42 added to baseline 387), and six financial values (one Revenue Surprise and five LT Debt/Equity), for 79 total additions. The recovery rechecked 378 News fields and 80 earnings fields that had been incorrectly marked unsupported. These are recheck and fill counts, not accuracy rates. The 24 difference between 31 cumulative News additions and 7 initial additions is arithmetic, contingent on the original seven remaining retained; it is not a separately sourced timing or recovery-count claim. Keep baseline, cumulative, and incremental figures distinct.

## What the saved evidence says went wrong

- **Search scope and shortcuts.** Current source-quality rules require broad discovery with an individual company query; a query listing multiple tickers is insufficient. A concrete original-log example is LTGO News Title: the query was “LTGO ... news releases Oct 15–19,” the only recorded source was the issuer releases page, and the reason also cited the biotech having no operating product revenue for the screen definition. This is a narrow issuer-only route with irrelevant financial rationale attached to a News outcome. The log does not retain raw receipts or prove the frequency of this pattern across tickers. An issuer archive alone cannot establish that no company news exists.
- **Field contamination.** The original saved log records 87 Earnings Date fields as `unsupported_definition`, while the repair rechecked 80 wrongly undefined earnings fields. That is a concrete classification defect. The LTGO News example above also shows an unrelated financial rationale in a News outcome. These examples establish specific defects, not their queue-wide frequency. A definition mismatch belongs to its financial field; it cannot establish a News result.
- **Weak historical observability.** The recovery diagnostic records 314 historical attempts with unknown actual observation times, missing per-call receipts, and legacy outcomes that remain claims. It also notes the historical plugin-call totals are unverified. This limits auditability even where later receipts support a real recheck.
- **Restricted-route repetition.** The research-quality documentation records 22 historical restricted Fly calls. This is a preserved historical claim, not an independently verified count. The current rule is to stop that route after a restricted response, use public alternatives, and avoid repeating the same premium call across batches.
- **Incomplete operational discipline.** A terminal queue status was allowed to stand in for evidence quality; the recovery then had to revisit 378 News fields and 80 earnings classifications. The current saved procedure makes immutable <=20-ticker worker chunks, genuine individual searches, actual receipt IDs, bounded retries, and separate pending/accepted/terminal counts explicit.

## Why recovery is more defensible

The recovery record has a named 378-News/80-earnings recheck, actual query/source observations in worker checkpoints, corrected schema/outcome handling, a reconciliation ledger, source-health metrics, and explicit residual gaps. It records 620 measured checks (396 searches, 223 opens, one plugin; six restricted and one error), 79 accepted field additions, and 314 historical observation times still unknown. It also records eight unresolved source errors and explicitly declines whole-queue independent certification. One Alpha Vantage request returned a premium/rate-limit error; the saved diagnostic says public web work continued. This is stronger evidence of controlled execution, while still bounded and incomplete.

The preserved early “20-stock” comparison and later same-20-ticker Luna trial (9/20) are not an apples-to-apples model benchmark. No inference that GPT-6 Luna outperformed another model is warranted. The task instruction records the actual model for the recovery as GPT-6 Luna low; the initial model attribution is historical and not supported by complete raw execution receipts.

## Durable recommendations

1. Enforce the documented protocol before any run: one issuer-specific discovery query per company; a distinct relevant dated route for no-news outcomes; original-source verification for candidates; retain unresolved, blocked, outside-window, and no-data states separately.
2. Validate field/outcome compatibility at checkpoint time. A financial `unsupported_definition` cannot close a News field; an unconfirmed estimated earnings date cannot become a confirmed event.
3. Make each source check a first-class receipt with ticker, field, tool, action, route, exact query or URL, status, receipt reference, findings, and actual observation-time semantics. Never backfill missing fetch times from save times or reconstruct receipts from a ticker list.
4. Stop a restricted/authentication/premium tool route after its first restriction and share that state across workers. Do not repeat the historical Fly pattern; public alternatives remain available.
5. Report baseline values, accepted additions, cumulative totals, recheck counts, queue outcomes, and accuracy/certification status as separate measures. Label completion counters as completion only.
6. Preserve historical uncertainty, raw worker notes, and unresolved candidates. A repair can increase confidence for the rows it rechecked without certifying unrechecked legacy rows.

## Evidence boundary

Reviewed `AGENTS.md`, `docs/RESEARCH_SOURCE_QUALITY.md`, `docs/SCREENER_RECOVERY.md`, `docs/diagnostics/RESEARCH_RECOVERY_2026-10-21.json`, the saved queue, original and reviewed research logs, repair plans/checkpoints, reconciliation, merged evidence, source-health report, and completion receipt. No provider calls, searches, reruns, or production writes were made. The 22 Fly calls and 314 unknown historical clocks remain explicit historical uncertainty.
