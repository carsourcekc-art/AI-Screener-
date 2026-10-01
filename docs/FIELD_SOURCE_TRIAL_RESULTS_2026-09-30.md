# Short field/source trial results — September 30, 2026

Run: https://github.com/thedukeryan/AI-Screener-/actions/runs/36798555287

Output archive: https://github.com/thedukeryan/AI-Screener-/actions/runs/36798555287/artifacts/11134417737

Production and schedules remain unchanged. Live source sections took approximately 30 seconds combined. Nine checks passed in GitHub; twelve local tests passed after additional fallback checks. A successful workflow means the probes completed, not that every source returned usable data.

## September 29 comparison

| Field | Result | Limitation |
|---|---|---|
| Daily price | All three match exactly | Limited sample |
| Daily volume | All three within 0.04% | Limited sample |
| Year return | Inclusive 252 bars: LTRX 60.80178%, FEIM 162.23122%, SAIC 31.20139%; Finviz 60.80%, 162.23%, 31.20% | Calendar anniversary coincides here; another date is needed to establish the general counting rule |
| Four-hour return | Rolling four clock hours at the recorded PM cutoff: −1.11421%, −0.390625%, +0.47018%; Finviz −1.11%, −0.39%, +0.46% | All within 0.011 percentage points; exact Finviz quote time is unknown, and endpoint prices can be old |
| After-hours price | Eligible prices match all three Finviz rows | Odd-lot and prior-reference trades affect price eligibility |
| After-hours volume | Closing trade plus later extended trades: 92,040 / 28,886 / 129,466; Finviz 92,020 / 28,870 / 129,888 | Gaps 0.022%, 0.055%, 0.325%; not a verified universal Finviz rule |
| Trade count | Daily, regular-session, and regular-session excluding odd lots did not match | Keep source labels; no canonical replacement |
| SEC shares/classes/insiders | Mapping and submissions returned HTTP 403 from GitHub | Live access blocked; saved WTTR/CRCT filing parsers previously verified share-class capitalization, but no new float or insider percentage |
| Analyst estimates | Yahoo returned 401 for all three. Nasdaq supplied current forecasts for LTRX/SAIC, not FEIM | Partial coverage; prior-year actual, accounting basis, and estimate vintage remain unverified |
| Revenue surprise | No verified actual/consensus pair | Still missing. FMP key absent, so authenticated FMP was not tested |
| News | Alpaca supplied issuer-specific articles for three of four samples. FEIM/APPS issuer RSS worked; direct wire URLs timed out | Generic quote-page URLs excluded; AI web retrieval verified the missing SAIC contract and LTRX board releases |

Nasdaq's lower after-hours volumes were largely explained. LTRX 7,142 and FEIM 4,135 exactly equal Alpaca's extended-condition volume excluding the closing auction. Finviz values are close to the closing-auction volume plus subsequent extended trades. SAIC still has a small provider difference. This does not establish either source as universally wrong.

Minute bars can omit intervals containing only trades that do not update prices. Summing minute bars therefore may not match daily volume or all trade counts. Timestamp and price-age flags were preserved.

## AI digest examples

FIELD_SOURCE_TRIAL_EVIDENCE_2026-09-30.json contains short AI-written summaries with URLs, publication timestamps, event dates, and freshness labels. They were produced by the AI agent in this conversation; no automated model call was deployed.

SAIC's same-day $742 million contract was verified from the issuer-distributed release through web retrieval. FEIM earnings and LTRX board news were labeled older context. APPS received no fabricated fresh digest.

No trial field was promoted to production. Additional-date comparisons are still needed before a general replacement. The original trial CSV's pre-auction minute close labeled Price must not be treated as the official daily close.
