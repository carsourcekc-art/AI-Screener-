# Current field status — October 9, 2026

This short file is the recovery starting point. It supersedes older unresolved lists. Preserve all previously accepted fields, every working column, frozen prompts and strategy filters. Correct the shared process; never patch ticker values.

## Closed in this pass

- **Quick Ratio:** accepted for daily screening with source exceptions. Current 402-row Finviz comparison: 356 eligible dated candidates, all 356 within the reference's two-decimal rounding. These cover 95.4% of finite reference values. Prefer validated TradingView values; retain existing providers for ineligible candidates.
- **LT Debt/Equity:** accepted for daily screening with source exceptions. 359 eligible dated candidates; 357 match rounding, all 359 within max(0.01, 5%). The two exceptions differ by less than 0.1%. Eligible coverage is 96.0% of finite reference values. All 373 available source ratios match debt/shareholders-equity components. Preserve fallback values when eligibility fails.
- **Trades:** closed from the active backlog as low value. Current strategies do not use it. Preserve the column and behavior; revisit only for a specific strategy use.

The ratio source acceptance is based on a current, date-aligned capture. New production-file population is a separate operational check, not an unresolved source search. Total Debt/Equity and other accepted fields remain unchanged.

## Still active

- **Insider Ownership:** current alternatives do not demonstrate adequate accuracy. Preserve existing values; do not relabel the nonfloat complement as insiders.
- **Institutional Ownership:** tested Nasdaq and Zacks aggregates disagree materially. Complete holdings, dates and denominator scope remain needed; another mismatching provider is not a solution.
- **Insider Transactions % Est:** preserve the existing R18 input and its explicit estimate basis. Exact total ownership-change equivalence remains unverified.
- **Insider amendments / complete histories:** the prefetch rejection above20 filings is now fixed. A complete history may contain up to150 filings, while each pass remains limited to20 new XML requests,20 seconds per issuer and90 seconds per stage. Validated cached documents do not spend the download allowance. A25-document actual-collector test completes over20+5 new requests, then zero; incomplete passes release no totals. A live22-filing index verifies the larger planning path. Batch21 now integrates strictly verified full restatements only after complete whole-window resolution, with no continuation pages. Real filing-family linkage is proved at a historical cutoff; actual current/whole-issuer coverage remains unverified. Partial corrections, amendment chains, histories above150, evictions/access failures and broad daily population remain limits. See batch20.
- **News headline completeness:** deterministic public-feed and issuer-RSS recovery is implemented and live tested from corporate websites. It recovered dated JOE/DSGR releases, with no ticker mappings or daily AI calls. Budget is two shared requests plus at most30 issuer requests, reserved for missing final selections. Existing selected-company enrichment now retains its already returned website for legacy fundamental-cache gaps (batch22), with no extra information calls. Coverage remains limited; next fresh output measures actual recovery.

**Institutional Transactions % Est** is retained as the existing dated holder-sample estimate but moved out of active precision work. No frozen strategy uses it, and tested sources cannot reconstruct complete current/prior aggregate ownership. Reopen when a strategy needs it or a verified general source becomes available. Its values, metadata and column are preserved.

## Operational follow-through

Delayed automatic evening triggers may recover until 23:59 ET on the same completed trading date, with actual capture timestamps. Cron intent prevents a delayed evening event from becoming morning. Morning timing stays unchanged. Immutable snapshots are preserved; no missing morning file is fabricated.

The next actual collection must check ratio selection, insider counts/source flags, headline recovery, the previously added drawdowns, Average Dollar Volume (20D), and ATR %. A reused October 7 file cannot verify these changes. Descriptive coverage reports already run automatically.

Saved implementation: `21fdf941204c987454054594d02b539b6667a927`. GitHub quick verification passed **443 tests +31 subtests** and a bounded live source check. [New daily collection](https://github.com/thedukeryan/AI-Screener-/actions/runs/37899409617) passed code/prompt checks and is collecting at this checkpoint; fresh output is not yet verified.

While that run collects its saved version, batches20/22 passed **464 local tests +31 subtests**, compile checks and eight unchanged frozen prompts. Aggregate cache schema7 requires the new complete-index rules; immutable document-cache schema1 remains reusable. The running job is unaffected and cannot verify later changes; their population check belongs to the next collection using those changes.

Evidence and tests: batches 14–19 and [AUTONOMOUS_PROGRESS_2026-10-09.md](AUTONOMOUS_PROGRESS_2026-10-09.md). No additional daily GPT research is required by these changes.
