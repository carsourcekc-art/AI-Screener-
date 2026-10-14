# Five-company news plugin pilot — October 14, 2026

**Result:** Bigdata.com found relevant recent headlines for **3/5** companies with blank news in the saved public-source diagnostic. The Fly found headlines for **2/5**, overlapping Bigdata. The combined result is **3/5**, not five.

| Company | Bigdata.com | The Fly |
|---|---|---|
| GRC — Gorman-Rupp | Generic pump-station result rejected | Old stories excluded |
| NGVT — Ingevity | Industry reports excluded | Latest search errored; dated results were old |
| JOE — St. Joe | Oct. 12 properties update | Same announcement found |
| VIR — Vir Biotechnology | Oct. 14 Gilead collaboration | Search errors |
| STGW — Stagwell | Oct. 14 ServiceNow collaboration | Same announcement found after changing search mode |

## Comparison scope

Fixed four-day window: October 10, 2026 19:17:44 UTC through October 14, 2026 19:17:44 UTC. Sample: the first five named companies in run [38622271875](https://github.com/thedukeryan/AI-Screener-/actions/runs/38622271875), artifact 11921564210. All five had blank news in that isolated public/keyless-source diagnostic. This is a different baseline from the 44/132 full compact news pass; those counts must not be combined.

The pilot made no NewsData or Alpaca calls. It used 13 Bigdata operations (five identity lookups, five searches, three document reads), ten The Fly searches (two query modes per company), and public-source verification. Plugin cost was not measured or assumed free.

## Verification and limits

- **JOE:** issuer-origin page confirms publication October 12 at 5:00 PM EDT: [St. Joe release](https://ir.joe.com/news-releases/news-release-details/st-joe-company-provides-preliminary-update-northwest-florida).
- **VIR:** the [company's filed release](https://www.sec.gov/Archives/edgar/data/1706431/000162828026065826/a2026-10x14_8xkxplatinumxp.htm) corroborates company/event and October 14 publication day. Exact original time/timezone remains pending. [Bigdata document](https://app.bigdata.com/documents/1303042CF1B4BAF10A658A2C07DA66A4).
- **STGW:** the [issuer-origin release](https://www.stagwellglobal.com/stagwell-stgw-closes-the-ai-marketing-execution-gap-with-servicenow/) and [ACCESS Newswire listing](https://www.accessnewswire.com/newsroom) corroborate title/date; the listing shows October 14, 9:32 AM, but timezone was not returned. Direct page open failed. [Bigdata document](https://app.bigdata.com/documents/7CB3EAAD00B868E68873279E1338D481).
- Original Business Wire pages could not be opened directly; search/issuer evidence was used and explicitly recorded.
- The Fly's older-results mode produced errors and old results. Latest-news mode found JOE/STGW, but NGVT/VIR still errored. Several timestamps repeated the same STGW story ID; deduplication/original-date guards are required.
- Bigdata returned generic industry/namesake noise, duplicate syndicated releases, and one STGW item after the cutoff. These were excluded.
- No match is not proof that no news exists. Five companies do not establish full-universe reliability.
- This tested news discovery only. Other fields, automatic plugin-to-GitHub import, scheduling and a cheaper model were not tested.
- No production CSV, immutable snapshot or collector code was changed.

## Next

Use plugins as a controlled supplement, with saved publisher links and original dates. Confirm pending original timestamps and prove a small import before automatic insertion. Bigdata is the stronger discovery candidate in this sample; The Fly is a secondary source with unresolved search errors.

Machine-readable results: [plugin-news-pilot-2026-10-14.json](plugin-news-pilot-2026-10-14.json).
