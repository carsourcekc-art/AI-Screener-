# Authorized screener setup update — 2026-10-25

## Scope

The user authorized backup, bounded source samples and code updates. No new
500-row source collection, live Gemini call, paid/OpenAI API, credentials or
schedule is authorized by this work. Historical run39392576802 and its outputs
remain immutable. This update prepares one manual ChatGPT start to coordinate
the saved pipeline; active ChatGPT tool/model limits still apply.

## Source pilot findings

Two separate bounded samples were used. News:GRC,NGVT,JOE,VIR,STGW.
Fields:GHM,NGVT,JOE,VIR,STGW. GRC and GHM are different issuers.
See NEWS_SOURCE_PILOT_2026-10-25.md and FIELD_SOURCE_PILOT_2026-10-25.md
for observed values, URL receipts and corrections.
No sampled values were imported to production CSVs.

The preferred routes in docs/RESEARCH_SOURCE_QUALITY.md are per field.
Finviz/MarketBeat are news discovery surfaces with original issuer/SEC/wire
verification. Finviz is compact for numeric RSI/float/ratio leads; TradingView
cross-checks float and leads to some earnings/revenue information. Existing
deterministic collectors/calculations remain. Issuer confirmation and matched
definitions/period/consensus timing govern import. Conflicting JOE earnings,
past calendar dates, wrong-company results, blocked pages and missing proof
remain gaps rather than fabricated values or no-news conclusions.

## Code and coordination changes

- Narrow push request routes reconcile the connector launch gap; the validator
  accepts exactly one newly added request in a request-only commit. Existing
  IDs, authorization flags, saved intent, unfinished-run holds and job dedupe
  remain. Code-only commits do not launch collection.
- Gemini is preferred for missing current-news digests from both source and
  Luna research. Valid existing summaries remain. Fallback review is bound to
  exact staged bytes and same-run evidence; saved success checkpoints preserve
  partial Gemini work before a reviewed Luna fallback.
- Merge reports distinguish not researched, validated searched no-result and
  pending review/retry, with per-field counts. First source errors await the
  bounded repair retry; exhausted failures remain explicit gaps.
- Current prompt defines inspect/source/research/review/digest/publish/deliver,
  automatic <=20-ticker continuation, per-phase checkpoints, bounded repair,
  GitHub pinned readback, final chat CSV download and measured gap counts.
- Historical former-owner job failure is scoped to that run. Current-owner
  Actions, provider free quotas and secret-backed Gemini access are unverified.

## Verification and backup

Verified pre-edit backup: branch `backup/pre-edit-main-37d8732` points to
`37d87326c424a535c8098f7c5980d8f91cf30399`, the exact pre-edit main commit;
source tree `22cef5e526ddff02ed73f0d7340a65021095e6ef`. Root and supervisor
independently read the branch list. This protects Git-tracked files/history;
it does not export secret values, account settings or external artifacts.
Focused offline checks:86 passed (24 request validators,23 parallel research,
24 full-run contracts,7 Gemini resume,8 digest selection); compilation and
workflow YAML parsing passed. Tests include partial Gemini successes restored
before a new Luna review template/import, both exports retaining successes,
malformed/stale checkpoint rejection and distinct researched/no-result versus
unresearched outcomes. No source/provider/Gemini call was made by these tests.
This was a partial local checkout, not the full repository suite. Digest
selection checks used an import-only requests stub that raises on network
calls because requests was not installed locally. Public-page source pilots
are separate web observations, not provider/API or full-run execution.

All15 pre-edit workflow trigger sections were read:dispatch only, no cron.
The update adds only two narrow request-file push routes. This commit contains
no live request and therefore starts no source or finish job. The final tree
and pinned changed bytes must be checked after publication; Git history is the
authority for the actual saved commit.
No fresh live end-to-end run has been performed. The narrow launch route and
Gemini provider access therefore remain live-unproven; schedules remain off.

## Next authorized action

Finish and verify these source/setup changes. A future explicit full-run
request uses docs/RUN_FULL_SCREENER.txt, inspects live state first and continues
the whole saved sequence without routine user continuation. A source-only job
is not the completed combined screener.

