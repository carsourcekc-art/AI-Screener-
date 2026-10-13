# Keyless insider source tests — October 12, 2026

This is a source test, not a claim that the daily screener is repaired. No production code, strategies, or historical snapshots changed. Exact request details and transaction reconciliation are in `docs/evidence/keyless_insider_source_test_2026-10-12.json`; runnable diagnostic is `diagnostics/keyless_insider_source_test.py`.

Shared decision cutoff: **2026-10-12 23:54:12.944591 UTC**. The tested 180-day window starts April 15. Requests occurred after that cutoff, so every sampled required Form 4 acceptance timestamp was independently checked: none was later than cutoff. Existing production code only filters filing dates and still needs the timestamp safeguard. Diagnostic sample comes from the actual 241-stock October 9 validation candidates, not a convenient mega-cap list.

## Actual issuer results

| Company | Required filings in current 180-day manifest | Current collector result | Meaning for daily use |
|---|---:|---|---|
| Gorman-Rupp — GRC | 9 | Complete in 4.344 seconds; one sale line, 5,153 shares, $399,975.86 | Works with previously verified raw XML cache. Ownership is still missing, so percentage estimate stays blank. |
| Ingevity — NGVT | 21 | Complete in 3.222 seconds; ten sale lines, 23,297 shares, $1,760,091.88 | Works with previously verified raw XML cache. Ownership is still missing, so percentage estimate stays blank. |
| Adams Diversified Equity Fund — ADX | 0 | Checked no-filing zeros in 2.795 seconds | Valid absence of eligible filings, not a source failure. Does not prove zero ownership change. |
| Archimedes Tech SPAC Partners II — ATII | 0 | Checked no-filing zeros in 3.063 seconds | Same limitation as ADX. |
| LSI Industries — LYTS | 37 | Explicit amendment-reconciliation blocker in 3.316 seconds | Current parser refuses unsupported amendment history; counts remain missing. |
| FuelCell Energy — FCEL | 14 | Cold partial history stopped after 20.182 seconds | Five XML documents saved. A second 20.183-second pass reused all five and saved three more; total still incomplete. |
| Stagwell — STGW | 17 | Cold partial history stopped after 20.499 seconds | Five XML documents saved. Remaining history needs later bounded work. |
| Vir Biotechnology — VIR | 12 | Cold partial history stopped after 20.185 seconds | Three XML documents saved. Remaining history needs later bounded work. |

**Four of eight histories completed; only two had real sale activity.** These are mixed warm/cold sample results, not 50% expected universe coverage. For each completed trade issuer, a second parser independently read all eligible non-derivative purchase/sale lines from original SEC XML. All **30 required documents** were checked; purchase/sale counts, shares and values agreed exactly. Latest metadata and names are retained in the evidence, but this pass does not establish every field's universal precision.

The eight issuer indexes and all successful raw SEC documents returned HTTP 200. No SEC 403 or 429 occurred. The final FCEL/VIR request errors arose close to their 20-second issuer deadlines; the collector's generic “filing request failed” wording obscures this distinction. Do not report these as missing headers or quota failures.

## Source comparison

| Non-vendor option | Live outcome | Final screener value |
|---|---|---|
| Direct SEC submissions plus raw Form 4 XML, actual existing collector | Correct complete warm histories, checked empty histories, explicit cold/amended gaps | **Keep as primary.** Add durable catch-up scheduling and timestamp checks. |
| OpenInsider public screener: GRC, NGVT; NGVT company page | Three HTTP 502 responses, no usable table or SEC links | **Do not depend on it yet.** Access failed from this runner; this does not establish universal service failure. No numerical comparison was possible. |
| Gorman-Rupp 2026 primary proxy | Found dated directors/executive officers group: 3,041,444 shares, 11.6%, as of February 1 | Useful dated ownership evidence; not a safe current field replacement. |
| Ingevity 2026 primary proxy | Full document confirms group ownership below 1% excluding departed officer, approximately 1.0% including him, as of March 2 | Useful evidence, but not an exact current denominator. Different scope and award treatment need review. |
| edgartools 5.62.0 | Isolated install passed; parsed a real cached GRC sale correctly: August 26, 5,153 shares at $77.62 | **Useful independent parser.** Its default XML parser also fetches reporter metadata, so requests must be cached/gated. One controlled reporter request passed. Full-window/amendment coverage remains untested. |

Primary ownership sources:

- Gorman-Rupp: https://www.sec.gov/Archives/edgar/data/42682/000119312526118757/grc-20260323.htm
- Ingevity: https://www.sec.gov/Archives/edgar/data/1653477/000110465926029507/tmb-20260429xdef14a.htm

The initial Ingevity proxy read stopped at a 2-megabyte response limit and missed the ownership section. The full 4.92-megabyte document was rechecked successfully. A partial fetch is not evidence that the disclosure is absent.

## Implementation recommendation

1. Use direct SEC for complete transaction histories. Preserve every validated raw XML after partial passes; the FCEL resume test confirms those five documents were reused.
2. Run bounded catch-up before daily screening; round-robin incomplete issuers. Main screener reads complete saved histories and makes only bounded incremental updates. Increasing parallel calls alone does not remove the 20-second per-issuer limitation.
3. Add pending accession manifests, verified counts, next retry, last progress, deadline reason, and exact filing acceptance time. Partial totals remain missing.
4. Resolve LYTS and other realistic original/amendment families with independent fixtures before declaring complete. Replacing an amendment with an arbitrary latest filing is unacceptable.
5. Keep ownership recovery separate. Proxy group figures are dated and can include exercisable awards; existing current ownership estimates have a different scope. Never use nonfloat shares or “less than 1%” as an invented exact denominator.
6. Require a larger 30–50 issuer catch-up pilot, independent line checks, and three genuinely new scheduled runs before calling daily insider collection fixed. Previously saved/reused screener files do not pass this requirement.

## Bounds and reproducibility

37 total network attempts across the first pass, one bounded FCEL continuation pass, full proxy recheck and one edgartools reporter lookup; zero network retries. Requests were spaced at least 0.18 seconds by the single SEC agent. Each network task had a hard eight-second signal timer; initial stage ceiling was 420 seconds, with 50 total attempt allowance. Checkpoints were written after each issuer/source; no long loop occurred. First pass plus checks completed in about three minutes after capture. No keys, paid services, contact details in outputs, or source bypasses were used.

Run from a scratch checkout with the original validation artifact under `../latest_run` and verified seed documents under `../live_repair_cache`:

```sh
python diagnostics/keyless_insider_source_test.py --resume-one
```

The diagnostic rebuilds its isolated cache from the seed to retain the distinction between warm GRC/NGVT and cold additional issuers. The saved measured run used an equivalent separate continuation adapter, including one extra ticker-map request; this is disclosed in evidence. The additional library test used isolated installation with a 45-second setup limit and `diagnostics/keyless_edgartools_test.py` with a 20-second execution limit. It passed in 3.624 seconds after installation. An initial offline parse attempt raised `IdentityNotSetError` because edgartools implicitly requests reporting-owner submissions even when XML is already present. The successful parse allowed exactly one declared-identity, eight-second-bounded SEC reporter request; no transaction data was mocked. Compiled successfully. The diagnostic is intentionally separate from production.
