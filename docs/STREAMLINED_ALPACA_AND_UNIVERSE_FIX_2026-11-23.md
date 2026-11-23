# Alpaca symbol recovery and universe sizes

Authorized: update the code, remove the Finviz maximum, prefer 500 to 1,000
selected stocks and roughly 2,500 to 3,000 in the broad universe.

The failed run 45173558966 sent Finviz ticker HEI-A unchanged in its first
100-symbol batch. Alpaca rejected it as invalid. A direct diagnostic using
HEI.A returned a daily SIP bar successfully. The old adapter did not translate
class tickers and both Alpaca phases stopped at the first failed batch.

This update normalizes that class suffix to a dot for Alpaca requests and maps
records back to the original Finviz ticker. Named invalid symbols from HTTP400
are recorded individually, removed from the request, and the remaining batch
is retried. Pagination is restarted without duplicate rows. Repeated named
symbol rejections do not disable the provider. Unrelated batch errors do not
cancel later batches unless a real provider stop or resource budget is reached.
HTTP status and provider explanation are retained with credentials redacted.

Finviz collection now has no default ticker maximum. The JSON setting is null;
CLI and workflow also accept all or zero. A positive limit is only an explicit
sample choice. The normal loop collects all provider pages, including more
than 500 or 1,000 matches. No screening filter was silently loosened. The
preferred count of 500 to 1,000 is recorded as a preference, not a ceiling.

Default broad discovery increases from 2,000 to 3,000. The existing cap groups,
Finviz-selected supplemental TV coverage, four sheets, field/source mappings,
raw snapshots and partial saves remain. Runtime/request budgets still bound
resource use and report interrupted collection honestly.

Validation: 39 offline checks passed, including the actual symbol-format case,
original ticker key recovery, isolated rejected symbols, continued provider
access after multiple rejections, credential-safe error recording, pagination
restart, and all 505 matches across 26 simulated Finviz pages. The previous
32 checks remain in the suite. No new live collection or schedule was started.
Exact Finviz equivalence for rolling four hour performance, SIP trade counts
and closing boundary volume remains unvalidated as documented previously.
