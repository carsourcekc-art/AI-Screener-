# TradingView field coverage and units

The existing field map is in [fields.txt](fields.txt). The candidate additions were checked against the saved TradingView proposal and the V32 Lite CSV header. Candidates are probed separately from core collection. A candidate requires at least one populated value in the probe symbols before full universe collection attempts it. The monthly receipt reports actual populated ticker counts, including data that remains unavailable after probing.

| V32 Lite fields | Replacement handling |
| :--- | :--- |
| `trade_date`, `ticker`, `company`, `exchange`, `sector`, `industry` | Same names. Capture time and TradingView exchange symbol are separate. |
| `market_cap`, `market_cap_category`, `market_cap_quality` | USD, with cap thresholds at 50M, 300M, 2B, 10B, and 200B. An estimate uses observed price and reported shares. |
| `shares_outstanding`, `float_shares`, `open`, `high`, `low`, `close`, `volume`, `dollar_volume` | Mapped from corresponding TradingView fields. |
| `return_1d`, `atr_pct` | Fractions, matching V32 Lite units. Calculated from close and prior close, or ATR divided by close. |
| `quarter_revenue`, `quarter_gross_profit`, quarterly cash flow and annual fields | Map corresponding filing period fields where available. Individual fiscal field gaps remain blank. |
| Short volume, insider transaction detail, institutional change and historical dilution | Unsupported values remain blank. Short interest percentage of float is stored separately from percentage of shares. Split adjusted changes require verified split history. |
| Relative strength | Daily relative price change against QQQ and the matched sector ETF, in percentage units. The Lite 21 and 63 session fields use different windows. |
| Average daily dollar volume | Estimated from the observed price and 30 day average share volume. The Lite prior 20 session measure uses different inputs. |
| Catalyst returns | Compare regular closes starting with the first applicable session after a captured material event. A missing session or discontinuity leaves the return blank. |

## Live probe

On December 21, 2026, a four ticker quote and news check returned data for all four. The separate candidate probe found populated quarterly operating, investing and financing cash flow, free cash flow, capital expenditures, assets, liabilities, equity, current assets and liabilities, operating and net income, diluted and basic EPS, annual revenue, annual operating cash flow, annual net income, and ISIN. Short interest, days to cover, insider and institutional ownership, share class, and financial currency had no confirmed values in that probe. This was an availability sample and provides no promise of daily coverage.


## Same-session catalyst extension

TradingView A only: 179 existing columns plus six clinical and eight corporate columns = 193. The new columns are appended, leaving original names, units and data intact. The 13 text columns contain compact JSON arrays of qualifying events (public posting date, title, URL, source, ID or details where available). Empty means no verified qualifying event or incomplete source coverage; consult the receipt's supplemental_catalyst_sources. The clinical count is an integer, zero only when the assigned-day refresh and scan were verified and the issuer had no unresolved comparison, otherwise blank. It counts distinct matched NCT IDs with a new registration, phase change, status change, newly posted results or a newly announced/revised estimated milestone, not the total active trials. Date-only registry postings retain day precision; other sources use timezone-aware publication timestamps. Dates after the assigned day, before it, or after the snapshot cutoff are excluded. Milestone dates are estimates, not promised results dates.

| Column | Meaning |
| --- | --- |
| clinical_trial_updates | Same-day registry updates with NCT ID, study title, phase and status |
| trial_phase_changes | Verified prior and current phases |
| trial_status_changes | Verified prior and current recruitment status |
| results_posted | First publicly posted results, not an old results flag |
| upcoming_trial_milestones | Newly announced or revised future estimated completion dates, with precision |
| active_clinical_trial_catalyst_count | Distinct qualifying same-day matched trials |
| earnings_guidance | New earnings results or guidance, not earnings date notices |
| corporate_actions | Corporate transactions, mergers, splits, bankruptcy and similar |
| dilution_financing | New funding/registration disclosures; registration is not completed dilution |
| contracts_awards | New material contracts and awards |
| partnerships | New collaboration, licensing and strategic agreements |
| insider_activity | New issuer-linked Form 4 disclosures or explicit insider headlines; not automatically purchases |
| institutional_activist_activity | New subject-linked Schedule 13D/13G disclosures or explicit ownership headlines; not all are activist |
| regulatory_legal | Material regulatory decisions or legal developments |

### Sources and safeguards

