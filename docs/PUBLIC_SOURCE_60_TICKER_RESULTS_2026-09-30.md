# Sixty-ticker source comparison — September 30, 2026

Run: https://github.com/thedukeryan/AI-Screener-/actions/runs/36810033659
Commit: bd1f57abcf5eb02f4ffaf298bc9a4dd9e04fa720
Artifact: 11138822608; the complete raw response, mapped values, 240 comparisons, benchmark subset and report are preserved in the adjacent evidence ZIP.

Selection: original five plus 55 random tickers, seed 602026, selected before retrieving source values. Sixty tickers across ten sectors; market caps $189.64M–$9,965.44M. All sixty returned unique primary listings; no missing/ambiguous tickers.

Workflow succeeded in 10 seconds. Live request took 0.114 seconds. Python syntax and eight local calculation/missing-value checks passed. Production unchanged.

| Field | Finviz values | Source values | Exact at displayed precision | Additional close | Conflicting |
|---|---:|---:|---:|---:|---:|
| Shares Float | 60/60 | 60/60 | 59 | 1 | 0 |
| EPS Growth This Year | 58/60 | 59/60 | 55 | 0 | 3 |
| EPS Surprise | 58/60 | 59/60 | 34 | 20 | 4 |
| Revenue Surprise | 58/60 | 59/60 | 58 | 0 | 0 |

Limits fixed before retrieval: float shares within 1% or displayed rounding; percent fields within 0.1 percentage points. Blank Finviz fields are not counted as matches. CNTN is missing annual EPS growth, EPS surprise and revenue surprise in both sources. REX has source values for those three, but the Finviz export is blank.

## Exceptions

| Ticker | Field | TradingView | Finviz | Difference, percentage points |
|---|---|---:|---:|---:|
| PPLI | EPS Surprise | 1773.191613 | 1773.35 | -0.158387 |
| NHP | EPS Growth This Year | 121.017390 | 112.35 | +8.667390 |
| IDT | EPS Growth This Year | 10.471204 | 3.40 | +7.071204 |
| FTRE | EPS Growth This Year | 95.600698 | 95.40 | +0.200698 |
| GRND | EPS Surprise | -35.483871 | -46.26 | +10.776129 |
| MRAM | EPS Surprise | -462.492969 | -461.80 | -0.692969 |
| GYRE | EPS Surprise | -111.763460 | -111.64 | -0.123460 |

Float exception: CNK 103.586497M vs 103.55M, only 0.03525% difference. For EPS surprise, PPLI, MRAM and GYRE differ by about 0.1584, 0.6930 and 0.1235 percentage points; those are small relative to their large surprise magnitudes. GRND differs by 10.7761 points and is material. Annual EPS FTRE differs by 0.2007 points; NHP and IDT differ by 8.6674 and 7.0712 points. Do not tune thresholds after seeing exceptions.

## Meaning and limits

Annual EPS growth is 100 * (forecast - actual) / abs(actual), using vendor earnings_per_share_fy and earnings_per_share_forecast_next_fy. Missing/zero actual EPS produces missing. Do not substitute GAAP diluted annual EPS.

Retrieved September 30, 2026 at 10:20 PM America/Chicago, against the September 29 export. EPS/revenue exception earnings dates align between sources, but consensus precision, accounting basis and updates remain possible causes; causation is not verified. Historical available-at-the-time consensus is not established by this current snapshot.

Recommendation: float shares and revenue surprise passed this numerical sample strongly. Annual EPS and EPS surprise require conflict handling and review of exceptions before blanket production replacement. No production collector/workflow changed; main remains 04408358363d2f9fcf3bdfe9d248db1f8a8c5dde.
