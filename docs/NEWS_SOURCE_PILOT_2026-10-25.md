# Comparable news-surface pilot — Oct. 25, 2026 cutoff

## Scope and correction

Cutoff: Oct. 25, 2026 (date-only, America/Chicago as requested). Window: Sep. 27–Oct. 25 inclusive; buckets by age in calendar days: 0–7 (Oct. 18–25), 8–14 (Oct. 11–17), 15–21 (Oct. 4–10), 22–28 (Sep. 27–Oct. 3). Five actual sample tickers: GRC (Gorman-Rupp), NGVT (Ingevity), JOE (The St. Joe Company), VIR (Vir Biotechnology), STGW (Stagwell). Prior version mistakenly used GHM as a renamed GRC; GHM is Graham Corporation and is excluded from these counts.

Compared Finviz, Yahoo Finance, MarketBeat, with issuer/SEC sources for validation. 17 direct surface open requests were attempted: the initial 15 included three wrong-issuer GHM pages; two corrective GRC opens followed. This leaves 5 intended Finviz, 5 intended MarketBeat and 4 intended Yahoo opens, plus 3 discarded wrong-issuer requests. Issuer-source lookups were separate. Yahoo requests included GHM by mistake instead of GRC: GHM is excluded and only four Yahoo requests were for intended sample tickers. All four Yahoo news paths were inaccessible/429. Finviz pages opened for GRC, JOE, VIR, STGW; NGVT direct open hit 429. MarketBeat opened all five intended tickers. Results below are distinct issuer-originated items found by direct page text or linked original sources; repeats/syndications count once. These are observed minimums, not exhaustive source recall.

## Per-ticker evidence / observed original-company news

| Ticker | Finviz | MarketBeat | Yahoo direct | Primary verification |
|---|---|---|---|---|
| GRC | 2: Q3 results and dividend increase, both Oct. 23, bucket 0–7. https://finviz.com/news/407146/gorman-rupp-reports-third-quarter-2026-financial-results ; https://finviz.com/news/407150/gorman-rupp-company-announces-increase-in-quarterly-cash-dividend | 2 same originals Oct. 23, bucket 0–7; MarketBeat also had derivative analyst/price stories (not counted). | Blocked/inaccessible; not searched further | Company/SEC: https://www.gormanrupp.com/news ; https://www.sec.gov/Archives/edgar/data/42682/000119312526429546/grc-ex99.htm |
| NGVT | 1: Q3 earnings date notice Oct. 7, bucket 15–21. https://finviz.com/news/399895/ingevity-announces-dates-for-third-quarter-2026-earnings-release-and-webcast | 1 same original Oct. 7, bucket 15–21; unrelated analyst target/stock items excluded. | Blocked/inaccessible | Official release https://www.ingevity.com/news/press-releases/ingevity-announces-dates-for-third-quarter-2026-earnings-release-and-webcast/ |
| JOE | 3 follow-up ticker-page items reported by coordinator: Oct. 22, Oct. 12, Oct. 6 (buckets 0–7, 8–14, 15–21); original page citation https://finviz.com/stock?t=JOE. Earlier captured page view was stale. | 1 original Oct. 12, bucket 8–14, plus many same-name St. Joseph sports/local stories and JOE price commentary excluded. | Blocked/inaccessible | Official IR results also show Oct. 22 leadership appointments (bucket 0–7); https://ir.joe.com/press-releases |
| VIR | 3: Gilead collaboration Oct. 14 (8–14), FDA fast-track Oct. 8 and CMO appointment Oct. 7 (both 15–21). | At least 3 same issuer items, same dates/buckets; several derivative price/rating items excluded. | Blocked/inaccessible | Official IR https://investors.vir.bio/overview/ ; SEC release https://www.sec.gov/Archives/edgar/data/1706431/000162828026065826/a2026-10x14_8xkxplatinumxp.htm |
| STGW | 1 confirmed: Palantir partnership Oct. 22, bucket 0–7 (page direct); other official stories surfaced in search, not counted. | 1 confirmed Oct. 16 appointment, bucket 8–14. Oct. 22 primary release not surfaced in captured excerpt, so not counted. | Blocked/inaccessible | Official release https://www.stagwellglobal.com/stagwell-stgw-and-palantir-pltr-expand-ai-partnership-to-transform-enterprise-marketing/ and archive https://www.stagwellglobal.com/news/ |

### Bucket summary (distinct originals located)

| Source | 0–7 | 8–14 | 15–21 | 22–28 | Total found | Access / caveat |
|---|---:|---:|---:|---:|---:|---|
| Finviz | 4 | 2 | 4 | 0 | 10 | Four ticker pages text-readable; NGVT direct page throttled but dated item found in indexed Finviz result; JOE initial/follow-up page discrepancy; syndicated aggregator. |
| MarketBeat | 2 | 3 | 3 | 0 | 8 | Five pages opened; JOE name collision generated unrelated local/sports articles. Derivative finance pieces excluded. |
| Yahoo direct pages | — | — | — | — | — | Four intended-ticker opens attempted (NGVT, JOE, VIR, STGW); inaccessible or 429; no counts. GHM was opened instead of GRC and excluded. Links visible inside MarketBeat are not direct Yahoo access. |
| Issuer IR/SEC | — | — | — | — | — | Verified representative releases listed per ticker above; no aggregate claim, because the captured source receipts do not fully enumerate each company archive. |

Bucket totals are reconciled to the per-ticker rows. GRC releases are two distinct items. Finviz JOE follow-up and first capture differed; retain both observations. MarketBeat excerpt did not show Oct. 22 STGW. These are small-sample minimums and may reflect page/crawl limitations.

## Receipts

Direct opens: Finviz GHM page turn101view0 (wrong issuer; discarded), JOE turn101view6, VIR turn101view9, STGW turn101view12, GRC turn102view0; NGVT turn101view3 (429). Yahoo attempts were GHM turn101view1 (wrong ticker, excluded), NGVT turn101view4, JOE turn101view7, VIR turn101view10, STGW turn101view13 (inaccessible/429); GRC Yahoo page was not opened. MarketBeat GHM turn101view2 was wrong ticker and discarded; intended NGVT/JOE/VIR/STGW pages turn101view5, turn101view8, turn101view11, turn101view14; GRC turn102view1. MarketBeat checks: GRC turn105view0–turn105view1; NGVT turn102view4; JOE turn102view5; VIR turn102view6; STGW turn102view7. Finviz surfaced items turn103search0–turn103search6, turn103search23. Issuer verification: GRC turn105search1, turn105search5, turn105search11, turn105search16; JOE turn105search0, turn105search8; STGW turn105search2, turn105search12; VIR turn105search3–turn105search4.

## Provisional recommendation

Use Finviz as a discovery surface where the ticker timeline is accessible, MarketBeat as secondary discovery with strict company-identity filtering, then verify canonical title/date/link against issuer IR or a wire. Yahoo direct access is blocked in this environment; no ranking is justified. Website access does not establish dependable GitHub scraper access. Neither aggregator was certified for full recall or all weekly buckets in this pilot.
