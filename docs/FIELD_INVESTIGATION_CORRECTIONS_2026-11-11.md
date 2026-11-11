# Field investigation corrections
Date: November 11, 2026
Branch: planning/api-improvements-20261029-oul8h6

## Why “exclude the closing auction and keep odd lots”
The Alpaca SIP response contains the 4:00 p.m. Eastern closing-auction trade. That is the final regular-session cross, not an after-hours trade. The old volume sum included it, which made the displayed After-Hours Volume much too high.

The corrected display calculation counts qualifying extended-hours T/U trades and leaves out the closing-auction condition. It still counts odd lots, meaning trades of fewer than 100 shares. In the saved October 30 replay, keeping those small trades made the result closer to Finviz.

## After-Hours Volume evidence
Independent reference: supplied October 30 Finviz file, 710 tickers. Saved screener run 41422503234 overlaps on 23 tickers. Replaying saved Alpaca SIP pages made no provider/API calls.

- Old calculation: median relative difference 622%; 0 of 23 within 5%.
- Candidate calculation: median relative difference 0.42%; 22 of 23 within 5%; 17 of 23 within 1%; largest gap 5.39%.
- Regression test: 3 local tests passed.
- Source and test were committed to the working branch: source fc8d6ddad5e4588641accb910c82ca962302c198; test f46716276916726b75e5b2cee793e10db3804c33.
- This is a working-branch change, not a default-branch/live screener confirmation. Keep the field “resolved in branch; production validation pending.”

## Insider Transactions
The screener already calls SEC Form 4 and sends a User-Agent. The saved test had no SEC 403/429 errors. SEC P/S trades are raw open-market buys and sells; Finviz’s field is a derived percentage change in insider holdings over an unpublished window. They are different measures, so the SEC route cannot be called a direct Finviz match. The existing Finviz fallback populated 93/100 rows in the saved October 30 output. The prior 0/25 source-recovery result was not the production output.

Status: the Finviz-comparable output route already exists. Do not label the SEC User-Agent as a missing fix. Keep SEC data as a separate raw transaction measure.

## Institutional Transactions
The 92/100 values in saved run 41422503234 came from the Finviz quote-field fallback (“Inst Trans”), so they are comparable because they use Finviz’s own displayed value. They were not independently calculated by Yahoo or another provider. The older 0/25 source-recovery snapshot came from a different test path; its exact run cause was not established.

Status: output is populated through the existing Finviz fallback. Do not describe 92/100 as an independent source match or use the old 0/25 snapshot alone to call production broken.

## Benchmark correction
The file `outputs/research/.../finviz.csv` is generated from the screener frame, so comparing it with `screener.csv` is not an independent Finviz benchmark. Any earlier “all six fields matched Finviz” statement based only on those two files is invalid and must not be relied on. Use the supplied `1030smuni.csv` as the independent October 30 reference. The screener run has 23 overlapping tickers. A fresh Finviz export would improve coverage.

