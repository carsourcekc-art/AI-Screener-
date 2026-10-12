# Daily run safeguards and completion plan — October 12, 2026

Status: reviewed against GitHub main `4f7b30c256e90380edf298e64e75b9426724ef8b`. This is a concrete implementation and testing plan. No production changes or new schedules were made for this review.

## Main finding

The collector already has several real safeguards. The missing protection is a single supervisor that records progress throughout every stage, ends work that stops responding, and resumes from saved work without repeating a complete failed run.

A green GitHub workflow is not proof that stocks were collected. The two latest completed scheduled runs reviewed, `38313397070` and `38314019699`, were delayed **morning** triggers that arrived at 17:53 and 17:59 New York time. Both recorded `outside_window` and collected nothing. This was the intended protection against calling evening prices morning prices. They were not examples of a stuck collector. At the inspected commit, there was no October 12 evening snapshot or coverage report.

The configured evening target is 17:30 New York time, which is 16:30 Chicago time on October 12. The ordinary evening start window is 17:15–18:15 New York; the dispatcher permits explicitly labeled delayed evening collection until 23:59 New York. The morning window is 09:40–10:15 New York. Review timing with the user before changing it.

## Existing safeguards, verified in code

| Existing protection | Exact behavior | Remaining limitation |
|---|---|---|
| One daily workflow at a time | Workflow concurrency group; current work is not cancelled by a newer trigger | Queued triggers can arrive late; a queue is not a reliable execution-time guarantee |
| Hard workflow end | Job ends after 360 minutes | Too long to serve as a useful stall detector |
| Collector process end | Each dispatcher attempt has a 165-minute limit; termination signal followed by forced termination after 30 seconds | Two complete attempts can consume about 330 minutes; stage progress does not decide whether a retry is worthwhile |
| Bounded whole-run retries | At most two dispatcher attempts | A timeout reruns the dispatcher, not a checkpointed individual news or financial task |
| Late-start protection | Morning collection outside its window is rejected; delayed morning triggers cannot become evening runs | The final completion deadline is not uniformly enforced across every inner stage |
| Atomic run health | A temporary JSON file is renamed to the final file; start, completion, failure, and skipped statuses are recorded | No periodic progress record while the child collector is running |
| Failure cleanup | A workflow step converts an unfinished `started` marker to `failed` | A cancelled or killed runner may prevent cleanup; the next supervisor must recognize stale unfinished records |
| Failure publishing protection | Failed runs save run-health information rather than partially generated immutable data | Successful runs still need separate data completeness reporting; descriptive coverage does not validate accuracy |
| Yahoo request pacing | One shared client; at most two requests in flight; starts at least one second apart | Shared within one client/process, not a cross-job daily quota service |
| Yahoo retry cap | Each HTTP request gets at most one retry after a 429; 60-second shared cooldown | The production client is created without an overall deadline; the gate's optional deadline is used by bounded probes |
| Yahoo circuit breaker | Two total 429 responses stop optional research; four stop remaining Yahoo requests | Other provider stages need their own error stop rules |
| Optional Yahoo allowance | At most 1,000 actual optional research requests; current candidates go first | Current candidate work has no corresponding total request or stage-time allowance |
| Yahoo price chunks | Forty symbols per chunk; one download worker by default, two maximum; inner Yahoo threading disabled | A low-level hang still needs a process watchdog; collection of a cold broad price cache can legitimately take a long time |
| SEC request spacing | One shared SEC client allows at most eight starts per second, refuses redirects, includes gate waiting in request budget | This is a process-level gate; additional concurrent SEC jobs must share a quota or run sequentially |
| SEC insider stage deadline | Ninety seconds per stage; at most twenty seconds per issuer; individual HTTP timeouts are clipped to remaining time | This is too small to initialize complete six-month histories for hundreds of uncached companies |
| SEC insider request bounds | Index paging and uncached ownership documents are capped; verified XML survives later issuer failure | Incomplete issuer histories remain incomplete; a zero must not be substituted |
| Insider document cache | Verified XML is stored atomically; 45-day lifetime; maximum 4,000 documents and 128 megabytes | Six-month history retention and capacity need review before expecting complete coverage |
| Public news feed bounds | Two shared feeds; eight-second request timeout; at most 30 issuer discovery requests, four per issuer; 200 items and two megabytes per feed | Current feeds are short observed windows, not complete four-day coverage; one lock can serialize website discovery waits |
| Same-session news cache | Saved news is reused for the same market session | No persistent individual-article ledger rotating across four days |
| News failure distinction | Attempt outcomes distinguish source failures from successful searches with no usable matches | Preserve this distinction when adding providers; never turn source errors into verified absence of news |
| Gemini call allowance | At most four calls, including one retry for transient 502/503/504 errors; at most 40 tickers and 60,000 input characters per batch | A total digest-stage process deadline and a shared project quota are still needed |
| Gemini HTTP timeout | Five-second connection timeout and 45-second read timeout | HTTP read timeouts are not a complete wall-clock guarantee for every streaming or blocked operation |
| Other enrichment stage deadlines | Tested enrichment has 120-second and 35-second bounded portions | Several financial, news, price-recovery, and extended-price loops still use `as_completed` without a surrounding stage watchdog |
| Incremental price saves | Prices saved after completed stages and periodically during download chunks | Several other caches are saved only after an entire stage finishes |
| Atomic ordinary caches | Pickle caches are written to a temporary file then renamed | A crash before the stage-level save can lose completed ticker work |
| Immutable snapshots and picks | Existing evening snapshots are reused; already frozen picks are preserved | Any new progress or enrichment mechanism must keep this rule |
| Safe GitHub save | One retry after a save race; conflicts stop rather than overwrite; output artifacts retained 30 days | Artifacts are backup evidence, not by themselves the normal next-run checkpoint |

