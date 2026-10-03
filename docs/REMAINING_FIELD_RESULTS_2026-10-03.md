# Remaining field checks — October 3, 2026

Benchmark: user Finviz export for September 30, exported October 1 at 03:53 Eastern. 275 shared tickers. Finviz was not scraped.

Live bounded trial: https://github.com/thedukeryan/AI-Screener-/actions/runs/37110431516
Trial took 19.48 seconds inside the diagnostic script. Workflow success means the script completed; individual source failures are recorded separately.

## Changes promoted after code checks

- Beta: TradingView beta_5_year supplied 273/275 symbols; 252/266 comparable values were within 0.05. Seven provider values had no Finviz comparator, two were missing, fourteen differed. Differences remain flagged, not declared matched.
- Analyst Recom: TradingView recommendation_mark supplied 258/275 symbols. Raw scores differ from the benchmark scale. The tested conversion is 2 * raw - 1. After conversion, 256/258 were within 0.15 on the 1–5 scale. Exceptions: BWIN 2.75 vs 2.25; PRTH 3.00 vs 2.50. Seventeen provider values were unavailable; existing values are preserved.
- Both reuse the existing bulk scanner request; no additional API calls. Raw responses, prior values, calculation version, fetch timestamp and conflict flags remain recorded.
- Provider values were fetched October 3, whereas the benchmark is September 30. This is a comparison with a date gap, not an exact point-in-time reconstruction.
- No full production screener was run for this patch.

## Tested but not promoted

| Field | Result |
|---|---|
| Trades | All ten minute-count comparisons failed; all three raw-trade comparisons failed. Removing odd lots also failed all three. |
| After-Hours Volume | Including the 16:00 minute passed seven of ten within 5%; FEIM was about 27% low, QMCO 8.5% low, RDVT 6.2% low. Excluding that minute failed all ten. |
| Float % | Provider percentage matched 220/273 within 0.5 percentage point. SEC denominator also failed FEIM. |
| Market Cap | Current provider quote matched 200/273 within 5%, but dates differ; not accepted as a time-aligned replacement. |
| EPS Growth Quarter Over Quarter | SEC supplied eight of eleven; all eight failed strict 0.5-point comparison. Rounded reported EPS, period selection and provider EPS definitions require reconciliation. |
| LT Debt/Equity | SEC supplied two of eleven; both failed. Other nine lacked the required aligned components. |
| Gross Margin | SEC passed three, failed two, missing six. No blanket replacement. |
| Operating Margin | SEC passed one, failed six, missing four. No blanket replacement. |
| Short Interest Previous Month; Short Interest Change % | FINRA historical-link selection failed; no monthly comparison verified. |
| News Title; News URL; News Timestamp; Daily Digest | Alpaca returned linked news for only two of twenty tickers across four days. This confirms the feed works, not adequate coverage or an automated AI digest. |

## Source access confirmed, final values incomplete

- Shares Outstanding by Class: SEC filing extraction worked for WTTR and CRCT. Market-cap share-class policy and float denominator must be validated separately.
- Insider Transactions: Form 4 XML returned structured purchases/sales/awards. Only two filings per issuer were sampled; six-month aggregation and percentage denominator remain unverified.
- Insider Ownership: Form 4 holdings are available, but complete beneficial ownership and shared-owner deduplication are not verified.
- Institutional Ownership; Institutional Transactions: two quarters of one manager's 13F worked, with CUSIP and class labels. This is not total institutional ownership; all-manager aggregation remains unfinished.

## Not rechecked in this batch

- Performance (4 Hours), After-Hours Close, After-Hours Change.
- EPS trailing-value outliers, historical all-time high/low outliers, remaining EV/EBITDA exceptions.
- Quick Ratio coverage beyond the earlier 13 valid SEC comparisons. That earlier patch is already on main; it only applies where the existing SEC fallback obtained eligible facts.

No missing financial values are invented. Failed replacements remain outside production. News summaries must use retrieved sources and preserve publication dates; automatic AI search/summary stage remains unfinished.
