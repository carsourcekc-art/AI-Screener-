# Sol review and implementation

The Sol batch is implemented. Three implementation agents and one separate
review agent worked on the same working version. No live screener run or model
API request was started. Automatic schedules remain off.

## Corrections

1. Fixed a startup error in Luna's new stage timer. The code read a variable
   before setting its scope, which would have stopped collection. Optional
   reporting failures now preserve the source CSV and accepted values.
2. Moved Finviz to one final pass over all selected retained rows. Stocks without
   accepted price history now receive the same missing field check. Existing
   values stay intact. Calls have an eight second wall limit, one second pacing,
   a 120 second stage limit and no hidden wrapper retries. Blocking or quota
   errors stop further calls. Current snapshots retain unknown source dates and
   their real retrieval times. Older sessions skip current snapshots.
3. Fixed article summary borrowing across slots and checkpoint merges. Changing
   an article clears summaries and digests attached to the old article. Generic
   quantum or crypto stories no longer qualify merely for mentioning quantum.
4. Accepted grouped evidence references only when every reference belongs to
   that ticker. Gemini now receives the supplied news summaries first. Source
   summaries remain labeled fallback text when Gemini cannot return a valid
   digest. Inputs and outputs are bounded, quota errors stop further attempts,
   and saved batch records show usage, omissions and rejection reasons.
5. Added an optional TradingView broad discovery path through the existing
   connector. Yahoo remains the default. Invalid pages, dates, identities or
   responses fall back to Yahoo. Raw snapshots are saved before numeric cuts.
6. Added a shared data contract for basic snapshots, selected detailed records
   and a future inactive long hold view. The long hold strategy is not built.
   Storage compression and retention are documented proposals only.

## Local evidence

The combined focused checks passed 166 tests and 53 subtests. All eight frozen
prompt files passed their check, and source compilation passed. A separate
review passed 31 overlapping regression tests and found no blocking issue.
Its remaining report write concern was corrected with an additional regression.
The final combined checks include that correction. Only existing pandas
performance and future compatibility warnings remained.

A replay of a saved Gemini response accepted all 19 returned summaries after
the reference fix; the old checker accepted seven. The model omitted three of
22 tickers. This replay used saved data and no model call. It establishes the
reference parsing correction, not the factual quality of every article.
The raw response from run 41245900496 was not available for assigning a precise
cause to each of its 11 missing digests. New batch records improve that evidence.

## Limits

Live coverage, reliability and elapsed time remain unmeasured for this version.
TradingView's primary US stock scope can differ from Yahoo's security types.
Existing Yahoo detail and history work continues because a current quote grid
cannot replace dated price history or certify earlier financial facts. No speed
improvement is promised before a live comparison.

Exact Insider Transactions and Institutional Transactions remain separate from
Form 4 activity estimates and incomplete holder samples. No new source was
invented for those fields. Groq and NVIDIA remain outside production routing.
Some SEC and other internal request and cache counts are still not reported;
the run report labels incomplete totals instead of guessing.

## One proposed manual comparison

Use 25 tickers and one fixed list for detailed collection. Capture Yahoo and
TradingView discovery snapshots for the same completed session, then run the
detailed collection only once. Keep GPT research off and bound Gemini to eight
attempts. Preserve the existing cache and record its state rather than wiping it.
This comparison requires Mike's explicit start; no request has been created.

Compare listing overlap and missing small stocks, security types, each field's
populated count, numeric and date differences, accepted Finviz fills, Gemini
outcomes, failures, quota waits and elapsed time. Mark provider dates unknown
where necessary. Treat the prior eight minute run as context because its date
and cache conditions differ. Do not infer a 500 ticker time by multiplying the
25 ticker result. Review the results before changing the default discovery path.
