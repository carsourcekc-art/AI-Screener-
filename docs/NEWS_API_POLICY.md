# News API run limits

Checked against provider documentation on 2026-10-20.

- The screener runs broad public feeds first, then Alpaca, then NewsData.
- Alpaca requests group up to 50 symbols. The screener cap is 16 per run, enough for 500 symbols at 10 calls. Alpaca documents a 200 requests/minute limit per account; this run cap is a local setting, not Alpaca's quota. See [Alpaca's API call limit](https://alpaca.markets/support/usage-limit-api-calls).
- The manual research screener sets a NewsData cap of 100 requests per run and waits at least 30.1 seconds between calls. NewsData documents 30 credits per 15 minutes and 200 credits per day on its free plan, with one credit used per request. These are provider limits; prior use of the same key can reduce what remains. Two 100-request runs fit the daily allowance only when no earlier requests used those credits. See [NewsData API documentation](https://newsdata.io/documentation).
- At that pace, 100 NewsData requests take about 50 minutes. The news stage has a 90-minute budget and the collector has a 120-minute budget. The source collection step allows 145 minutes and its job 160, leaving room for the separate 15-minute extras stage, discovery, saving and setup.
- If a provider fails or reaches its request cap, its partial result is recorded and collection continues with later sources. Public feeds run before keyed APIs; Alpaca runs before NewsData. A source limit can still leave some tickers without news.
- Gemini summarizes collected headlines; it does not discover news. The required combined run uses docs/RUN_FULL_SCREENER.txt: source collection, ChatGPT web/plugin research, then a short completion-only workflow that imports findings and asks Gemini to summarize new news. GitHub alone does not execute the conversation's tools.
- Previous full-run baseline (Run 14): 500 tickers in 58m54s; 1,962 Yahoo calls, 17 Alpaca price-history calls, 8 Alpaca news calls, and 20 NewsData calls all returned HTTP 200; Gemini produced 61 digests. These are request counts, not remaining account-credit balances. The current code-only changes made no provider requests. The next full run is needed to measure coverage and runtime with this pacing.
- Automatic runs remain paused. The next validation is a manual 500-ticker run after the user asks to start it.
