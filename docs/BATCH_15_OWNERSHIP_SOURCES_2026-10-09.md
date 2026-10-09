# Ownership source investigation — 2026-10-09

## Decision

Leave production Insider Ownership and Institutional Ownership unchanged. Neither tested direct alternative improves the current Finviz benchmark safely. Do not derive insider ownership from nonfloat shares or sum a truncated institutional-holder list. No accepted Shares Outstanding, Shares Float, Market Cap, prompts, scoring, or production requests changed.

The new `ownership_source_candidates.py` contains diagnostic parsers only. It is not imported by the collector and makes no network requests. It distinguishes Yahoo's explicit shares basis from its float basis, retains institutional ownership above 100%, and rejects fabricating institutional transactions from a published current aggregate. Three regression tests pass.

## Actual source measurements

Benchmark: user-supplied `109Smuni.csv`, 402 rows, 72 columns, October 9. Export capture time and ownership effective dates are unavailable. Yahoo comparison uses saved October 7 values from the existing share-basis fixture, so its differences include time drift and do not prove a same-time source error.

| Candidate | Comparable pairs | Within 0.5 percentage points | Median absolute difference | Mean absolute difference |
| --- | ---: | ---: | ---: | ---: |
| Saved Yahoo insider ownership | 229 | 87 | 1.096 | 6.953 |
| Saved Yahoo institutional ownership | 229 | 19 | 2.319 | 7.373 |
| Current Nasdaq published institutional aggregate | 199 | 2 | 9.660 | 12.817 |
| TV nonfloat complement, diagnostic only | 397 | 350 | 0.0028 | 2.775 |

TV scanned 398 of 402 requested securities using exact exchange-prefixed symbols and the primary-listing filter. The metainfo catalog contains no insider or institutional ownership scanner field. Both trial ownership fields return null for every security. Nonfloat complement is exceptionally close on many rows, but fails badly on others: CRCT 17.8181% versus insider 78.55%, ARHS 5.6800% versus 63.65%, PUBM 1.4767% versus 19.31%. Share-class scope and restricted/strategic holdings preclude a generic insider interpretation. No ticker exception or benchmark-dependent selection is used.

Nasdaq probe used 20 workers, an eight-second per-request timeout, and a 60-second start deadline; completion was 64.8 seconds because already-running requests could finish. Exactly 200 requests returned HTTP 200, 199 supplied an ownership percentage, and 202 were skipped when the time budget expired. This is partial coverage ordered as the export, not a random representative sample; the poor accuracy is enough to reject promotion, not to quantify an unbiased universe estimate.

| Security | Finviz insider | Finviz institution | Nasdaq institution | Zacks insider | Zacks institution |
| --- | ---: | ---: | ---: | ---: | ---: |
| CVCO, Cavco Industries | 2.17% | 100.19% | 111.13% | 1.70% | 95.56% |
| ROG, Rogers Corporation | 1.19% | 101.60% | 113.90% | 1.08% | 96.02% |
| SCSC, ScanSource | 2.97% | 108.50% | 121.86% | 3.18% | 97.91% |
| OSUR, OraSure Technologies | 6.61% | 86.01% | 88.05% | 4.70% | 93.50% |

Zacks response identifies the issuers and exchanges and has `meta.updated=2026-10-08T10:01:36Z`; this is refresh time, not an ownership report date. FTK was an additional identity/source probe but is absent from the current export, so it is not scored. Nasdaq's five-name responses contain mixed holder dates (including Vanguard Group December 31, 2025 alongside successor entities June 30, 2026), and aggregate `asOf` is null. Removing one old holder is not an adequate general correction and was not implemented. Retrieval timestamps are saved with the responses. Fresh Yahoo requests for CVCO, ROG, SCSC, OSUR, and FTK all raised YFRateLimitError after HTTP 429; no new Yahoo value was obtained.

## Institutional transactions blocker and practical choices

Finviz's official definition is percent change in total institutional ownership. A list of ten holders cannot supply that total. Nasdaq publishes a current aggregate and mixed-date holder positions but no verified total previous institutional ownership for the same security and period. The Financial Datasets tool schema exposes a maximum of 200 individual 13F positions with no pagination or guaranteed complete-issuer population. Form 3/5 ownership statements are filing states, not a complete deduplicated current management stake. These sources do not make a valid replacement simply by summing rows.

The existing Yahoo holder-sample estimate remains explicitly an estimate. A deployable provider needs a licensed runtime API plus aggregate current/prior holdings for the same security/share class, dated report periods, amendment and manager duplication rules, complete exited holdings, and disclosed denominator. Plugin access alone does not provide GitHub Actions runtime credentials. No such credential or validated source was found in this bounded pass.

An archive of dated daily ownership snapshots could produce a future three-month change after enough history exists; that would be a separately labeled snapshot change until report-period equivalence is established. It cannot reconstruct today's prior-quarter total from a current snapshot, and no new field is required now.

Institutional Transactions is absent from all current frozen prompts and active screener strategies. V3R18 uses Insider Transactions; the canonical alias is from `Insider Transactions % Est`. This ownership investigation leaves that input unchanged.

## Sources and evidence

- [Finviz official field definitions](https://finviz.com/help/screener): ownership is percentage of shares; transactions are change in total ownership; float also excludes above-5% and Rule 144 holdings.
- [TradingView free float definition](https://www.tradingview.com/support/solutions/43000670341-free-float/): open-trading shares versus closely held shares.
- Public Nasdaq endpoint: `https://api.nasdaq.com/api/company/{ticker}/institutional-holdings?limit=1&type=TOTAL`.
- Zacks Investment Research plugin actual five-security response; [CVCO](https://www.zacks.com/stock/quote/CVCO), [ROG](https://www.zacks.com/stock/quote/ROG), [SCSC](https://www.zacks.com/stock/quote/SCSC), [OSUR](https://www.zacks.com/stock/quote/OSUR), [FTK](https://www.zacks.com/stock/quote/FTK).
- `docs/evidence/batch15_current_finviz_ownership_comparison_2026-10-09.csv`: all 402 benchmark rows and actual candidate comparisons.
- `batch15_ownership_comparison_summary_2026-10-09.json`: computed paired metrics and limitations.
- `batch15_nasdaq_universe_2026-10-09.json`, `batch15_nasdaq_ownership_2026-10-09.json`: saved actual requests, responses, retrieval dates, status and scope.
- `batch15_tv_ownership_2026-10-09.json`, `batch15_tv_metainfo_ownership_fields_2026-10-09.json`: saved scanner responses and ownership-field catalog search.
- `batch15_zacks_ownership_2026-10-09.json`: actual plugin output, with company identity and provider refresh timestamp.

Validation: `.venv/bin/python -m pytest tests/test_ownership_source_candidates.py -q` — three tests passed. No production source was promoted.
