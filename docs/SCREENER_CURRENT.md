# Current screener

Updated November 3, 2026. Start each continuation here, then read
`config/screener_features.json` and the current run receipt in
`docs/SCREENER_STATE.json`. Older plans are historical context.

Use Car Source, account carsourcekc-art, connection
`link_6adca345fa148191aa0c54cf8bbe0fac`. Work only on
`planning/api-improvements-20261029-oul8h6`. The original backup remains
`backup/pre-api-main-20261029-oul8h6`.


## Latest 100 ticker run

Run41422503234 is the latest completed collection and supersedes the 25 ticker
run below for current coverage. All100 selected rows were retained; collection
took2618.862 seconds. Health is PARTIAL. The primary display has85 columns and
7459 populated cells out of8500 including identifiers. Basic quote fields
were complete. The saved comparison with the supplied October30 Finviz file
has23 shared tickers and1380 paired numeric values;877 were exact at displayed
precision. This is a comparison sample, not an accuracy percentage.

The annual formula correction is reflected in this run: Performance Year
matches20/23 values exactly; SITC remains31.88 percentage points different.
50-Day High is accepted by Mike for now. Digest1w through Digest4w each saved
0/100 despite16 Gemini attempts. Headline coverage was89/64/60/60 for weeks
1 through4. Earnings Date populated97/100 but matched none of the23 Finviz
dates. The full dated register is
docs/SCREENER_CHANGE_REGISTER_2026-11-02.md.

The code routes Revenue Surprise, EPS Growth Quarter, EPS Next Q, EPS Surprise,
and Analyst Recom through TradingView scanner fields. EPS Next Q can fall back
to Finnhub calendar/earnings `epsEstimate`; EPS Surprise can fall back to Alpha
Vantage `EARNINGS.surprisePercentage`; Analyst Recom can fall back to Finnhub
`stock/recommendation`. Saved receipts identify six accepted Alpha Vantage EPS
Surprise fills and one Finnhub Analyst Recom fill for SITC. Revenue Surprise
output explicitly reports TradingView matched actual/consensus. Most retained
values still lack per ticker source/date receipts, so keep those rows marked
UNKNOWN. See the dated register for mappings and limitations.


## Latest live evidence

Run 41385691186 completed with all 25 selected rows. Its source session is
October 30, 2026. Code commit: 55c250529aeadabc9fccfe92b306f641c826d603.
Published output commit: 6f45c353b14d230ca21bf7efc1cbe6d8d5e9f864.
The original primary file contained 1707 populated cells of 1800, including
identifier columns. That measures presence only. It does not certify accuracy.
Finviz transaction fields and five year ranges each had 24 of 25 values.
News had 23 of 25 and Gemini digests 21 of 25. Gemini used two attempts of eight.
Collection took 718.486 seconds. All saved source rows are retained.

## Current requested display

Keep the 69 existing nonnews primary columns, including five year range
distances. Replace the former three news columns with four groups containing
headline, date, age and digest. Those 85 columns form the base display.
Current primary files also include additional weekly article slots and the
longer term fields in the [field correction checklist](SCREENER_FIELD_CORRECTION_CHECKLIST.md).
The legacy reference export and old files retain their original columns.
Each weekly digest uses only evidence from its own saved calendar age bucket.
See `WEEKLY_NEWS_DIGESTS_2026-11-02.md` for boundaries and execution controls.

Daily, weekly and monthly market reports include index and sector price
context, saved company news and bounded broad market news when available.
Their evidence coverage can be partial. They cannot establish that no market
event happened. Source descriptions remain identified as source text.

## Calculation audit

Official definitions: https://finviz.com/help/screener
The supplied file and run share seven tickers. Across 61 numeric fields with
at least one comparable pair, 25 fields agreed on every available pair at
displayed precision. This is a small sample, not full certification.
The audit and per ticker differences are saved in
`evidence/finviz_comparison_2026-11-02.json`.

