# Batch 13: trailing maximum drawdowns

Added research columns: `Maximum Drawdown (20D)`, `Maximum Drawdown (63D)`, and
`Maximum Drawdown (126D)`. No additional HTTP requests, forecasts, historical
backfill, or changes to frozen strategies/current screening filters.

## Definition and eligibility

For each N, use N completed exchange-session transitions ending at the collector
target: N+1 consecutive closes, including a preceding anchor close. Compute
`100 * min(close[t] / max(close[0:t+1]) - 1)`. Values are negative percentage
points or a real zero for a flat/rising path. This records the worst decline
from an earlier in-window peak, including declines subsequently recovered.

Use Yahoo `Adj Close`/`AdjClose` from already collected `auto_adjust=False`
daily histories. Never substitute unadjusted `Close` for missing adjusted
prices. A caller can explicitly permit `Close` only with verified adjusted
provenance, such as `auto_adjust=True`; current daily collector does not do so.
Yahoo adjusted close incorporates dividends as well as splits: this is an
adjusted-close drawdown, not a pure unadjusted price drawdown or intraday loss.

The caller supplies complete exchange-calendar session dates through the latest
fully completed target. Require target and every window/anchor session, positive
finite closes, and sufficient history. Missing bars/prices stay missing; they
do not extend the lookback or become zero. Future rows are excluded. Unsorted
dates are sorted, identical duplicate closes collapse, conflicting duplicate
dates invalidate affected windows. Non-session dates inside a window invalidate
it. NYSE session dates match the collector's existing US-equity calendar policy;
this helper requires an appropriate calendar if other exchanges are added.

## Integration points

1. Import `drawdown_fields` and `DRAWDOWN_COLUMNS`. Build a complete NYSE calendar
   once with the existing `mcal.get_calendar("NYSE").schedule` from
   `TARGET_DATE - pd.Timedelta(days=400)` through `TARGET_DATE`; no remote data
   call is required. In `technical_snapshot`, immediately after the target-date
   cutoff and before any `dropna`, compute
   `drawdowns = drawdown_fields(frame, TARGET_DATE, DRAWDOWN_SESSIONS)` and insert
   `**drawdowns` in the returned dictionary.
2. Include `*DRAWDOWN_COLUMNS` in `added_technical_columns` for output export.

Existing upstream normalization/cache merge keeps the last duplicate date. The
helper rejects conflicting duplicates still present at its boundary, but cannot
recover conflicts already discarded upstream. Existing Yahoo adjusted history
can be revised and is not a contemporaneous point-in-time corporate-action
archive. Stooq/raw-close-only histories remain missing for these columns.

## Verification

`tests/test_drawdown_fields.py` runs the actual helper with rising, drop/recovery,
chronological peak, required anchor, short history, missing session/endpoint,
nonfinite/zero/negative/nonnumeric/nullable prices, identical/conflicting duplicate
dates, unordered rows, future exclusion, adjustment provenance, alias conflicts,
calendar failure, and mutation fixtures. Targeted local tests pass (21 cases).
New scheduled daily-file verification and source checks remain pending.