- ClinicalTrials.gov official v2 API, date filtered and paginated. Direct API tests returned HTTP 200 for version and a two-record projected query with pagination on December 29; the December 30 query was empty and the version reported December 29 refresh. Therefore a stale refresh leaves count blank. The undocumented historical version endpoint returned HTTP 403 in the test environment; the optional endpoint is circuit-broken on denial. The collector saves a compact, matched-trial baseline in the existing latest run.json only (not repeated through run_history). If a registry-day gap occurs it discards stale comparisons and builds a bounded recent baseline, internally only. This means initial changes without a verified prior version remain blank; coverage grows with subsequent daily captures. Sponsor matching is conservative (unique normalized company name or explicitly named parent); unnamed subsidiaries and ambiguous names can be missed.
- SEC EDGAR official current filings Atom feed and company ticker/CIK map. Live 8-K, Form 4, Schedule 13D and 13G responses returned HTTP 200 with expected issuer/subject roles and posting timestamps. Form metadata is checked first, limited document parsing second. A filing's item 1.01 alone does not prove partnership or commercial award. Filing type and source link are retained; document content and transaction details may be incomplete. Registrations are marked registration_only, and Form 4 is not presumed a buy/sale. Source coverage is bounded, not exhaustive.
- GlobeNewswire public company and topic RSS: official feed list exists, but live public-company feed returned 403 here. Collector stops on source denial without bypass.
- Business Wire dated public topic feeds: merger feed returned HTTP 200 XML, including RFC dates and public links. The specific feed had only five entries, so it is a rolling sample rather than a full daily archive.
- PR Newswire official RSS page confirms the public main feed; live endpoint validation was blocked in this environment. Included as an optional source; its failures do not stop publication.
- ACCESS Newswire: no verified direct wire-wide RSS feed. Same-day bulk coverage is now provided through PressReleaseFeed; its source receipt distinguishes missing or partial coverage from actual retrieved articles. Do not use paid providers or bypass access controls.
- Existing TradingView news is reused locally for matching same-day categories; there is no new TradingView request, no modification to the news archive or rolling catalyst counts, and no new scoring. Exact event IDs/URLs, near-identical release titles and high-confidence filing corroboration are deduplicated. Different but related disclosures can remain separate when identity is uncertain.
- All source calls are time-bounded and errors are isolated. A single optional source failure does not prevent regular CSV/Parquet or Drive delivery. The receipt records source results and the cutoff; no new keys or models needed. The existing workflow and schedule are unchanged. Same-session checkpoints avoid unnecessary recollection. Historical 179-field archives are restored and validated with their original types, and only a later current-month revision pads older rows with blank new values. No existing historical event values are fabricated.

Offline tests cover date rules, registry comparisons, missing sources and stale refresh, RSS deduplication, filing role selection and exact schema migration. No new scheduled or manual production run was started.

SEC access hardening (December 31): the optional corporate filing collector uses one sequential client for all SEC requests, paced at five per second with a two-second pause every 25 requests. HTTP 429 slows subsequent requests to one per second, honors Retry-After, and uses a bounded retry; temporary server/network failures also receive at most two retries. HTTP 401/403 or exhausted transient retries stop SEC collection without changing IP addresses. The default SEC-only budget is 180 seconds (previously 100). Request counts, retries, pauses, final rate and the last HTTP error are recorded in the existing source receipt. Failed form queries are partial coverage, not confirmed absence. Existing daily date filtering, bulk form metadata first, and cached same-session results remain intact. No new fields, keys, paid services, or models.

PressReleaseFeed activation (December 31): approved for TradingView A alongside the existing direct Business Wire RSS, PR Newswire and GlobeNewswire feeds. The isolated comparison run 52949458541 for December 30 retrieved 90 Business Wire and 72 ACCESS Newswire articles in two pages, with 36 of 43 direct Business Wire articles matching (83.72% of a rolling RSS sample); the other two publishers were not identified in that catalog query. Both sources are retained, not treated as exhaustive. The bulk collector queries the four target publisher brands using the public catalog, same Central date and snapshot cutoff, without ticker filters or keys; issuer/explicit exchange ticker matching is local, and the existing eight corporate catalyst fields are reused. Stable Business Wire release IDs, existing title/URL deduplication and source provenance prevent duplicate events. One bounded retry on temporary failure honors Retry-After; access denial is not retried. Bulk has a separate 180-second budget. Missing publishers and partial feeds are reported explicitly. No stock columns, rolling news/archive rules, models, schedules or existing source routes changed. Ten isolated offline checks passed (five existing collector checks and five activation checks; unavailable HTML/monthly dependencies were stubbed only for the latter). No new production run or full dependency suite has been performed.
