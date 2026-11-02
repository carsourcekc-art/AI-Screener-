# November2 comparison and current display

Current status is in `SCREENER_CURRENT.md`. The numeric comparison of seven
overlapping tickers is saved in `evidence/finviz_comparison_2026-11-02.json`.
Annual performance now uses252 observations inclusive of the current bar,
equivalent to251 return intervals, based on saved reference replay matching
six of seven tickers. Earlier252 interval claims below are historical.
SITC has unresolved adjustment differences across several longer windows.
Quarterly EPS now excludes Yahoo total earnings growth; that separate measure
is retained in details. Quarterly sales/EPS are comparisons with the same
quarter of the preceding year, as Finviz defines them.

New primary files keep69 nonnews columns and display four weekly groups for
headline, publication date, age and Gemini digest, giving85 total columns.
The reference schema and original72 column helper remain historical contracts.
The original annual EPS negative denominator policy is unchanged pending
better evidence of Finviz treatment for negative bases.


## Historical reference contract

# Finviz-compatible export reference — 2026-11-01

Current range decision: Mike confirmed five year high and low replace the
reference lifetime columns. The primary still has 72 fields. Its two range
columns show percentage distance from the five year extremes, and details
retain actual prices and source context. The original reference helper
remains available for historical formatting only. This overrides the earlier
lifetime output discussion below.


This contract is based on the supplied `1030smuni.csv` attachment. Its schema
fixture is [finviz_compatible_schema.json](reference/finviz_compatible_schema.json):
72 columns, 710 rows, with the exact source header order and source-file SHA-256.
The fixture contains the header and schema metadata only, not the uploaded rows.

## Delivery shape

The user-facing `finviz.csv` view has exactly the 72 reference columns, in the
same order. `finviz_compatible_exports(frame)` in
`src/screener/finviz_export.py` returns `(primary, extras)`;
the older helper's extras result contains non-reference fields. The writer
`write_finviz_exports(directory, frame, immutable=True)` writes `finviz.csv`
and a separate **full unchanged input** as `screener_details.csv`. The details
file retains every input column, original unit, full numeric precision,
provenance and status, including the unrounded inputs behind primary fields.
It does not rename, scale or format those source columns. `Ticker` joins both
files, and both retain the same input row order. The existing internal
`screener.csv` remains a separate run artifact.
The `No.` field is regenerated as 1-based row order in the user-facing primary.

The formatter consumes the internal retained frame, before the existing
compact CSV scales its base-unit fields. Its input expectations are:

- market cap and sales in USD; float shares and short interest in shares;
  average volume in shares per day;
- percentage values in percentage points (e.g. `2.5` means `2.50%`);
- volume, trades, and after-hours volume as raw counts;
- no calculation or synthesis of absent values.

Recovery from an already formatted legacy `screener.csv` must explicitly use
`input_format="legacy"`; its millions/thousands fields are already scaled.
The exporter never guesses units from magnitude. Its details CSV preserves
the supplied legacy input as-is; it cannot reconstruct precision or source
columns absent from that input. Prefer the original `extended.csv` raw input.

The formatter scales market cap, sales, shares float, and short interest to
millions; average volume to thousands. Percentage values receive a `%` suffix
and two decimal places. Price, EPS, ratio, multiple, and other two-decimal
numeric fields use two decimal places. Volume, trades, and after-hours volume
remain raw whole-unit counts. Missing values serialize as empty strings.
Negative or fractional count values are blank in the primary and remain
available unchanged in details. `Earnings Date` uses `M/D/YYYY h:mm:ss AM/PM`
when a time is supplied; date-only evidence stays `M/D/YYYY`. `News Time`
uses `YYYY-MM-DD HH:mm:ss` in New York time, preferring the original publication
timestamp over its older human-readable display; date-only evidence stays
`YYYY-MM-DD`. An unknown time is never replaced by midnight or a guessed
before/after-market earnings slot.
Existing supported field definitions and calculations are not redefined here.
Insider and institutional transaction percentages pass through only with the
existing explicit-total-position-change status or the guarded Finviz status
and its matching per-field source, definition, help URL, and quote URL metadata.
Other statuses, including holder samples and estimates, are blank in the primary.

## All-time versus five-year ranges

