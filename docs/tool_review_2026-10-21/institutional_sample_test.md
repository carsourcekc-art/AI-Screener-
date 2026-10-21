# Institutional Transactions sample test — 2026-10-21

## Scope and schema

Tested only the requested sample tickers AAL, ABCL, and ABEO using Financial Datasets `get_institutional_holdings`. Its schema supports `ticker`, `report_period_gte`, `report_period_lte`, and `limit`; it describes ticker mode as listing institutional filers holding that security, with filer CIK/name per position. The query asked for report periods from 2026-03-31 through 2026-06-30 (two quarter-ends), limit 200 per ticker.

## Live receipts

- AAL: `Error fetching institutional holdings for AAL: Unauthorized`
- ABCL: `Error fetching institutional holdings for ABCL: Your current balance is $0.00. Please add more credits to continue using the API.`
- ABEO: `Error fetching institutional holdings for ABEO: Your current balance is $0.00. Please add more credits to continue using the API.`

No holdings rows, report dates, or filing dates were returned. Consequently, this live sample establishes no coverage for the three tickers and cannot verify whether changed 13F positions can be mapped into a buy/sell/ownership-change field.

## Assessment

The requested change field is conceptually possible only after matching positions for the same filer/security across at least two report-period snapshots: compare reported share counts, directionally label increased/decreased/unchanged reported shares, and optionally calculate a change in reported position size. Presence/absence alone can suggest a new or exited reported position, but must account for incomplete reporting/coverage. A 13F snapshot is a delayed, quarterly disclosure of report-date holdings, so this is not a timely transaction feed and does not establish exact trade dates or intent. No mapping recommendation can be validated against this sample because the API calls failed before returning data.
