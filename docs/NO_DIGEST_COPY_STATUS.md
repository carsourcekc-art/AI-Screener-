# Existing screener copy correction

Extra changes from the first copy have been reverted to source commit
1a8c47e8119407f59e19c6eb581f708427945ce9.

The copy uses the existing digest switch, with gemini_digest defaulting to false.
Disabled digest processing clears cached digest and news summary values.
The original collection, sources, article verification, filters, fields,
exports, market reports, checkpoints and recovery code are restored.
Branch pointers identify existing-screener-no-digest so the original is untouched.

Run 44729153517 failed in unchanged Yahoo discovery code because a duplicate
ticker was returned across pages. A secondary save error followed because
no deliverable CSV existed. That discovery issue has not been changed or fixed.
No replacement run was started as part of this correction.

For a future explicitly authorized run use the original request file route
on this branch with gemini_digest=false. Keep schedules off.

## Discovery repair November 20, 2026

Run 44763402372 failed because Yahoo totals moved from 2594 to 2596 during pagination after one restart. Run 44729153517 previously failed on duplicate tickers across pages. Neither failure was caused by digest processing.

The copy now tolerates bounded live list movement of up to the larger of 10 rows or 1 percent. Overlapping pages are deduplicated; malformed pages still fail. Each returned page is checkpointed with its retrieval time. A failed discovery can continue from its actual saved rows, explicitly marked partial. Large changes receive one restart with the first attempt archived. Final quality records retain the discovery limitation.

Ten local checks passed before the working environment disconnected: six discovery recovery cases and four publication cases. Compilation passed. Live validation remains pending. Only this separate copy was changed; schedules remain off and digest remains disabled.
