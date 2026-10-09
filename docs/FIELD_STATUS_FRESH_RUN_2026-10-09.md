# Field status after first fresh collection — October 9, 2026

This report updates earlier checkpoints that said collection was still running. It records observed population, not new accuracy acceptance.

## Closed source work

Quick Ratio and LT Debt/Equity remain accepted with previously documented exceptions. The new October8 evening file has375 rows: Quick Ratio358 populated; LT Debt/Equity345 populated. Current-file blanks alone do not reopen accepted accuracy work.

## Completed processes; remaining limitations

- Insider history planning now supports150 records while preserving20 new XML requests per issuer and existing time limits; verified documents accumulate between runs. This source-limit fix is implemented/tested, not proof of populated current insider totals.
- Strict full-restatement reconciliation is implemented/tested. Partial corrections and complex chains remain unresolved.
- Deterministic issuer-news recovery and reuse of already fetched company websites are implemented/tested. Complete headline coverage is unresolved.
- Trades precision and Institutional Transactions % Est precision are deprioritized. Working columns/values and strategy behavior are preserved.

## Observed new-file coverage

Source: data/snapshots/evening/2026-10-08_evening_full.csv,375 rows,361 columns, SHA2560e14f469018f36fdfe485f4da71b150c5f5e4010e5070a35b605446242e225b5.

| Field | Populated |
| --- | ---: |
| Maximum Drawdown (20D) |375/375|
| Maximum Drawdown (63D) |375/375|
| Maximum Drawdown (126D) |372/375|
| Average Dollar Volume (20D) |375/375|
| ATR % |375/375|
| Quick Ratio |358/375|
| LT Debt/Equity |345/375|
| Total Debt/Equity |241/375|
| Insider Ownership |266/375|
| Institutional Ownership |266/375|
| Insider Transactions % Est |0/375|
| Insider Buy Count 180D |0/375|
| Insider Sell Count 180D |0/375|
| Insider Buy Shares 180D |0/375|
| Insider Sell Shares 180D |0/375|
| Insider Net Shares 180D |0/375|
| Insider Buy Value 180D |0/375|
| Insider Sell Value 180D |0/375|
| Insider Net Value 180D |0/375|
| Latest Insider Transaction Date |0/375|
| Latest Insider Transaction Type |0/375|
| Latest Insider Name |0/375|
| Latest Insider Relation |0/375|
| News Title |11/375|
| News Title 2 |4/375|
| News Title 3 |4/375|
| Institutional Transactions % Est |0/375|
| All-Time High (five-year definition) |0/375|
| All-Time Low (five-year definition) |0/375|
| All-Time High Date (five-year definition) |0/375|
| All-Time Low Date (five-year definition) |0/375|
| From All-Time High % (five-year definition) |0/375|
| From All-Time Low % (five-year definition) |0/375|

Source accuracy and completeness remain separate from population. The three missing126D drawdowns have not been diagnosed; do not assume why they are missing. Empty enrichment/intermediate columns are not equivalent to missing final canonical fields. Existing metadata columns are not proof of recovered numerical values.

## What still needs solutions

Insider Ownership accuracy; Institutional Ownership accuracy; Insider Transactions % Est equivalence; complex/partial amendments and complete current issuer histories; News Title/2/3 coverage and corresponding dated links. Existing estimates are preserved.

New operational gaps: all current SEC insider aggregates are blank with the generic unavailable/unparsed flag; all current five-year high/low outputs are blank; Total Debt/Equity filled241/375. These require inspecting the shared runtime/output path. Accepted definitions and working historical calculations stay closed; do not return to all-history extremes, per-ticker fixes or repeated ratio source comparisons.

Priority: diagnose final-file insider and five-year output failures, then repair shared news recovery, then tackle ownership accuracy only with genuinely new evidence. Retain the low-value Trades and institutional-transactions decisions.

## Run verification

Original run37899409617 completed successfully and produced a genuinely new October8 snapshot; its checkout was implementation21fdf941204c987454054594d02b539b6667a927. It predates batches20/21/22 and cannot verify their new population.

Latest Quick Verification37903551560 passed499 tests+31subtests and the bounded live source check returned source_errors: []. That check's older comparison session is not current Finviz proof. Latest-code Daily run37903551470 is in progress at this status check; an immutable snapshot replay would not verify latest-code population.

Evidence: outputs/field_coverage/evening/2026-10-08/37899409617.json and direct inspection of the final canonical CSV columns. No production code or archived snapshot was changed during this status check.
