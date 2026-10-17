# Latest continuation — October 17, 2026

Read [ChatGPT trial](CHATGPT_SUPPLEMENT_TEST_2026-10-17.md) and SCREENER_STATE.json first. A reviewed copy adds9 news and4 earnings-event dates to the October15 baseline; it is not a new live screener run. Accepted ratio, insider, four-hour and five-year methods below remain in force. All automatic runs stay paused.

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

## Latest completed process repairs — batches23–25

Saved code: `5480b1a506347a3dce02563f4c794c59a2ccc0ca`.
GitHub Daily37965210118 and Quick37965210141 both passed **574 tests +31
subtests**. All three bounded runner SEC probes returned HTTP200/verified data.
Daily correctly reused the existing immutable October8 file. That verifies the
save/reuse process; it does not prove new field population.

- Queued jobs refresh latest saved main before collecting. The demonstrated
  duplicate-output save conflict is fixed; existing snapshots stay immutable.
- Malformed CIK caches and failed insider aggregates no longer prevent retries.
  Failure flags now distinguish mapping, access, parsing and time budgets.
- All root SEC requests share one8-starts/second gate. Verified late XML is saved
  for the next pass while incomplete histories keep numerical totals blank.
- Missing current five-year histories receive one bounded late recovery pass,
  preserving their accepted five-year definition and working values.

A live cold insider check saved nine verified XMLs across three issuers; their
histories remained incomplete. The live25-symbol Yahoo recovery remained
rate-limited with zero recovery. These source availability problems stay open.
The original375 generic insider failures do not prove a single cause.

## Next checks

Inspect the next genuinely new collection made with the saved code. Check
five-year high/low values/dates, complete insider totals and explicit failure
flags, news recovery, and Total Debt/Equity coverage. Original October8 coverage:
Quick Ratio358/375; LT Debt/Equity345/375; Total Debt/Equity241/375. These are
operational checks; accepted source accuracy stays accepted.

Use **CONTINUE_HERE_2026-10-09.md** for exact commits, successful runs, evidence,
and next steps. Older batch documents are historical evidence, not new backlog.
