# Field status update — October 7, 2026

This update records the small fixes merged after the October 4 field lock.

## Applied on main

- **Float %:** impossible values above 100% are left blank and given a conflict status. Missing or invalid share counts are also flagged.
- **SEC insider transaction dates:** filings after the screener's as-of date are excluded, and transaction dates are limited to the 180-day window.
- The unverified Trades candidate was removed from the proposed change and was not added.

## Still not fully resolved

- Float % can still be wrong when share-class or share-count definitions do not line up. The new check catches impossible results; it does not validate every denominator.
- Insider transaction totals and percentages still need validation. Amendment deduplication is deferred because the available transaction fields could collapse legitimate matching rows.
- Trades still has no validated replacement source.
- The Alpha Vantage and Gemini news/digest integration remains in draft and is not active on main. Its mocked checks passed, but no live-provider sample has been checked.

The previously accepted fields remain listed in `LOCKED_FIELDS_2026-10-04.md`. This update does not mark the remaining Float % or insider ownership/transaction work complete.