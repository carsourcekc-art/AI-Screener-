# Research sources and completion quality

This procedure restores the October17 matched-20 method. It supplements
FULL_RUN_PROCEDURE.md and PARALLEL_RESEARCH_PROCEDURE.md.

## Preferred missing-field research routes — bounded October25/26 pilot

These are coordinator research choices, not a replacement of working GitHub
collector adapters. The fresh public-page pilots used five news tickers
(GRC, NGVT, JOE, VIR, STGW) and a separate five field tickers
(GHM, NGVT, JOE, VIR, STGW). GRC/Gorman-Rupp and GHM/Graham are different
issuers. Reject a wrong-company result. The pilots imported no CSV values and
do not certify API/scraper reliability, exhaustive recall or all future dates.
The news comparison fixed an October25 cutoff; later field page snapshots are
current observations, not historical values at that cutoff.

| Need | First choice | Second choice | Verification / final fallback |
|---|---|---|---|
| Company news discovery | Individual broad web search plus Finviz ticker news | MarketBeat with strict issuer/name filtering | Original issuer IR/newsroom, SEC exhibit or original wire/reporting; verify title and original date before import |
| RSI and float gaps | Existing deterministic price-history calculation; Finviz for visible missing values | TradingView float cross-check | Existing bar history/provider with matching period and timestamp; otherwise leave the numeric field missing |
| EPS growth / LT Debt/Equity | Finviz as a compact candidate page | Issuer filings/releases with matched definitions and units | Exact filed components for deterministic calculation; do not force a vendor label into the frozen schema |
| Revenue Surprise % | Issuer reported actual plus evidence of pre-release consensus for the same fiscal period/basis | TradingView as a lead for matched actual/estimate inputs | Eligible free existing source with period/timing proof; otherwise retain missing |
| Confirmed upcoming Earnings Date | Issuer earnings announcement/calendar | TradingView/Finviz as discovery leads | Original issuer confirmation; distinguish release from call and reject dates before the saved cutoff |

Finviz exposed RSI and float on all five field pages, LT Debt/Equity on five,
and EPS this Y on four. TradingView float matched on five; reproducible next
earnings appeared on four, while JOE was inconsistent across captures.
TradingView revenue/estimate inputs on four and Finviz surprise labels lacked
sufficient visible fiscal-period/estimate-timing proof for approved revenue
surprise imports. Vendor labels require definition checks. A past Finviz
earnings date is not upcoming; a blank or conflicting date is unconfirmed.

Finviz and MarketBeat both surfaced dated news leads; page captures differed,
one Finviz page throttled, and MarketBeat had JOE name collisions. Yahoo news
direct opens failed for four intended tickers; a wrong-issuer fifth open was
discarded. Do not count failure as no news or repeat a restricted route for
every ticker. The dated reports NEWS_SOURCE_PILOT_2026-10-25.md and
FIELD_SOURCE_PILOT_2026-10-25.md retain item-level observations without a
recall claim. News original-source verification remains mandatory.

Prefer one company visit for multiple missing priority fields, recording a
separate outcome/date/unit/receipt for each. Financial Datasets or other
connected tools are eligible only when actually free and their returned field
semantics match; a tool name, marketing surprise label or readable page is not
proof of pre-release consensus. Never enable a paid fallback.

## Research that must actually happen

Use broad, individual company news searches across the entire saved date window.
Then check original issuer releases, SEC filings, original wire announcements or
original reporting. Company-specific Reuters or other original reporting is
eligible. An issuer archive alone cannot establish that no company news exists.
Yahoo, MarketBeat and Simply Wall St may lead to the original. Record only actual
queries and retrievals. Four independent company queries in one tool call are
fine; one query listing twenty tickers is insufficient.

When no eligible news is found, use a distinct route and inspect a relevant
dated source. Preserve blocked, no-data, outside-window and unresolved-candidate
outcomes separately. An in-window unresolved candidate cannot become no-news.
Individual old or uncertain articles go to the candidate ledger; other work
continues. The cutoff remains unchanged.

