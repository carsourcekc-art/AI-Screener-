# Insider Transactions live sample — 2026-10-21

**Actual model:** gpt-6-luna, low. **Scope:** three blank main-screener cells, one exact-ticker request each to Financial Datasets `get_insider_trades` (limit 100). No results were imported and no screener files were changed.

## Calls and outcomes

| Ticker | Main `Insider Transactions` | Tool outcome | Matching reviewed-002 extended fields |
|---|---|---|---|
| AAL | blank | Error: “Your current balance is $0.00. Please add more credits to continue using the API.” | `Insider Activity Flag`: Net Insider Selling; 180D buys 0, sells 9; net shares −355,044; net value −$5,669,689.2788; source SEC Form 4; estimated transaction percentage −3.421362%; latest transaction 2026-07-31, sale by Johnson Stephen L. |
| ABCL | blank | Same balance error | `Insider Activity Flag`: Not Verified (research history deferred); 180D metrics and latest transaction fields blank. |
| ABEO | blank | Same balance error | `Insider Activity Flag`: Net Insider Selling; 180D buys 0, sells 24; net shares −368,197; net value −$2,184,643.7387; source SEC Form 4; estimated transaction percentage −5.547409%; latest transaction 2026-09-29, sale by Seshadri Vishwas. |

## Assessment

All three live calls failed before returning records because the connected API balance was $0. No filing dates, owners, transaction types, shares, or transaction values were returned by the live source, so coverage of the saved run’s 180-day window and field completeness cannot be assessed from this sample. The failure is not evidence that the companies had no trades.

The extended export demonstrates existing 180-day research values for AAL and ABEO, and explicitly deferred/unverified history for ABCL. These exported values are not results of the live Financial Datasets calls and do not establish that this provider can fill the main field. Given the failed live retrieval and the need to verify a consistent 180-day definition and transaction basis, this sample does not support responsibly filling `Insider Transactions` from this source. Keep all three main cells blank pending verified, date-bounded records and a defined display calculation.