The attachment's `All-Time High` and `All-Time Low` fields are percentage
distances, while the collector's legacy fields with those names are raw price
levels. The primary percentage fields are populated only from explicit
`From All-Time High %` / `From All-Time Low %` values when period metadata
confirms lifetime coverage. Raw price levels are never formatted as
percentages. If distance values or lifetime basis are absent, the primary
fields are blank. The supported collector does not certify lifetime coverage,
so its two all-time primary columns remain blank. Rolling five-year prices,
distance percentages, dates, period and source remain in the full details
input under their original names. Legacy raw columns with misleading all-time
names, if supplied, are retained only as source evidence with their original
basis metadata, never promoted to the all-time primary cells. The older
`finviz_compatible_exports` extras helper additionally gives range prices
truthful `5-Year High` / `5-Year Low` or `Reported High` / `Reported Low` labels.
It does not overwrite an existing explicit five-year field.

## Calculation audit and remaining compatibility limits

The attached CSV establishes the displayed units, precision and column shape.
It does not supply price history, calculation settings or financial inputs
needed to independently reproduce its indicator values. This audit inspects
the current collector offline; matching formatting is not a claim that every
provider number or lookback matches Finviz.

| Field family | Current calculation | Remaining compatibility limit |
| --- | --- | --- |
| Change, Change from Open, Gap | `100*(Price/Prev Close-1)`, `100*(Price/Open-1)`, `100*(Open/Prev Close-1)` | Inputs retain their full precision before export; equivalent formulas need aligned prices and sessions. |
| Moving averages | `100*(Price/SMA(N)-1)`, with full 20/50/200 closing observations | These columns are percentage distances, not average price levels. Split treatment and missing-session handling can differ by provider. |
| 50-Day High/Low; 52-Week High/Low | `100*(Price/extreme-1)` using the high/low of the most recent 50/252 daily bars, including the target day | Collector minimums are 20/60 bars, so shorter histories may use fewer bars. 252 observations approximate a year; equivalence to a calendar 52-week vendor window is unproved. |
| Performance | Close-to-close returns over 5/21/63/126/252 observations; YTD compares with the final available close of the prior year | Compact research uses 252 for Year; the separate older non-compact route uses 251. Calendar dates and available-session coverage can differ. |
| Volatility (Week/Month) | Mean of each day's `100*(High-Low)/Close` over 5/21 bars, minimum 3/10 bars | This is the existing average daily range calculation. The attachment cannot verify Finviz's denominator, window or adjustment policy; exact equivalence remains unproved. |
| Average/Relative Volume | Mean volume of the previous 63 bars, excluding today, minimum 20; current volume divided by that mean | This approximates three months and is not an independently verified vendor calendar-window or intraday time-adjusted measure. Display Average Volume is in thousands. |
| EPS Growth This Year | `100*(current-FY forecast-prior-FY EPS)/abs(prior-FY EPS)`; current-year `0y` estimates only; zero prior EPS unavailable | Source fiscal identity, GAAP/adjusted EPS and negative-base conventions may differ from Finviz. Existing definition metadata is retained. |
| Quarterly growth | Yahoo `revenueGrowth` / `earningsQuarterlyGrowth`, with eligible TradingView diluted-EPS year-over-year quarterly growth | Existing reference column titles are retained. Provider-specific growth bases are not reconstructed into a new quarter-versus-previous-quarter definition. Exact diluted EPS and adjustment equivalence remains unproved. |
| EPS/Revenue Surprise | Accepted same-period actual-versus-consensus values; revenue requires matched period, currency and unit evidence | GAAP/adjusted consensus, revisions and release timing can differ by vendor. Missing matched evidence stays missing. |
| RSI (14), ATR | Existing `alpha=1/14` exponentially smoothed gains/losses or true range, minimum 14 observations | Seed initialization is not certified against Finviz. The clear zero-loss RSI defect is fixed: rising history now yields 100 after warmup; unavailable warmup/flat `0/0` remains blank. |
| All-Time High/Low | Explicit lifetime percentage-distance input only | Current saved five-year histories do not establish lifetime extremes. The all-time cells stay blank. |

## Provenance limits

Mike identifies the reference as October 30, 2026 after market close; this is
recorded as the user reported session in the schema fixture. The file itself
has no export timestamp, so its session is not independently verified from
its values. The formatter does not infer a session from news timestamps.

## Integration

The run coordinator can call `write_finviz_exports(output_dir, retained_frame)`
after selection/enrichment. Immutable outputs use the existing compact
no-overwrite helper; mutable refreshes write temporary CSVs and atomically
replace the destinations. Keep the unformatted/internal frame and existing
extended export available for research provenance; the compatibility
formatter does not replace them.

`finviz_export_report.json` records hashes, source input format, shape,
coverage and compatibility gaps for the two delivered files. No provider
request or new collection is needed to format a saved raw input.
