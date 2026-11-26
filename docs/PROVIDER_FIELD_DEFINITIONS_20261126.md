# Provider field definitions

Reviewed November 26, 2026. Data from different providers can be useful without
being numerically interchangeable. These labels describe the current measures;
they do not certify Finviz equivalence or raw source correctness.

| Field | Current measure | Important limitation |
| :--- | :--- | :--- |
| Performance (4 Hours) | Percentage change between the last completed regular session five minute close and a regular session close four hours earlier, allowing one missing five minute interval near the baseline. At the session close a verified same session Finviz quote may replace the endpoint. | This is the last four hours of the regular session, not the last four wall clock hours including extended trading. Actual endpoint and baseline timestamps are saved. |
| Trades | Alpaca daily SIP bar trade count for the recorded New York session date. | This is the provider count of volume eligible trades, not a certified count of regular session prints or unique transactions. |
| After Hours Close | Last completed positive volume five minute bar close strictly after the regular closing boundary, capped at 8 PM New York time and the data cutoff. | A lone closing boundary bar is withheld because the aggregate cannot isolate closing trades from extended trading. No trade is not the same as a verified zero. |
| After Hours Change | Percentage change from the recorded regular close reference to After Hours Close. | A reference with an unverified session cannot be used by collection. The reference and its source are retained. |
| After Hours Volume | Sum of returned eligible Alpaca five minute bar volumes from the closing boundary up to the completed extended cutoff, when a later extended bar is available. | Includes the boundary aggregate. It cannot identify every trade condition or recover trades absent from bars. It is a qualified provider window sum, not a certified Finviz equivalent. Yahoo fallback leaves volume unavailable. |

## Confirmed provider rules

Alpaca timestamps bars at the start of their intervals. Trade conditions control
price and volume updates; trade count increases for volume eligible trades.
Extended hours trades can update daily volume without updating daily prices.
Higher interval bars aggregate lower interval bars. This supports interpreting
the existing figures as provider measures rather than declaring them wrong
because another source differs.

Source: https://docs.alpaca.markets/us/docs/market-data-faq

SIP covers US exchanges; historical queries without real time access must end
at least 15 minutes in the past. Requests explicitly use SIP, raw adjustment,
ascending order and page tokens. Five minute aggregation is supported.

Source: https://docs.alpaca.markets/us/reference/stockbars

Alpaca emits extended session bars and may revise bars after late trades.
The response schema identifies n as number of trades. Frozen snapshots should
therefore retain their observation time rather than being silently replaced.

Source: https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data

## Evidence from saved runs

Runs 9 and 10 use the November 25 session. LILA's returned extended aggregate
is 38,807 shares: 34,068 at the closing boundary and 4,739 in later bars.
The comparison CSV has 12,070. Neither including nor removing the entire
boundary produces that value. This does not establish which source is wrong;
it establishes that a boundary subtraction is not a sufficient repair.

The closing boundary cannot safely establish an extended price alone. EE had
only a boundary bar in the saved response. Missing data remains unavailable;
it is not filled with a regular close or zero under an after hours label.

## Focused correction

Collection now supplies a close session date only when the Finviz observation
is from the same New York day and after that session's close. Other observed
sessions cannot anchor an after hours percentage. Calculators can use the
exact final regular bar instead; Yahoo can also use its own same session
regular quote. The selected reference and source are exported. This is a
session consistency repair; it does not assert that a five minute close equals
an official auction close. Legacy direct callers retain their explicitly
supplied reference for compatibility and receive an unverified session label.

No provider calls, credentials, schedules or dependencies were added. No saved
run was overwritten. New tests cover mismatched dates, exact closing bar
requirements, unfinished sessions and sparse Yahoo data. Live collection has
not been rerun as part of this correction.
