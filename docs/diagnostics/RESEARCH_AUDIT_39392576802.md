# Research audit — run 39392576802

Recorded 2026-10-20T19:35:45.675Z. Independent document/schema audit plus bounded rechecks of existing evidence. No source collection, new bulk research, Gemini calls or schedule changes.

## Finding

The saved work is useful but must not yet be certified as 430 individually verified ticker searches. All 430 queued ticker rows have log entries covering all 813 queued fields. That measures recorded outcomes, not proven search depth.

| Check | Result |
|---|---|
| Log entries / unique keys | 815 / 815 |
| Extra keys outside queue | BRBR News Title; BRVE News Title |
| Outcomes | 360 no relevant result; 287 unsupported definition; 139 not applicable; 25 verified; 4 source errors |
| Saved evidence | 29: 11 news, 12 earnings dates, 6 financial values |
| Plugin calls recorded | Zacks 86; The Fly 22, restricted |
| Raw tool receipts | Not saved; exact actual call totals cannot be independently reconstructed from JSON |
| No-news entries without a specific dated explanation | 228 |
| Defective news outcomes | 18 use financial-input boilerplate; require a real news retry |
| Impossible log observation timestamps | 758 later than their own commit time |
| Impossible evidence observation timestamps | 24 later than their own commit time |

The final research log commit c081b77387119d0dcedc9bad5823532493505035 was created at 2026-10-20T19:14:09Z. Many saved checks claim later times through 2026-10-21T01:30Z. These are not valid actual observation times. Preserve the claims for audit, mark original observation times unknown, and use automatic clocks for all new calls. Do not substitute a commit time as a web observation time.

## Import defects found

- Twelve Earnings Date items use kind=field_value. The importer requires kind=earnings_date.
- Six financial items use legitimate date-only as_of values while the original importer incorrectly demands timezone timestamps. Fix date precision handling; do not invent clock times.
- Original metadata says PRI/PSBD were published Oct20, after cutoff. Bounded source rechecks found both original issuer announcements were released **Oct14**, so these can be repaired without using later facts.
- Eighteen news attempts in batch 17 were generated with financial-field logic. RTAC and RVII were incorrectly called not applicable for news because they are funds/acquisition entities. Preserve them as source errors with retry required until an actual news check is done.
- SIMO has valid-looking earnings evidence but no corresponding verified queued Earnings Date attempt; SIMO's queued News Title was incorrectly handled as a financial field. IRWD, TBBK and URGN news evidence is additional evidence outside their queued missing fields; retain as candidates and let missing-only importer preserve original populated fields.

## Existing evidence rechecks

The companion JSON lists exact zero-based evidence indices, source references, safe metadata repairs, verified input pairs and blocked checks. Sources successfully rechecked include AERO, AMC, BELFB, BRBR, CIGI, CLMT, IRWD, PRI, PSBD, RLI earnings schedule, SFBS earnings schedule, RWAY, TBBK, TNET, TPG, URGN, WEX, WLDN and ZYME. Several direct source pages remained blocked; a blocked audit fetch is not proof the prior content was false.

Confirmed correction sources:

- PRI: https://investors.primerica.com/news-events/press-releases/detail/387/primerica-schedules-third-quarter-2026-financial-results — Oct14 announcement, results Nov4, call Nov5.
- PSBD: https://www.palmersquarebdc.com/news-events/press-releases/detail/42/palmer-square-capital-bdc-inc-announces-third-quarter-2026-earnings-release-and-conference-call — footer Released Oct14; results Nov4.
- TNET: https://investor.trinet.com/news/news-details/2026/TriNet-to-Report-Third-Quarter-2026-Financial-Results-on-October-29/default.aspx — direct issuer announcement Oct15, results Oct29.
- WEX: https://www.nasdaq.com/press-release/wex-inc-release-third-quarter-2026-financial-results-october-28-2026-2026-10-14 — issuer Business Wire release reproduced by Nasdaq, published Oct14, results Oct28.
- ZYME: existing issuer URL confirms Oct15 publication date and Nov9 release. Use date precision unless the exact saved 06:00 time is independently confirmed.

## Recovery order

1. Preserve original evidence/log snapshots; apply safe schema/date corrections and retain uncertainty honestly.
2. Repair and run completion import; continue after individual rejected findings or optional Gemini errors.
3. Retry the 18 malformed news entries plus source errors and empty-source gaps. Use Luna low with exact disjoint assignments and real tool receipts.
4. Reconcile accepted import items to log outcomes; do not claim verified fields until the importer actually accepts them.
5. Keep all original rows/useful fields, verify saved final CSV hashes and produce a completion receipt.
6. In future runs, agents save separate batch files. One coordinator merges validated findings; an unavailable provider does not halt other workers.

No exact credit cost, elapsed runtime or acceleration factor can be confirmed from the saved files. Five research workers may reduce elapsed time, but provider limits, coordination and merge work prevent promising a fivefold gain. This audit did not measure that.

## Financial publication follow-up

Recorded 2026-10-20T19:39:39.443Z, GPT-6.1 Sol audit. Existing debt/equity source dates cleared: AMC SEC filing July23; BelFuse SEC filing Aug4; BellRing SEC filing Aug4; Colliers issuer release July30; Calumet SEC filing Aug7. Each SEC index links the exact previously checked document and June30 reporting period. The companion map records original index URLs and displayed acceptance text without inventing a timezone.

AERO's existing October17 ElFondo preview explicitly calls USD1.66bn Q3 revenue a consensus estimate; issuer actual revenue is USD1.619bn. This supports the saved method's pre-release secondary-consensus comparison. ElFondo labels the article automated market news and discloses no underlying revenue estimate vendor, contributor list or frozen raw forecasts. A Finnhub source label follows the EPS table and must not be asserted as the revenue consensus provider. Preserve that limitation; no direct estimates-API validation occurred.
