# Field batch 3 — 2026-10-08

## Outcome

Two useful calculated fields are implemented without new provider calls. A reusable SEC insider-input defect is repaired; Insider Transactions remains open until coverage and definition evidence are adequate. [FIELD_WORK_QUEUE.md](FIELD_WORK_QUEUE.md) now preserves the current existing-field repair queue and future additions. No individual ticker routing or output overrides were added.

## Calculated fields

- **Average Dollar Volume (20D):** arithmetic mean of each session's Close × Volume in the last 20 supplied completed daily bars, including target session, dollars/day. Uses the original window before bad OHLC rows are dropped. Requires all 20 close/volume observations to be finite, close positive and volume nonnegative; unknown volume is not filled with zero. This differs from Average Volume (20D), whose existing prior-session formula is unchanged.
- **ATR %:** existing 14-session Wilder Average True Range / target Close × 100, percentage points. Nonpositive/invalid price or missing ATR produces missing value. Existing ATR remains unchanged.
- Both headers are included in final collector column ordering and therefore available to full archive/current/expanded exports when new collection executes. Existing strategies are unchanged; adding fields does not mean frozen prompts use them.

Saved Yahoo-bar fixture calculation sanity check, **2026-09-29**, not a fresh market download or Finviz match:

| Ticker | Average Dollar Volume (20D), dollars/day | ATR % |
|---|---:|---:|
| SAIC | 57,862,366.73 | 2.9430 |
| LTRX | 7,371,297.66 | 5.4117 |
| FEIM | 31,675,870.14 | 6.2722 |

## SEC insider process repair

SEC filing display paths such as xslF345X06/form4.xml return formatted HTML, while the underlying form4.xml path returns ownership XML. The old XML parser cannot parse the display response. Remove only the known SEC stylesheet-directory prefix and retain the filename; support optional XML namespaces. Validate every fetched ownership document; an invalid or missing document returns incomplete-history status with missing aggregates, even when earlier filings parsed successfully. Same-session insider cache schema advances from 2 to 3 so earlier failed results do not hide the fix.

Primary evidence: [SEC filing index](https://www.sec.gov/Archives/edgar/data/1341439/000134143926000042/0001341439-26-000042-index.htm), [formatted document](https://www.sec.gov/Archives/edgar/data/1206104/000134143926000042/xslF345X06/form4.xml), and [raw document](https://www.sec.gov/Archives/edgar/data/1206104/000134143926000042/form4.xml). Bounded direct requests confirmed display HTTP 200 text/html, raw HTTP 200 text/xml. The 8,544-byte raw public filing is retained as tests/fixtures/sec_form4_raw_2026-06-02.xml; actual parser recovers Berg's May31 M-code transaction of 2,114 shares. It is a real parser fixture, not a P/S estimate accuracy test. A separate synthetic P-code test exercises actual fetch/parse/aggregate/estimate code end to end.

Bounded live issuer evidence:
- Three initial sample checks (ALGT/AAMI/ALNT) remained missing/unverified; do not infer population success.
- One diagnosed ALGT check using its actual public issuer CIK fetched submissions and two raw Form4 documents successfully (4.61/4.97/4.57 seconds), then the third document hit the existing 5-second read timeout. Actual production function correctly returned incomplete-history status with missing percentage/counts, rather than accepting partial output.
- No repeated collection or broader provider retry was launched. These samples do not establish a populated insider estimate or an overall coverage rate.
- Preserved Oct7 output flags: 168 filing-request failures, 109 histories above 20-filing limit, 6 no filings, 6 unparsed. Raw XML repair alone does not resolve all these categories.

## Still open

R18 depends on canonical Insider Transactions; the existing estimate mapping is preserved. Finviz documents this as change in total insider ownership ([definition](https://elite.finviz.com/help/screener)); the existing SEC P/S 180-day + current Yahoo ownership estimate is not assumed equal. Definition adequacy, amendments, security-class aggregation, missing share/price inputs, older submissions history and filing/request budgets remain next source-process tasks. More complete parsing is not an accuracy lock.

The next new current-profile output must show actual insider statuses/coverage after schema 3 before the family can be accepted. Broad archive runtime/coverage and revised Daily Digest provider success also still need their first new scheduled output. Do not overwrite Oct7 or treat duplicate-skipping CI as live verification.

## Validation and saving

110 tests and 22 subtests passed locally; eight frozen prompt files verified; collector compiled. New checks cover daily-product liquidity arithmetic (rather than product of averages), missing/negative/nonfinite volume, missing close without lookback extension, ATR normalization and nonpositive denominator, raw URL routing, actual SEC XML/namespaced parsing, and rejection of a partially fetched history.

Production code, tests, fixture and current queue are saved together on main with this report. Subsequent CI status can be recorded in the handoff without reopening passed local checks.

Post-save verification: implementation commit 71d28dbf3f5113f4eda85148de654776b30aaf7e is applied on main. Daily Automated Screener [37737333668](https://github.com/thedukeryan/AI-Screener-/actions/runs/37737333668) and Quick Enrichment Verification [37737333728](https://github.com/thedukeryan/AI-Screener-/actions/runs/37737333728) both succeeded. Daily logs confirm 110 tests and 22 subtests passed in 7.24 seconds, eight frozen prompts verified, and immutable Oct7 evening file skipped. Seven changed/new files read back exactly. New daily-column/insider population and broad archive/digest live evidence remain pending, not established by CI.
