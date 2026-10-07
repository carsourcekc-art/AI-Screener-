# Field status update — October 7, 2026

This update records the fixes merged after the October 4 field lock and corrects the news/digest status after PRs #8 and #9.

## Applied on main

- **Float %:** impossible values above 100% are left blank and given a conflict status. Missing or invalid share counts are also flagged.
- **SEC insider transaction dates:** filings after the screener's as-of date are excluded, and transaction dates are limited to the 180-day window.
- **Gemini Daily Digest:** the normal evening run now sends already-collected, dated headlines to the optional Gemini summarizer. It does not use Alpha Vantage or Google Search grounding. If Gemini fails, the core screener snapshot can still complete.
- The manual Gemini smoke workflow tests up to four rows from a saved snapshot. Its successful run verifies the summary call on those rows; it does not replace the scheduled run.
- The unverified Trades candidate was removed and was not added.

## Still not fully resolved

- **Float %:** the new check catches impossible results; it does not validate every share-class or share-count denominator.
- **Insider transactions:** totals and percentages still need validation. Amendment deduplication is deferred because the available transaction fields could collapse legitimate matching rows.
- **Trades:** there is no validated replacement source.
- **Ownership:** insider and institutional ownership values may be populated, but complete denominators and aggregation are not validated. Institutional transaction percentages are available for only part of the universe, and quarter alignment remains a concern.
- **Performance (4 Hours):** values are present, but the calculation has not been validated against a consistent four-hour measurement window.
- **News coverage:** headlines, links, and dates remain source-limited. The latest committed full snapshot is October 6, before the Gemini changes; its digest values do not test the updated scheduled path. The first full evening snapshot after the changes is the end-to-end check.

## How to read the field lock

The fields in `LOCKED_FIELDS_2026-10-04.md` were accepted as close enough for daily use in the tested comparisons. That is not proof that every ticker's value or definition is independently verified. The collector still marks several fields `UNVERIFIED_DEFINITION`; coverage and accuracy should be reported separately.

The Gemini changes are merged on main. This update does not mark Float %, insider/institutional ownership or transactions, Trades, or four-hour performance complete.
