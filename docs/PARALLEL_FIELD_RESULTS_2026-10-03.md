# Parallel field repair results — October 3, 2026

## What changed

Five agents tested separate field groups. Three new live-source jobs ran in parallel. Saved filings, trade snapshots and benchmark rows were reused for the other checks. Production strategies were not changed.

Live-source run: https://github.com/thedukeryan/AI-Screener-/actions/runs/37146862071
Combined integration run: https://github.com/thedukeryan/AI-Screener-/actions/runs/37147512444
All 37 integration checks and collector compilation passed. No full PM screener was run in this batch.

Benchmark: September 30 session; user export October 1, 03:53 Eastern. Current vendor responses are explicitly distinguished from original dated snapshots. Finviz was not scraped.

## Passing fixes added to the collector

| Exact field | Evidence | Production scope |
|---|---|---|
| Market Cap | Four saved SEC filing tests passed; largest difference 0.37% | Reviewed WTTR and CRCT class policies enabled; not a universal multiclass fix |
| Float % | Four tests passed; largest difference 0.014 percentage point | WTTR and CRCT use quarterly listed-class shares; cover-page share date is kept separately |
| Shares Outstanding | Four filings extracted; benchmark has no direct Shares Outstanding column | WTTR and CRCT listed-class values corrected; issuer cap components recorded separately |
| EPS Growth Quarter Over Quarter | LFCR -242.92% vs Finviz -243.04%; existing +25.11% was wrong | LFCR fiscal-calendar transition only; existing SEC fallback now explicitly includes LFCR |
| After-Hours Volume | 10/10 within1%; largest difference0.69% | Historical SIP execution sizes, administrative duplicate prints excluded; closing-auction volume included |
| After-Hours Close | 9/10 withinonecent; LTRX7.09 vs7.12 | Last eligible extended trade includes odd lots. LTRX vendor difference remains disclosed |
| After-Hours Change | 9/10 within0.004pp; LTRX differs0.4144pp | Same after-hours price vs regular close, source/timestamps retained |
| Short Interest Previous Month | Current and prior-month official files covered274/275 benchmark tickers | Same settlement region in prior calendar month, not merely previous biweekly report |
| Short Interest Change % | Recomputed from both verified snapshots | Correct calendar-month denominator; zero/missing denominator produces missing candidate |

Daily performance already works: existing Change matched275/275 within0.10 percentage point. Use it as the accepted daily alternative; no new calls are needed. Performance (4 Hours) is retained for compatibility, but remains unverified and is not declared fixed.

Beta and Analyst Recom from the previous patch remain enabled:252/266 within0.05 and256/258 within0.15 respectively. They still have explicit exceptions.

### Calculation details and limits

- Share parser accepts SEC numdotdecimal and num-dot-decimal formats, preserves nested facts, rejects issued/weighted-average shares and unrelated segment axes. WTTR capitalizes A; CRCT capitalizes A+B because of the reviewed economic rights. Both use A for float. No share quantities are hardcoded.
- Shares are applied before cap/float screening and reapplied after legacy enrichment. First WTTR/CRCT retrieval requires at most4requests; accession and same-day caches avoid repeat requests.
- LFCR uses loss available to common stockholders divided by diluted weighted-average shares from the same filing and compares fiscal quarters across its documented fiscal-year change. It does not silently pretend these were the same calendar quarters.
- After-hours collection has35second/12request caps; only complete batches are used. Incomplete batches preserve existing values and record errors. This does not promise coverage for every symbol within that budget.
- Short-history live validation used published links to September15 and August14 files. Their scheduled publication dates were September24 and August25, before the benchmark cutoff. The source is verified; Finviz does not provide a previous-month comparison column in this export.
- Source, effective date, fetch timestamp, raw evidence, formula and prior-value conflict records remain available in field_provenance.json. These are source-backed replacements, not a claim every future value will match Finviz.

## Tested and still unresolved

| Exact field | Latest outcome |
|---|---|
| Trades | Six additional count/filter methods failed across three complete raw-trade tickers; no consistent replacement |
| Institutional Ownership | Correct quarter and independent share denominators improved Nasdaq from1/6 to5/6 within3pp; FEIM still5.14pp off. Not promoted from this six-symbol sample |
| Institutional Transactions | All holders retrieved for six symbols, but mixed quarters prevented a trustworthy total |
| Insider Ownership | Complete recent Form4 activity cannot reconstruct all insider holdings, accounts and Form3-only holders |
| Insider Transactions | Full four-filing FEIM window retrieved. Candidate6monthP/S formula matches only when using benchmark insider holdings; therefore not an independent fix |
| News Title, News URL, News Timestamp | Issuer RSS filled MRVI's Alpaca gap. Strict direct-company news coverage only2/20; AOUT future article excluded; LPG source error recorded |
| Daily Digest | Two sourced AI summary samples generated, but automatic search/summary stage and broad coverage remain unfinished |
| EPS trailing values | Direct annual SEC EPS was tested and not a suitable TTM replacement |
| EPS Growth Quarter Over Quarter exceptions beyondLFCR | Ordinary unrounded SEC candidates4passes/3fails/4missing; passing four already matched viaTradingView. GYRE SEC independently supports GitHub, not the extreme Finviz value |
| Quick Ratio exceptions/coverage | SEC5passes/1fail/4missing/1noBenchmark in11issuer sample; earlier eligible-fact fix remains enabled. GYRE still differs |
| LT Debt/Equity | Aligned SEC candidate components still missing or discrepant; not replaced |
| Gross Margin exceptions | Latest SEC trial3passes/3fails/3missing/2noBenchmark; existing mostly matchingTradingView source retained |
| Operating Margin exceptions | SEC1pass/7fails/2missing/1noBenchmark; existing source retained |
| EV/EBITDA exceptions | Missing current debt/cash/preferred/noncontrolling components prevented reliable replacement |
| All-time high/low distances | High241/275 and low194/273 within0.10pp; split/reorganization and verysmall-baseline exceptions remain |

Margins, EV/EBITDA and most EPS values are generally populated and already close; the unresolved items above are their remaining ticker exceptions, not completely empty columns.

## Exact production files

- collectors/smcolab_extended.py — wires verified helpers, includes LFCR in SEC fallback, preserves internal evidence.
- collectors/sec_share_snapshots.py — SEC class/date parser, reviewed policies and cached exceptions.
- collectors/sec_fiscal_eps.py — guarded LFCR fiscal transition calculation.
- collectors/market_fields.py — bounded SIP after-hours collection and calculations.
- collectors/short_history_fields.py — verified prior calendar-month FINRA source and calculation.
- tests/test_sec_share_snapshots.py, tests/test_share_integration.py, tests/test_sec_fiscal_eps.py, tests/test_market_fields.py, tests/test_parallel_source_fields.py — source replay and failure preservation.
- tests/fixtures/ — small real-source excerpts and trade/financial/history comparison samples.

Diagnostic source jobs and news trial materials are saved separately; failed candidates are not enabled in production.
