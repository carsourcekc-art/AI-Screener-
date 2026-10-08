# Batch 11: ratio cache recovery

The LT Debt/Equity cache now handles damaged serialized balance sheets through the existing field-specific refresh. A malformed cache no longer aborts the advanced-field cache stage. A recorded unavailable balance sheet clears the LT numeric value and its old reporting period, status and component basis together. Revenue and institutional fields remain intact.

This is a shared process repair, with no ticker overrides, new data requests, financial formula changes or edits to the accepted Total Debt/Equity field.

## Validation

- Malformed cache regression cases cover missing keys, invalid table shape, invalid rows and unsupported input types.
- A missing-table case checks that old `OK` metadata cannot remain beside a missing ratio and that unrelated fields are preserved.
- The actual collector cache stage checks that a damaged ratio cache triggers only the existing ratio refresh, leaves verified institutional data alone and saves the repaired raw balance table.
- Targeted test execution: all 42 tests and 13 source-backed ratio subtests pass. The existing test-class collection warning is unchanged.

## Numeric acceptance

| Field | Decision |
| --- | --- |
| Quick Ratio | Broader provider precision remains deferred. The existing same-period SEC formula is retained; missing inventory is not assumed to mean zero. This batch adds no new comparability evidence. |
| LT Debt/Equity | Cache recovery is completed; next new daily output still needs its population check. Existing dated Yahoo calculation and missing-only SEC fallback remain intact. Precision is not newly accepted. |
| Total Debt/Equity | Previously accepted for broad screening. Remains closed and unchanged. |

No numerical completion is claimed from passing process tests alone. The existing 13-source Quick Ratio fixture checks remain the relevant limited source sample; this batch does not repeat the prior full-universe mismatch comparison.
