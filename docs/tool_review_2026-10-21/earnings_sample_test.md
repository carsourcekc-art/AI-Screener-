# Earnings Date public-source sample test (2026-10-21)

Model: gpt-6-luna, low. This is a live-source spot check only; no CSV or queue edits.

Historical eligibility cutoff: run `39392576802`, `2026-10-19T23:59:59-04:00` (from reviewed-002 retry_queue.json). The source content must have been published by that time to qualify. Today's search results alone cannot prove when a page first became available, so no current-only observations below are backfilled as historical evidence.

Queries issued in one public web search: `TATT earnings date 2026 investor relations TAT Technologies`; `ATLQ earnings date 2026 investor relations Atlantic International`; `BGB earnings date 2026 investor relations Blackstone Strategic Credit Fund`.

| Ticker | Outcome against historical cutoff | Classification and source |
|---|---|---|
| TATT | Not eligible for the Oct 19 cutoff: issuer IR search result surfaces future 2026 releases and event listings. | TAT Technologies IR page: https://tat-technologies.com/investors/ shows results/releases on Mar 18 and May 20, 2026 and future event listings; these are subsequent to cutoff. Search also surfaced a third-party estimate for Nov 11, explicitly estimated/unconfirmed, which is not usable. Earlier issuer IR news result https://tat-technologies.com/investors/investors-news/ confirms a Nov 12, 2025 results announcement and Nov 13 webcast, but both predate this run window and do not establish the next date. Result date and webcast date must be kept distinct. |
| ATLQ | No eligible evidence. | Exact ticker query returned no matching issuer evidence; results pertained to Atlantic International Corp (ATLN, a different ticker) and are excluded. Atlantic's IR news page https://www.atlantic-international.com/news lists an FAQ asking when its next release is scheduled but search extract did not provide an answer. No confirmed result date, call date, or reliable estimated date found for ATLQ. |
| BGB | No eligible evidence. | Search results were ambiguous with Blackstone (BX), an unrelated issuer ticker. BGB is Blackstone Strategic Credit 2027 Term Fund. No issuer-confirmed earnings/result date found in eligible material. Search surfaced third-party board meeting information dated after the cutoff, which is ineligible and not evidence of a call/result date. |

Conclusion: the primary-source web path is useful for identity checking and distinguishing earnings-result release dates from webcast/call dates, but this sample provides no qualifying new historical Earnings Date values at the saved cutoff. Preserve blanks. Do not substitute analyst estimates or dates from similarly named tickers/funds.