## Proposed supervisor and limits

These are **starting limits to test**, not proven runtime promises. Keep the current production limits until realistic validation shows the replacement can finish. Use monotonic elapsed time for deadlines; use timezone-aware timestamps for audit records.

| Work | Proposed initial maximum | Stop behavior |
|---|---|---|
| Warm evening collection | 120 minutes total, with five minutes reserved for validation and saving | Stop launching work before the save reserve; fail publication if required current-session price inputs are incomplete |
| Warm price updates | 30-minute stage ceiling | Save completed chunks; identify failed or stale prices; do not label stale prices current |
| Current-candidate financial collection | 60-minute stage ceiling | Save each completed company; retain exact missing-field reasons; source failures remain missing |
| News discovery and fallbacks | 20-minute stage ceiling | Keep verified stories already found; mark skipped providers and unchecked companies explicitly |
| Ordinary insider refresh | Five-minute stage ceiling, after six-month history is initialized | Save new verified documents and completeness cursor; leave incomplete estimates blank |
| Digest summaries | Four-minute stage ceiling and current four-call maximum | Keep titles and links when summaries fail; news-dependent picks are marked unavailable if their required interpretation is missing |
| Morning refresh | Fifteen minutes or the remaining allowed completion window, whichever is less | Stop and mark failed if required snapshot data cannot be collected in time |
| Separate initial insider history job | Thirty-minute chunks; maximum 1,200 uncached document requests per chunk initially | Save after each document; resume the unfinished issuers in the next bounded chunk |
| Research-only additions | Only remaining time after current candidate work; no more than existing optional request cap | Deferred without delaying daily publication |
| Outer evening process | 130-minute termination guard, 30-second forced-stop grace | Supervised child process group terminated; cleanup and cache save given their own bounded step |
| Entire evening workflow | 150-minute backstop once new limits are validated | Leave enough time for cache, health, artifacts, and safe save; no second full 120-minute attempt |

Stage ceilings are upper bounds sharing one overall deadline, not extra time added to it. A cold broad price-history build must be a separate explicitly labeled bounded catch-up task. It must not quietly consume the normal daily run's deadline or claim a smaller warm-run runtime.

