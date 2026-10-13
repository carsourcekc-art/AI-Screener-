# Current verification checkpoint

First code commit 61e965cc58d5a628db85a23050454bf57299a7ea passed all three GitHub checks. The cold source job 38360060575 completed seven of eight insider histories; only LYTS amendments remained unverified. SEC made 102 actual calls, all completed, no errors/timeouts, with 92 warm-up XML saves. Ownership percentage was not supplied as current data and remains unvalidated. News made 115 hops, 113 completed, ten HTTP errors, two worker errors and zero verified fresh articles for thirty companies. This is a negative coverage result, not a complete solution.

The final update verifies the real collector launch directory, clears expired cached catalyst flags, retains larger existing counts with an explicit minimum-count basis, and preserves Co when it belongs to the company brand. Workspace access disconnected after the first code and evidence were saved; the remaining edits are recovered from cached source and verified directly through GitHub. No unobserved local test result is claimed. Final GitHub results will be appended after completion.

New individual diagnostic field: News Count Basis — labels the observed count as a minimum instead of claiming complete market coverage. Existing five diagnostic fields are described below. Publication cutoff and actual observation time remain separate.

# News and insider connections — October 13, 2026

The tested pieces are now connected to the regular evening collector. **This is a code and reliability improvement, not a claim that fresh-news coverage or the insider percentage field is solved.** Existing Yahoo news remains an additive fallback; the unproven keyless combination does not replace it.

## What changed

- Every current filtered stock gets the new issuer/wire/rolling-news check, including stocks with valid saved articles. Research-only names no longer spend Yahoo news requests. Legacy Yahoo news has a five-minute stage allowance; new keyless collection has an eight-minute allowance and explicit request limits.
- Verified articles persist across days, retaining up to three distinct recent titles, original publisher URLs and original publication dates. Discovery of newer news still runs. No updated-date substitution, Google redirect counted as publisher URL, or invented no-news zero.
- Issuer pages and advertised feed/press links are reused in a persistent endpoint registry. The first cold run can still miss pages or reach its limit; observed feeds are not a complete four-day news search.
- SEC work warms one missing filing per issuer visit, rotates among pending issuers, saves each verified XML/index/manifest and reuses the same cutoff-specific index for aggregation. Main warm-up is three minutes/100 attempts; aggregate work has a separate 90-second allowance, two workers, and the same bounded transport.
- Same-day SEC acceptance times are checked with explicit timezones. Later filings are excluded; uncertain same-day availability stays missing. Existing amendment validation and percentage definitions remain intact.
- Verified raw filing retention is 210 days with 512 MiB/20,000-file limits. Capacity eviction still forces revalidation; a partial cache is never a complete aggregate.
- Real HTTP requests run in killable child processes, with eight-second maximum wall limits, request caps, pacing, response size limits and source failure stops. No hidden retries. Ordinary environment proxy configuration is honored without rotation.
- Whole evening collection has a 30-second supervision heartbeat, real task progress, a three-minute stall limit and a 165-minute outer collector limit. Repeated warnings do not count as completed work. Completed checkpoints survive; the workflow no longer restarts the entire long run twice.
- Code pushes obey the actual collection window instead of forcing an overnight prior-date collection. Morning/evening separation, immutable files and frozen strategies are preserved.

## Actual local results

Full suite: **662 passed and 31 subtests passed**; all eight frozen prompt files verified. Tests include crash/resume, future and stale articles, wrong issuers, dateModified rejection, same-day filings, request limits, real hung child/descendant termination and a warning loop that does not count as progress. Local package versions stayed within the project's pandas/numpy bounds. No new production library dependency was required.

The current-source pilot used 30 real prior screened-company identities, with a new current cutoff. Archived membership is diagnostic input, not a historical fundamentals or performance snapshot. News attempted 35 actual HTTP hops: 31 completed, four wall timeouts, one HTTP error. It returned **zero automatically verified fresh company articles**. Six records had only an observed-source no-match; 24 were limited/failed. Therefore broad news coverage is still insufficient. Existing working news is retained while the new components are supplementary.

Separate known-URL controls recovered original dates for Simply Wall St, MarketBeat and Business Wire. A real Investing.com control exposed a scheme-less page identity; its parser was repaired and the actual article rechecked successfully. The stale Stocktwits control was corrected to the intended issuer and its February original date rejected by the four-day gate. As the cutoff moved into October 13, the October 9 early-morning Ingevity story aged outside the exact four-day interval. These are extraction controls, not incremental discovery coverage.

Initial insider pass: **four of eight complete histories**, including two verified quiet histories. GRC/NGVT used existing verified raw XML, so do not call this cold-universe coverage. Three cold histories remained partial and LYTS remained blocked by amendment linkage. Warm-up saved 13 new XML documents. The complete warm trade totals matched the earlier independent 30-document reconciliation. Ownership percentage was deliberately omitted from this diagnostic; no current percentage accuracy or repaired ownership denominator is claimed.

The first two pilot attempts failed locally before network access because of worker import/DNS compatibility. Both were diagnosed, repaired and preserved in evidence. They are not provider outages. Process cleanup tests initially inspected unrelated host-namespace process IDs; tests now record actual process identity and still reject genuinely live children. The corrected previously failing check passed six concurrent runs.

An additional bounded insider-only resume test and GitHub connection job are recorded separately when complete. Do not infer their success from this initial checkpoint.

## New individual diagnostic columns

| Exact field | Meaning |
|---|---|
| News Keyless Status | Checked, partial, failed or not checked for this source combination |
| News Coverage Scope | Explicitly limited to observed sources |
| News Keyless Pending | Candidate source work not completed within limits |
| News Publication Cutoff UTC | Latest allowed original publication time |
| News Enriched At UTC | Actual time this diagnostic enrichment was collected |

These describe availability. They do not alter frozen strategy rules or turn missing data into zero. Publication cutoff and collection time are separate; later collection cannot be inserted into an older frozen snapshot.

## Evidence and next action

- `docs/evidence/keyless_connection_regression_2026-10-13.txt`: full regression result.
- `docs/evidence/keyless_connection_live_2026-10-13.json`: actual current-source sample, timings, statuses and aggregate rows.
- `docs/evidence/keyless_article_verifier_followup_2026-10-13.json`: actual parser correction and stale control.
- `docs/evidence/keyless_connection_initial_failure_2026-10-13.json` and `keyless_connection_dns_failure_2026-10-13.json`: preserved failed attempts.
- `docs/evidence/insider_connection_regression_2026-10-13.json`: focused history/catch-up tests.
- `scripts/verify_keyless_connection.py`: reusable bounded diagnostic; `--resume-from` repeats insiders at the saved cutoff without repeating news.
- `.github/workflows/keyless-connection-check.yml`: isolated cold-cache GitHub pilot, saves evidence, never writes production snapshots. Green code checks alone do not prove news coverage; access failure exits nonzero while preserving its report.

Next: verify the GitHub pilot, continue bounded raw-history catch-up, resolve real amendment families and compatible ownership separately, then measure a genuinely new full scheduled snapshot. News needs a discovery source returning usable original links; adding more article extractors will not fix the zero-discovery result. A targeted FreeNewsAPI.io/Massive account test remains a next candidate requiring secure keys; no vendor adapter or account entitlement is assumed installed. The source inventory and all alternatives remain in `NEWS_SOURCE_SHORTLIST_2026-10-12.md`. Three distinct fresh scheduled sessions are still required before claiming daily reliability.
