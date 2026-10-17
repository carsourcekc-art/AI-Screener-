# ChatGPT supplement test — October 17, 2026

**Recommendation: Luna low first, then selective verification/escalation.** This small sample did not justify an automatic expensive second pass.

| Setting | Raw news leads / 20 | Usable after independent review / 20 | Confirmed requested earnings events / 6 |
|---|---:|---:|---:|
| Luna low | 9 | 9 | 1 |
| Luna high | 8 | 6 | 2 |
| Sol 6.1 high | 2 | 2 | 1 |

These are discovery-plus-review results, not unattended model accuracy. Review included extra original-source retrievals and corrections. Luna low's nine include eight issuer announcements plus one Reuters report outside the narrower primary-release comparison scope. Luna high also found one verified marketing announcement, kept separately. Its DIBS lead lacked a publication date on the opened original and remains a candidate. One of six requested earnings searches was a fund, not applicable; Forrester's confirmation is an earnings-call date.

All settings used the same 20 previously blank-news stocks, four-day historical window (October 12–15), and source/action limits. No later news was inserted. The 20 were spread across the missing-news list, not selected because news was expected. A single sample cannot establish universal model or website rankings.

The same 11 Luna-low misses received a second pass: Luna low 68 seconds, Luna high 73 seconds, Sol high 93 seconds. The two Luna passes verified only the Vital Farms marketing campaign; Sol left it unverified. **Zero additional substantive news** was approved. First-pass Luna runtimes were not measured, so no first-pass speed comparison is valid.

## Saved outcome

A new copy of the existing 500-stock October 15 file retains every row and original data column. News increased **28 → 37**, and earnings-event dates **231 → 235**. This is a supplement to an old test, **not a fresh 500-stock run**.

- [Updated full data](../outputs/research/chatgpt_supplement/2026-10-17/extended_chatgpt_reviewed.csv): original 292 columns plus 11 provenance fields.
- [Updated 72-column export](../outputs/research/chatgpt_supplement/2026-10-17/screener_chatgpt_reviewed.csv): same compatibility schema; use the full file for precision/source metadata.
- [Evidence and withheld candidates](../outputs/research/chatgpt_supplement/2026-10-17/approved_evidence.json).
- [Scores, timings and limitations](../outputs/research/chatgpt_supplement/2026-10-17/comparison.json).

BIO's original October 14 release replaces a repost's October 15 date. SVC results are November 4; its call is November 5. Seven news items have a verified date but no clock time; no timestamps or article ages were invented. Exact timestamp evidence exists for AAL and HY. VITL is preserved in the ledger without inflating useful-news coverage. DIBS stays unverified. Missing-news results do not prove no news exists.

## Implementation and next test

Production no longer enables GPT API searches from an environment key; the workflow no longer passes that key. It saves `chatgpt_missing_fields.json` for this conversation to research. The new importer accepts reviewed news and issuer-confirmed earnings events, checks the historical window and baseline hash, fills blanks only, and writes a new file. Other numerical fields remain candidates until their definitions/dates are validated.

Gemini remains connected and can now consume date-only evidence honestly. New digests are pending; no live Gemini call was made here. Market report, four-hour calculation and five-year fixes remain installed, awaiting a new live measurement. TradingView remains a documented future starting-list option.

Next: **one manual 500-stock research run**, then compare every exact field's populated count, four-hour/five-year results, news provider requests/errors, Gemini outcomes, market report and runtime. All 12 workflows remain manual-only. No Actions run, financial-data API call or Bigdata request was launched for this trial. The connector here exposes no new workflow-dispatch action; start the next test using the research workflow's Run workflow control.

## Cost and source limits

Actual model tokens/credits are not exposed; runtime is not a cost meter. Official standard rates list Luna 2.5 input / 12.5 output credits per million tokens and Sol 6.1 50 / 250 (20× for equal uncached tokens). Reasoning, context, caching and tools change actual usage. API dollar prices do not represent subscription credits. Source-review and reviewer overhead are outside arm action counts. Source: https://learn.chatgpt.com/docs/pricing

Use broad search to find issuer newsrooms, SEC filings and original issuer releases. Yahoo, MarketBeat and Simply Wall St are useful leads; trace dates/facts to originals. Financial-plugin archival suitability remains unproven; no financial-plugin content calls were used. Bigdata stays excluded.

Validation: 40 focused local tests passed; one unchanged five-year gate test was omitted in the partial local checkout. All 500 tickers/order and unrelated values were verified preserved; hashes and counts are saved in validation.json. The previous complete GitHub suite remains historical evidence, not a fresh check of this change.
