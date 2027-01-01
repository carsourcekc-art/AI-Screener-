# TradingView A source diagnostic
This is an isolated manual diagnostic workflow for the user's three-item checklist: missing fields, additional unique same-day news, and runtime. Production TradingView A and every existing workflow remain unchanged. No Drive writes, paid APIs, changes to filters or schemas, full production capture, or automatic schedules. The first authorized one-time push was observed in progress as run 53213597449; its push trigger is removed, leaving manual access.
 
The script downloads the verified saved daily CSVs from existing GitHub releases to count every field for all saved tickers. It draws a small sample (up to six) of the actual universe and probes current TradingView scanner fields, headlines, FINRA consolidated short interest and daily volume, SEC EDGAR/official bulk endpoints, ClinicalTrials.gov, PressReleaseFeed and direct public wires, Finviz quote fields for missing fields only, TickerTick, GDELT, public RSS, openFDA and pdufa.bio. Reads only; no access-denial bypass or IP rotation. A 401, 403 or 429 stops requests to the affected service (the existing PressReleaseFeed adapter honors its own bounded retry and publisher handling). Finviz robots policy is checked and only a tiny public quote sample is requested, never a prohibited bulk export. Finews is a wrapper, not an independent source; two public feed candidates are sampled without fetching article bodies. Other candidates are deferred pending a verified suitable free interface and an existing authorized need.
 
The first test on Jan 1, 2027 measures the latest saved session (Dec 31, 2026) by default, not a holiday snapshot. The sample live field values are current, not reconstructed historic data. News comparison is against the live TradingView sample and exact Central publication date; GDELT seen timestamps are not counted as verified publication. The report gives individual source status, requests, seconds, rows, fill rates and exact sample links. A source returning 200 or candidate fields does not prove complete production coverage. SEC contact uses the existing SEC_USER_AGENT secret if configured, otherwise the current repository-identifying header; no contact or token is saved or printed. File results are short-lived GitHub diagnostic artifacts only.
 
Next steps: use the report to propose only evidence-backed candidate field mappings and independent source improvements, not an automatic production merge. Reuse through the isolated Actions workflow Run workflow button. No extra permanent run schedule. No production action triggered by this diagnostic.

## 2027-01-01 diagnostic result (2026-12-31 saved session)

[Successful run 53213965895](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/53213965895). Artifact contains complete per-column coverage, source status, field samples and news comparison; retention 3 days. The first isolated attempt failed before source collection because setuptools no longer contained pkg_resources; retry pinned the production-compatible setuptools 80.10.2 and succeeded. No production run, upload or scheduling change. Diagnostic is manual-only. Rollback anchor: backup/before-source-diagnostic-2027-01-01 at 19735c77c54fcef4705ab0243e757089905002f3.

- Saved data: 2444 rows, 193 fields, Nano/Mid 1,976, Large/Mega 468, news 209/2,444 (8.55%), 36 entirely blank, 29 partially filled below 90%. Sample AAPL, NVDA, TSLA, MRNA, RXRX, SOUN.
- TradingView: all six postmarket fields and AnalystRating returned for 6/6, also recommendation totals and counts, price target, ISIN and shares/float candidate values. Investigate original collection timing and mappings, do not substitute semantically different metrics. Live values are not a historical replay.
- FINRA: latest settlement 2026-12-15, 6/6 short interest shares/days to cover/change/date; daily short sale volume 12,363 rows, matched 2,428/2,444 (99.35%). Off-exchange short volume is not short interest or consolidated market volume. Historical publication date must be respected.
- SEC: HTTP 403 on company tickers, SEC_USER_AGENT absent in test. Try compliant contact identity before bulk download. ClinicalTrials.gov refreshed 2026-12-29, no matching Dec 31 updates; stale, not an outage diagnosis.
- News: TradingView 45 ticker/story pairs; Finviz 32 (31 not matched to sampled TV by URL/title), 4 quote pages, fundamentals and analyst tables not confirmed; TickerTick 207 (206 unmatched vs TV sample), 3 requests/450 stories, window incomplete. PressReleaseFeed 522 bulk releases across 4 publishers, 3 sample ticker/story pairs. Do not treat nominal unmatched counts as fully deduplicated, market-wide or guaranteed additive to the entire existing pipeline.
- Direct GlobeNewswire 403, GDELT 429, Yahoo RSS 404; direct Business Wire and PR Newswire, CNBC feed no qualifying sample records. openFDA 404/no match and pdufa.bio invalid JSON. No new providers activated.

### Exact empty fields
- postmarket_open
- postmarket_high
- postmarket_low
- postmarket_close
- postmarket_change
- postmarket_volume
- AnalystRating
- short_interest_shares
- short_interest_percent_float
- days_to_cover
- institutional_ownership
- insider_ownership
- share_class
- financial_currency
- short_interest_change
- short_interest_report_date
- short_volume_ratio
- insider_purchase_value
- insider_sale_value
- insider_net_buying_value
- institutional_ownership_change
- shares_change_30d
- shares_change_90d
- shares_change_365d
- estimate_revision
- price_performance_since_catalyst
- clinical_trial_updates
- trial_phase_changes
- trial_status_changes
- results_posted
- upcoming_trial_milestones
- active_clinical_trial_catalyst_count
- earnings_guidance
- partnerships
- insider_activity
- institutional_activist_activity

### Partially filled fields below 90%
| Field | Fill % |
|---|---:|
| premarket_open | 25.12 |
| premarket_high | 25.12 |
| premarket_low | 25.12 |
| premarket_close | 25.12 |
| premarket_change | 25.12 |
| premarket_gap | 25.12 |
| premarket_volume | 25.12 |
| total_revenue_yoy_growth_fq | 86.87 |
| total_revenue_qoq_growth_fq | 87.89 |
| earnings_per_share_diluted_yoy_growth_fq | 86.05 |
| earnings_per_share_diluted_yoy_growth_fy | 88.5 |
| gross_margin | 85.02 |
| operating_margin | 87.48 |
| after_tax_margin | 87.44 |
| free_cash_flow_margin_ttm | 86.01 |
| return_on_equity | 87.52 |
| price_revenue_ttm | 87.48 |
| price_earnings_ttm | 56.91 |
| enterprise_value_ebitda_ttm | 66.53 |
| revenue_surprise_percent_fq | 84.33 |
| gross_profit_yoy_growth_fq | 89.89 |
| free_cash_flow_yoy_growth_fq | 87.27 |
| cash_runway_months | 41.2 |
| relative_strength_sector | 0.2 |
| free_cash_flow_margin_quarterly | 84.9 |
| corporate_actions | 0.16 |
| dilution_financing | 0.04 |
| contracts_awards | 0.2 |
| regulatory_legal | 0.04 |

Recommended next steps: repair TradingView collection for seven verified fields; isolate FINRA short interest and short volume adapters, with matching and as-of semantics; evaluate TickerTick bounded pagination and incremental deduplication vs all existing news on a normal session; repair Finviz field parsing only if needed. SEC contact verification and ClinicalTrials coverage are separate, never rewrite history. No production changes authorized by this diagnostic.
