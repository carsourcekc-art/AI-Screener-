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
