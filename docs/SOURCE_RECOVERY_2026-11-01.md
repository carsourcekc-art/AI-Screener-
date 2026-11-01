# Source recovery review

The saved comparison supports keeping the improved working screener and fixing
its remaining defects. No new collection or provider request was started for
this review. Automatic schedules remain off.

## Measured comparison

Runs 41245900496 and 41277256276 contain the same 25 tickers and the same
October 30 market session. Across the 72 original export columns, the latest
file loses no populated ticker and field pair. The complete counts are in
`evidence/source_recovery_field_comparison_20261101.csv`.

| Field | Previous filled | Latest filled |
| --- | ---: | ---: |
| Daily Digest | 11 | 22 |
| EPS Surprise | 22 | 23 |
| Insider Ownership | 24 | 25 |
| Institutional Ownership | 24 | 25 |
| News Title | 22 | 22 |
| Revenue Surprise | 22 | 22 |
| Insider Transactions | 0 | 0 |
| Institutional Transactions | 0 | 0 |

The latest QMCO headline correctly replaces an unrelated quantum and crypto
story. Beta changes on 23 tickers and one next quarter EPS estimate change
reflect different current snapshots; this review does not certify which live
provider value is more accurate. Equal coverage does not establish equal
accuracy. Both runs reused cached financial inputs, so neither is a clean
test of every financial source. Older 50 ticker samples use different lists
and conditions and cannot establish that the old code was better.

## Repairs

1. Fallback search articles entered a temporary candidate list but were absent
   from the observed story ledger used to build final news. The real merge
   reproduced that loss. Accepted fallback evidence now reaches news fields and
   the persistent cache. An undated repeat cannot erase dated API evidence.
2. Search results without a publication date previously stopped before original
   publisher verification. A directly matched company headline and public link
   can now receive the existing bounded publisher check. It cannot fill dated
   news until the publisher supplies a genuine eligible date. Future, expired,
   unrelated and unverified stories remain excluded. Tavily requests explicitly
   ask for publication dates, as supported by its current documentation:
   https://docs.tavily.com/documentation/api-reference/endpoint/search
3. News APIs and page reads use one HTTP client. The old report summed the
   shared transport count and its API breakdown, counting calls twice. The
   shared transport is now counted once, with provider attempts labeled as a
   breakdown. News work on retained rows without price history is also included.
   Missing receipts still make the overall total incomplete. Historical reports
   are left intact as original evidence.
4. TradingView detail enrichment already ran, as shown by the saved job log and
   field source metadata. Yahoo remained the broad discovery default. A missing
   TradingView receipt did not mean the detail adapter was disabled. New adapter
   receipts record provider requests, HTTP outcomes, exceptions and duration in
   the run directory, including TradingView and SEC routes that use this adapter.
   Other SEC paths are not claimed fully counted.
5. Added a fresh source option described below. It does not clear or reset
   provider quotas, credentials or the normal data cache.

## Fresh source tests

GitHub manual tests now default to `fresh_sources=true`. The source request
schema accepts the same explicit boolean. The CLI supports `--fresh-sources`
and `--no-fresh-sources`; direct CLI use retains its old cache default unless
the flag or `SCREENER_FRESH_SOURCES` is supplied.

A fresh test uses `.cache/research_run/<run_id>/fresh_sources` for data and
rolling news, skips legacy seeding, and skips normal cache restore and save.
The run records its cache mode in health and summary reports. Partial delivery
archives the isolated news rather than copying the older global news ledger.
The existing shared API usage and cooldown ledger remains active. The normal
cache and news history stay available for later ordinary runs. Provider side
caches cannot be controlled by this local option. Backups still run only when
their supported fields are needed, so a fresh test does not force every API.

Fresh tests measure source access and new responses. Saved fixture checks
measure deterministic code behavior. Ordinary cached runs measure normal
operation and cost. These are separate kinds of evidence.

## Remaining limits

Exact Insider Transactions and Institutional Transactions still lack proven
comparable total ownership inputs. Form 4 activity estimates must not fill
those exact fields. Some ratios are unavailable or inappropriate for financial
companies and funds. CTY history remains insufficient; PAGP failed the saved
Alpaca volume comparison and used fallback history. These are not silently
overridden to raise field counts.

Groq and NVIDIA remain outside production routing. Their saved comparison is
not a production integration. FMP and Linkup were reported unconfigured in the
latest source run; that does not prove a supplied key is invalid. No secret
values were retrieved. Tavily returned 104 raw records and zero eligible API
stories in that run. Its full raw response was not available through the file
reader during this review, so the exact rejection distribution is unconfirmed.
The repaired undated link path is supported by offline evidence, not a claimed
new live improvement.

## Validation and next action

The affected source, news, digest, delivery, request and workflow checks passed
165 tests and 41 subtests. All eight frozen prompt files passed verification
and changed source compiled.
Only existing dependency and pandas warnings remained.

No live collection, model API test, workflow dispatch or schedule change was
performed. A new test still requires Mike's explicit start and unique request.
Use the working branch and fresh sources for that source validation, then
review actual field fills, failures, cache modes and source receipts. Do not
recollect old runs or overwrite their CSVs to validate these repairs.