Every network task should have a five-second connection timeout, a fifteen-second normal read timeout, and a thirty-second task wall-clock limit unless a tested provider requires a documented larger exception. Waiting for provider spacing or retry cooldown consumes the task and stage budgets. Limit normal source requests to one retry for a transient failure. Authentication failures are not retried. Respect `Retry-After` only when the wait fits the remaining budget.

Use per-provider controls, rather than parallel jobs that each assume they own the full quota. Keep SEC at eight starts per second or less. Keep current Yahoo one-second spacing and two-request maximum. Default new general news providers to one active request and conservative spacing until their documented allowances and sample results are verified. Store a redacted daily request ledger under provider name and date; account for actual pages and retries. No API key is written to progress, cache, URLs, or reports.

Stop a source after two rate-limit responses or three consecutive timeout/server failures in its stage. Record the reason and move to the next approved source; stop retrying that provider for the rest of the stage. A missing key records `not_configured`; it never causes a wait for user input during a scheduled run.

## Detect stalled work without mistaking slow work for a stall

1. A supervisor process writes a heartbeat every 30 seconds, independent of the collection worker. The heartbeat includes the active stage, completed and total companies, current task, elapsed time, time remaining, number of requests, verified results, and source failures.
2. Print one short progress line at least every 60 seconds. Example: `News: 180/300 checked; 95 with valid recent articles; 12 source failures; 8 minutes left.` Updating a file alone does not update the live GitHub log; both are needed.
3. Distinguish heartbeat from actual progress. A heartbeat that keeps changing while the same task remains blocked is not proof of productive work.
4. After 120 seconds with no task finishing or genuine progress, record a stall warning. Exempt only a documented cooldown with a known end time inside the remaining budget. After 180 seconds, terminate the stalled child task or stage, save prior completed work, and continue to a fallback or report an explicit failure.
5. Run blocking source work in a supervised process where necessary. Cancelling a Python future does not stop an already running thread; leaving a `ThreadPoolExecutor` can wait for a stuck thread. The supervisor must be able to end the child process group, then force termination after 15 seconds. Do not rely on `future.result(timeout=...)` alone.
6. Allow at most one restart of a failed stage **from its checkpoint** and only within the original overall deadline. Do not restart the whole collector merely because an optional news source timed out.
7. A new run recognizes a stale heartbeat from an older run as interrupted, never complete. It resumes compatible saved tasks using their session date, settings identity, source version, and data cutoff.

## Durable progress and checkpoints

Proposed files:

- `outputs/run_progress/<session>/<run_id>.json`: current stage, start and heartbeat times, counts, deadline, pending work, source stop reasons, and completion status.
- `data/enrichment/news/articles.jsonl`: individual verified stories, normalized company identity, canonical publisher link, publication timestamp, first observed timestamp, source, and validation status. Deduplicate before writing; derive newest three slots from the eligible four-day window.
- `state/enrichment/news_queue.json`: requested companies, completed providers, last successful discovery time, attempts, and remaining provider tasks. A cached old story does not suppress a new-story check.
- `state/enrichment/insider_queue.json`: issuer identifier, six-month start/end, index paging cursor, checked filings, missing filings, amendment resolution state, and last verified complete interval.
- Existing immutable SEC document cache: retain validated documents independently of completed issuer aggregates. Review capacity and expiry so a six-month catch-up does not evict its own earlier work.

Use temporary-file writes and atomic rename for JSON snapshots. Use a single serialized writer or atomic per-document files for article/document data; do not let several workers append to one file unsafely. Checkpoint after each completed task and at least once every 30 seconds. Preserve the existing cache save on success or failure. The supervisor must not depend on an unbounded final write to recover all progress.

## Data cutoff and publication rules