News and Earnings Date are supported fields. Do not use a financial definition
failure as a news result. A missing earnings confirmation is a data/source gap.
Earnings announcements may predate the news window but must predate the cutoff;
the confirmed event must meet the saved upcoming-date rule. Distinguish results
release from earnings call. Never substitute a third-party estimated date.
Negative equity is valid for the defined long-term debt/equity calculation;
zero equity and unmatched debt/equity inputs are invalid. Preserve EPS and
revenue basis, fiscal period and pre-release consensus requirements.

## Small assignments, automatic continuation

Use five explicit Luna low workers when available, with immutable ownership.
Give each worker at most20 tickers per child turn. After its checkpoint, the
coordinator automatically assigns that same worker its next chunk; no user
confirmation is needed. Do not ask one low-reasoning child to finish an entire
86-ticker assignment in one response. A worker's partial report is not its full
assignment completion. Recover its saved work and reassign only the remainder.

Supply actual available local paths or connector file paths. If a local file is
absent, fetch its known GitHub path. File absence in a partial checkout does not
mean the repository or authorization is absent. Workers write isolated files;
only the coordinator merges shared evidence, logs and state.

Use the current checkpoint schemas. Run the planner/merge checks before import.
Safe schema aliases are repaired without changing source facts; conflicting or
unsupported findings are flagged individually. Never invent a source date/time
to clear validation. Keep raw worker notes when adapting an older saved shape.

## Actual source receipts

New research logs use coverage_policy.version=2. Each source_checks entry needs
check_id, ticker, field, tool_name, action(search/open/plugin), route, actual
query or URL, status, receipt_ref and findings. Attempts reference their actual
source_check_ids. Search receipts explicitly identify individual:true. Findings
retain original publication precision/date, eligibility and the observed reason.
See tests/test_research_quality.py for validated examples.

Use real observation clocks. If a genuine saved call has no known fetch time,
preserve observation_time_status=unknown_actual_call_time, recorded_at_utc as
the actual worker review clock, and
clock_semantics=worker_review_time_not_fetch_time. Keep its real receipt_ref.
This does not turn a save/review time into a fetch time. Missing receipts are
not reconstructed from ticker lists or copied historical claims.

source_health.json separates returned calls from accepted field additions and
reports source domains, tools, errors, restrictions and pending quality checks.
Accepted additions come only from the actual importer report. Historical plugin
call totals remain unverified claims; current actual receipts are separate.

After a restricted/premium/authentication plugin response, stop that route for
the run and use public alternatives. Respect quota cooldowns. A single blocked
web URL stops repeated requests to that URL; it does not prove all pages on the
domain are blocked. Do not repeat a restricted plugin for every batch.
The old log recorded22 restricted Fly calls. Do not repeat that behavior.

Match the tool to the request. Zacks real-time news is not an archival search
tool under its current instructions. On this recovery, Alpha Vantage's actual
historical endpoint returned a premium-access/rate_limit error; one failure was
saved and public web work continued. Do not claim a useful plugin contribution
merely because its request returned or because documentation was read.

## Finish even when one execution route fails

Recheck current capabilities. An old statement that local code could not run
must not override a newly available Python environment. If GitHub jobs fail
before starting but local execution and the file connector work, download the
exact saved sources, verify their hashes, run focused checks and the completion
import locally, publish through the connector, then fetch and verify the saved
bytes at the actual commit. No new collection or workflow launch is required.

GitHub contents reads can return empty content for files over1MB. Use the
returned blob SHA with github_fetch_blob; do not treat an empty contents field
as an empty CSV. Preserve exact original bytes and check baseline hashes before
import. Never request a reconnect when file access is already working.

Gemini's secret is not exposed by the GitHub file connector. If no actual key or
working secret-backed job is available, preserve valid CSVs and report missing
summaries. A prompt cannot supply the key. Retry saved summaries only through a
working authorized route, without recollecting stocks.

Only verify-saved and the pinned receipt certify saved outputs. Pending research
stays partial. Complete-with-gaps does not claim every optional field filled,
exhaustive news coverage, independent certification of historical missing
receipts, or proved unattended daily operation. Daily schedules remain paused.

