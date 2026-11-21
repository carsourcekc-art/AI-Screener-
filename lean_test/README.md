# Lean screener test

Manual small test only. The existing full screener is unchanged. No schedule or automatic production run.

In GitHub Actions select Lean Screener Prototype Test and choose 20, 50 or 100. Results are downloadable as an artifact. Local command: `python lean_test/run.py --sample 100`.

TradingView discovers one page of Nasdaq/NYSE stocks; it keeps US issuer rows and requests 26 named fields. Those source values retain `TV.` names; they are not asserted to be equivalent to Finviz. It does not yet fetch all available TradingView columns or a complete broad universe. Filters are provisional: the TradingView 10-day average volume may differ from the Finviz profile's average volume. The saved previous profile has no upper weekly performance limit, unlike the supplied Finviz URL. This sample is sorted alphabetically and is not representative of the complete universe.

The test outputs micro (<$300M), small ($300M to <$2B), mid ($2B to $10B inclusive), selected Finviz-style CSV, plus other only if necessary for missing or out-of-range market caps. Each shares the same columns. An initial checkpoint and output are written immediately after discovery and after each Finviz request; unexpected termination may still lose data between checkpoints. The selected file combines TradingView fields with Finviz screener data and its title, URL, news time and digest when present. Raw Finviz data is preserved in one JSON field. News dates are source text, not verified publication timestamps. News and digest availability can be empty.

This prototype does not yet implement Yahoo five-minute calculations, Alpaca trade counts, four-week news, complete TradingView field inventory or full-universe pagination. Missing fields stay NA. A successful test does not establish accuracy, provider reliability, complete universe, or coverage. It does not access paid services.
