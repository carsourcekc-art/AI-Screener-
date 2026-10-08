# Finviz comparison — October 7 saved snapshot, received October 8 UTC

Read-only evidence review. No fields, providers, filters, strategies or immutable snapshots changed. Accepted fields retain their acceptance; optional mismatches are parked.

Inputs:
- User upload: 107Smuni.csv, 297 rows, 72 columns. SHA256 5b4a574a004a0b2015d78d4f5265494a800c01e59655d34823f0d621a0c8100a.
- Repository snapshot: data/snapshots/evening/2026-10-07_evening_full.csv, 289 rows, blob 1318dfc3a604f20549a788b8072528d642d97951. SHA256 88e6ed393dcf62b76865d87146334b9d76f88e3756bb78005414df7930272789.
- Normalized ticker overlap: 283, no duplicate normalized keys. Missing values were not inferred. Upload shares float is millions; saved values are absolute shares. Percentage strings compare in percentage points.

Tolerances were fixed before running this comparison. They describe this audit; they are not new universal acceptance rules.

| Field | Paired | Within tolerance | Outside tolerance | Missing in either matched file | Tolerance |
|---|---:|---:|---:|---:|---|
| Quick Ratio | 269 | 67 | 202 | 14 | Greater of 0.005 absolute or 5% of upload magnitude |
| Total Debt/Equity | 253 | 212 | 41 | 30 | Greater of 0.005 absolute or 5% of upload magnitude |
| LT Debt/Equity | 24 | 8 | 16 | 259 | Greater of 0.005 absolute or 5% of upload magnitude |
| Float % | 280 | 232 | 48 | 3 | 0.5 percentage point |
| Performance (4 Hours) | 276 | 18 | 258 | 7 | 0.10 percentage point |
| Shares Float | 283 | 280 | 3 | 0 | Greater of 1,000 shares or 1%, after millions conversion |
| Price | 283 | 283 | 0 | 0 | Equal after rounding to cents |

Decisions:
- Shares Float remains accepted. This sample supports that decision; no minority-ticker tuning.
- Quick Ratio remains parked: saved-minus-upload median -0.136, median absolute difference 0.144, saved lower for 202/269 pairs.
- Total Debt/Equity, LT Debt/Equity and Float % remain parked. Useful working values are preserved; current optional status does not mean useless for all future strategies.
- Shares Outstanding is not in the upload; no direct accuracy verdict.
- Four-hour performance needs a general definition/window investigation because active strategies use it. The saved baseline/endpoint/status checks passed earlier, but these did not establish Finviz equivalence. Median absolute difference in this sample is 0.7882 percentage point. Equal close prices suggest checking baseline/window first; this is an inference, not an identified cause.
- Market Cap was excluded from revalidation because the user already accepted it for stock selection.

Limitations: the upload does not supply capture timestamps or four-hour baseline/endpoint definitions. Differences alone cannot identify which calculation is wrong. Finviz's public screener help defines standard daily performance periods but does not specify the four-hour baseline in the inspected section. No new providers were queried for this comparison, no individual ticker values were changed, and no new accuracy locks were invented.

Next: obtain comparable four-hour timing/definition evidence or enough historical bars to test a general competing definition. Do not chase the optional financial ratios before completing the archive/settings work.
