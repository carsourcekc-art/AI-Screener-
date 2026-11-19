# Lean Finviz Screener

A separate collector, built from the useful field definitions and selection
settings of the existing screener. It does not execute the existing collector,
research agents, summaries or digest stages.

Sources, in order: public Finviz pages, Yahoo unofficial quote/RSS interfaces,
then the public TradingView scanner. No subscription, key or paid data service
is used. There are two Python dependencies: requests and Beautiful Soup.

## Run

Open GitHub Actions, choose **Lean Finviz Screener**, then **Run workflow**.
Choose 25, 50 or 100 for a sample, or 0 for the complete universe.
Choose one to four weekly news buckets. Each contains at most two unique
stories with title, URL and original publication time. No articles are fetched.

For a ChatGPT launch, create exactly one unique JSON file under
`lean_screener/requests/`, containing `{"sample":0,"news_weeks":4}`.
Do not add a request during a code change. The request push launches GitHub
and needs no chat monitoring. Return the Actions page link and end the turn.
There are no schedules, automatic restarts or automatic resumptions.

Local equivalent: `python -m lean_screener.run --sample 50`.

## Files

Every unique run saves a complete collected universe, a selected list of up to
500, and micro, small and mid cap universes plus their selected lists. All
eight CSV files have identical columns. Full CSVs are downloadable in the
run artifact; compressed CSVs and a measured manifest are committed for history.
An empty selected list is valid and never relaxes filters to reach 500.
The broad universe has no numeric cap, price, float or performance prefilter.
Only NASDAQ/NYSE and US issuer discovery settings are requested. Local country,
exchange and security checks also apply to selections, so a dropped site filter
cannot silently add an ineligible company to the selected list.

The default current selection reuses `config/system.json` from legacy commit
`bafe375b294ba1c9780820838095f4acae5ece50`: cap $100M to $10B, price above $2,
average volume above 100K, float 7.5M to 140M, RVOL at least 0.7, week above
negative 5 percent, month above zero. Missing float is allowed. Shell companies
and known unsupported security types are excluded from selections.

The supplied Finviz URL has an additional weekly upper bound of negative
1 percent, absent from the saved current profile. That bound is retained as
`selection.max_week_performance_pct: null` rather than silently changing the
current screener rules. Set it to `-1` to reproduce that URL's upper bound.
The Finviz URL remains a field reference, not a paid endpoint.

Market cap groups default to below $300M, $300M to below $2B, and $2B to $10B.
Each group's smaller list applies the same current selection and a maximum
500. These are adjustable settings, not new trading strategies.

## Speed and honest gaps

Bulk Finviz embedded JSON provides all accessible selected fields together,
20 tickers per page. Four bounded workers collect quote/news and dilution pages.
The code reads the public page's own data; it does not call the paid export API.
News already obtained is reused for 42 days and reclassified by its publication
date. Structured dilution pages have a 24 hour cache with original source times.
Snapshots preserve capture time, per field sources and the dilution source date.

The run has a 45 minute work budget and request caps, with three minutes
reserved for backups. Yahoo quotes are requested in batches of 100 with up to
10,000 tickers; optional Yahoo RSS recovery is capped at 200 tickers per run.
TradingView uses batches of 200. These are settings, not coverage guarantees.
Blocked providers stop after three consecutive HTTP failures. No repeated
research, article processing or AI operations run in the background.

Unavailable, restricted, malformed or failed optional fields remain NA and
do not discard stocks or stop export. A broken or incomplete broad discovery
is explicitly PARTIAL_UNIVERSE or FAILED_NO_UNIVERSE, never full completion.
Publication dates outside the requested buckets and future dates are rejected.
Buckets use the existing calendar day convention: 0 through 7, 8 through 14,
15 through 21, and 22 through 28 days old at the saved New York cutoff.
Dates and news counts describe observed source results, not exhaustive coverage.

## Extra fields

`fields.py` is the exact column list. Beyond the supplied CSV it includes
shares outstanding; P/E, forward P/E, PEG, P/S, P/B, Price/Cash, Price/FCF,
EV/Sales; enterprise value; 3 and 5 year EPS and sales growth; TTM growth;
ROA, ROE and ROIC; dividend yield, payout and growth; 3 and 5 year performance;
cash per share; average dollar volume; IPO date; and target price.

Finviz's structured dilution page supplies its risk score, reported cash,
estimated current cash, cash runway, quarterly operating cash flow, dated
shelves, ATM capacity and sales, equity lines, warrants, convertibles, offering
status, offered shares, and the original financing cards with dates and links.
Finviz remains the source even when its page references an SEC document.
The collector does not fetch SEC or any fourth provider.

Share count changes for 3, 6 and 12 months use eligible exact quarterly source
observations with the same adjustment flag. Their basis is explicit, and
unadjusted changes can include splits. Missing or ambiguous comparisons stay NA.
Source quarterly history is retained for later review; no value is fabricated
from the latest undated count. A shelf capacity is not cash received. Offered
shares are not labeled actually issued. The Actual Shares Issued column stays
NA until an explicit reliable source value is supported. Headline financing matches are labeled
news matches and remain distinct from structured financing events.

## Validation and scope

The build uses saved real Finviz page fixtures and synthetic failure cases.
See `BUILD_RECEIPT.json` for the actual offline results. No full live collection
or speed guarantee is implied by parser tests. Recent conversation context
mentioned a November 12 field addition, but no matching implementation was
present on the accessible main or API test branch. Those field families were
reconstructed from the current Finviz page, without adding the old SEC source.

Existing production code, frozen strategies, outputs and schedules are untouched.
This is initially an independent folder and manual workflow in the current
repository. Repository visibility is unchanged. The folder and workflow can
later be copied to a separate public repository without the legacy code.