- Establish one explicit news cutoff and record it before a snapshot is frozen. Eligible publication times are between cutoff minus four days and cutoff; reject later articles. Also record first observation time so historical backtests cannot use information discovered after their decision time.
- Take the latest three **verified eligible distinct stories**, with newest first. Expiration, deduplication, and new-story discovery operate on individual records, not on a ticker-level four-day skip flag.
- Supplemental news discovered after the frozen decision cutoff goes into a later capture. Never edit old picks or quietly insert newly discovered news into earlier backtest inputs.
- Save and show `complete`, `partial`, `failed`, `outside_window`, and `existing` separately. A partial source response does not mean every company was checked.
- Required daily price inputs must meet a publication check. Optional fields can remain blank with a reason; strategies that require them follow their existing missing-input rules. Do not invent news sentiment, financial values, or insider zeros to allow picks.
- Insider six-month aggregates become valid only when the relevant indexes and eligible filings are complete and amendments are resolved. Four days of incremental filings cannot initialize six months of transaction history. Daily bulk indexes identify candidate filings but each ownership document still requires fetching and issuer verification.
- A plugin bridge is optional enrichment. Ordinary GitHub Python jobs cannot directly call ChatGPT's connected plugin tools. If the bridge is unavailable, the daily run ends on its own deadline with an explicit gap report.

## Acceptance tests before replacing current limits

| Test | Required evidence |
|---|---|
| Thirty to fifty actual filtered companies | Correct identities, verified dates and links, number with recent stories, provider failures, request count, elapsed time; do not require news for quiet companies |
| Full actual filtered list | All companies checked or explicitly marked unchecked; measure union coverage and new coverage from each source; no unbounded request amplification |
| At least three separate realistic daily runs | Include cold and warm caches and the GitHub environment; distinct session dates; report median and slowest completion time |
| Hung network child | Inject a call that never returns; watchdog stops it within the documented limit and saves completed work |
| Rate-limited provider | Inject repeated 429 responses; source stops within its request allowance and fallback proceeds |
| Long cooldown | A legitimate bounded cooldown is visible and does not trigger a false stall; a cooldown beyond deadline is refused |
| Crash and resume | Kill after saved tasks; next run resumes only unfinished compatible tasks and does not duplicate stories or filings |
| Corrupt checkpoint | Reject or quarantine a malformed file; do not invent completed work; valid prior document cache still usable |
| Wrong-company story | A tagged but unrelated company article is rejected |
| Expired or future news | Four-day expiration and cutoff enforced with timezone-aware values |
| Missing key or expired quota | Clear configuration/quota status; no retries that consume the whole run |
| Partial insider history | Aggregate stays missing; verified raw filings survive; next chunk continues |
| Duplicate delayed trigger | Existing immutable snapshot and frozen picks are reused; coverage report explicitly says existing |
| Remote save race | One bounded safe retry; conflict stops and artifacts preserve work |

Promote a source combination only after the tests show verified incremental coverage and reliable completion. Low coverage is not automatically a fetching failure: distinguish successful searches with no recent news from unknown coverage caused by blocked sources.

## User-facing updates during this project

Send concise progress at least every minute while active work continues. After each bounded research/test phase report what finished, what failed, what is saved, and the next task. Save the checkpoint and unfinished work before the conversation ends. Use short plain-language summaries rather than a log dump. Do not claim daily reliability merely because tests or a skipped workflow are green.

## Reviewed source files

GitHub commit-pinned workflow and scripts: `.github/workflows/daily-screener.yml`, `scripts/scheduled_dispatch.py`, `scripts/run_evening.py`, `scripts/run_morning.py`, `src/screener/calendar.py`, `config/system.json`, `collectors/sec_request_limiter.py`, `collectors/news_sources.py`, and `collectors/insider_access.py`.

Local source files were verified by Git blob hash against the same commit before review: `collectors/smcolab_extended.py` (`abc83a6f996b28e04f25f6749772cdffbf412319`), `src/screener/yahoo_requests.py` (`bc4abd59d461f2754c028cd2b43449eb4944f152`), and `src/screener/news_digest.py` (`5741dd737e6db64dc9a37f648278c4b3c25ed592`).