Price, change, weekly/monthly/quarterly performance, SMA20/SMA50 and ATR
agree in the overlapping sample. Annual performance originally disagreed for
all seven. Saved bar replay using 252 observations inclusive of the current
bar matches six of seven. The remaining SITC discrepancy affects several
longer windows and may involve distribution adjustments. Its cause is not
proved. Different adjustment conventions can materially affect momentum.

Yahoo total earnings growth must not fill the quarterly EPS growth field.
Keep that growth separately and use supported diluted EPS growth for EPS.
Quarterly sales and EPS growth mean the same quarter of the prior year.
Do not change those fields to sequential quarter comparisons.

Other known differences remain explicit: annual EPS growth with a negative
base uses the existing absolute denominator policy; relative volume is an
after close comparison and lacks uniform intraday adjustment; volume and
trade feeds can differ; short histories can have shorter range/volume
windows; fundamental fiscal periods and estimate universes can differ;
RSI/ATR smoothing and Finviz volatility details are not fully published.
Preserve source dates, periods, methods and units in the details file.

## Credit control and source status

The 200000 issue was Groq tokens per day in an isolated comparison. One
request invoked 31 internal searches. The response reported 352162 total
tokens including 138752 cached input tokens; the provider daily counter
reported 199861 of 200000. These measures do not reconcile and must not be
treated as interchangeable credit charges. The old route had no hard
internal search or input token limit. Its browser route is now blocked.
Bounded plain text comparisons remain separate from production.

Production currently uses Gemini for company digests. Groq and NVIDIA are
comparison only. A configured key, code helper, installed package or passing
fixture is not live integration evidence. Reports must distinguish requested,
configured, attempted, returned and accepted field values.

Shared pacing, persistent daily/monthly request budgets, bounded retries and
quota cooldowns protect current news APIs. Actual account credit consumption
is still not comprehensively metered. Do not claim request counters prove
credit usage. Prefer useful accepted evidence and batch calls where supported.
Raise a local limit only when useful work was blocked by that limit and the
actual account allowance supports the increase.

## Next validation

Read docs/SCREENER_TEST_PLAN_2026-11-03.md for the current plan. Start with ten
fixed tickers, saved news and a digest provider comparison after explicit
authorization. Complete the source directory with search/URL capabilities,
verified allowances, reset periods and actual usage. Compare all suitable high
allowance sources and track unique gap fills, not just general coverage.

Later tests target missing or incorrect fields. Reuse saved inputs, integrate
proven solutions in small batches and confirm the actual production caller/output.
The earlier proposal for an immediate 100 ticker run is superseded. A larger run
requires accumulated updates and Mike's confirmation.

Do not start another collection from a planning or audit request. On an
explicit launch, confirm the actual child run URL and give it to Mike. Stop
checking until Mike asks or reports completion. No continuous background
monitoring. All schedules remain off.

## Continuity rule

Every requested feature belongs in the feature registry with a production
caller, saved outputs, validation status and next action. A test helper alone
cannot change its status to implemented in production. Each run summary now
reports actual weekly coverage and market report artifact presence. Check
those receipts at handoff. Keep pending dilution and source work visible
instead of recreating competing screener versions.

## Offline validation receipt

210 focused tests and16 subtests passed after independent review repairs.
All eight frozen prompt files verified. Compilation and the installed source
runtime preflight passed. Checks used saved data and fake HTTP responses.
No new live run or model request was made. Known pandas warnings remain.
The saved preview uses old source data and does not validate new live coverage.

## Isolated field comparison implementation, November 3

The small comparison framework is implemented separately in src/screener/field_lab.py and field_lab_providers.py. Its workflow is field-lab.yml. See docs/FIELD_LAB_README.md for settings, inputs, safe restart rules and outputs. Source capabilities, public limits, account unknowns and evidence are consolidated in docs/SCREENER_SOURCE_DIRECTORY.md.

Mike authorized one ten ticker digest comparison using saved run41422503234. Ten pinned reference tickers supply40 weekly cases,30 populated, shared identically between NVIDIA, Groq and Gemini. The main screener and production digest provider remain unchanged. Test outcomes do not count as production repair. The actual launch request and saved run receipt establish whether the authorized comparison started or finished.
