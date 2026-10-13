# Latest completed stage — keyless tests, October 12, 2026

Five additional independent agents finished the requested live diagnostic phase. Current decisions/evidence: [KEYLESS_SOURCE_RESULTS_2026-10-12.md](KEYLESS_SOURCE_RESULTS_2026-10-12.md); full continuity instructions: [KEYLESS_HANDOFF_CORE_2026-10-12.md](KEYLESS_HANDOFF_CORE_2026-10-12.md); standalone backup: [CONTINUATION_BACKUP_2026-10-12.txt](CONTINUATION_BACKUP_2026-10-12.txt). Older completed tests below are separate historical stages; do not add their overlapping controls to new coverage.

Ready to implement: maintained article-date/issuer verification, verified issuer pages plus shared current wire feeds into a rolling ledger, and direct SEC complete-history catch-up. Optional bodies: newspaper3k/Open News; Crawl4AI HTTP works as an alternative. Not daily-ready: Google wrappers/resolver, OpenInsider here, unchanged newscatcher package. Exclude observed stale Saurav dataset. Further vendor keys are optional targeted gap tests, not a blanket block on keyless implementation. Full automated coverage ranking and three fresh daily sessions remain pending. Next agents should implement distinct reliability, news and insider tasks, with an independent validator; save each completed task. The current request's diagnostic delivery is finished without pretending these implementation tasks are deployed.

# Completion game plan — October 12, 2026

## Scope and current delivery

Mike authorized the individual-field audit, multiple-agent source research/tests, and a concrete daily-reliability plan. Four independent agents handled fields, news, insider history and run safeguards. Root reviews and saves the combined result. This phase changes research/evidence only; it does not claim a new news collector, rolling ledger, insider background worker or supervisor is deployed.

Read these current records:
- [FIELD_LIST_PLAIN_2026-10-12.md](FIELD_LIST_PLAIN_2026-10-12.md): phone-friendly individual field list with short process/fix descriptions.
- [INDIVIDUAL_FIELD_AUDIT_2026-10-12.md](INDIVIDUAL_FIELD_AUDIT_2026-10-12.md): every partially missing/unreliable user field individually, plus conditional helpers and all362 schema fields in evidence.
- [NEWS_COMBINATION_PILOT_2026-10-12.md](NEWS_COMBINATION_PILOT_2026-10-12.md): bounded actual-company source comparisons and limitations.
- [INSIDER_COMPLETION_PLAN_2026-10-12.md](INSIDER_COMPLETION_PLAN_2026-10-12.md): live warm-cache transaction recovery, missing ownership dependency, complete-history plan.
- [DAILY_RUN_SAFEGUARDS_PLAN_2026-10-12.md](DAILY_RUN_SAFEGUARDS_PLAN_2026-10-12.md): existing versus proposed watchdogs, deadlines and failure tests.
- [NEWS_SOURCE_SHORTLIST_2026-10-12.md](NEWS_SOURCE_SHORTLIST_2026-10-12.md): full current/prior API/library candidate registry.

Baseline coverage comes from the isolated241-row October9 validation artifact collected October11, before later fixes. It is not today's production coverage or a strictly historical fundamentals capture. The canonical committed evening file remains October9 with two rows; no committed morning output was found. The two latest successful scheduled workflows arrived outside their morning window and collected nothing. A new daily output is a separate mandatory acceptance step.

## Completed tests in this phase

- All362 saved columns matched the audit inventory with no omitted schema fields. The readable list has109 individual main/diagnostic rows;100 optional helpers are separately inventoried. Fifty primary problem rows are identified, but further availability gaps are also listed, so do not label the remaining rows all working.
- News sample completed30company search attempts in two checkpointed workers:26successful searches,four failures,178raw discovery records. Different legal-name/normalized-name queries are disclosed; this is not a controlled same-query vendor comparison. Four selected company articles had original publisher links and offset-aware publication metadata checked manually. Automatic Google original-link/date completion remains zero; keyed vendor candidates remain untested.
- Initial news worker retained19company checkpoints at273.315seconds before coordinator stop. The remaining11finished in49.955seconds under a separate150second ceiling. Saved evidence distinguishes main/continuation/side experiments and logical request counts from older automatic redirect hops.
- Insider warm-cache check recovered complete purchase/sale counts,shares,values and latest-person details for two issuers. Three successful HTTPcalls reused29verified documents and saved one new document. Both percentage estimates remained blank because insider ownership was missing. This is not full-universe coverage.
- Final reviewed research harness passed an offline injected60second hang: one-second stagebudget ended in1.005seconds,killed the child worker and saved a valid partial result. No external request was made. Evidence: [news_pilot_watchdog_test_2026-10-12.json](evidence/news_pilot_watchdog_test_2026-10-12.json).

## Working order

### Stage1: make failures truthful and work bounded

Owner: reliability agent, with root integration/review. This comes before increasing providers or request volume.

- Add an independent progress record every30seconds and a short live line every60seconds.
- Supervise potentially blocking source calls in child processes; waiting on a future does not stop a hung thread.
- Stop source attempts at a shared monotonic deadline, preserve completed tasks, and release explicit unchecked/failed status.
- Add process-level per-stage limits, one transient retry per request, provider rate-limit/server-failure stop rules, and one checkpointed stage restart inside the original deadline. Remove repeated full-run retries only after supervisor validation.
- Correct analyst-action errors that currently can appear as zero, and unavailable-news flags that can appear as false. Preserve existing boolean schema where necessary and require explicit availability beside it; do not change frozen pick rules without their documented review.
- Review earnings-revision missing-side handling and fiscal-date labeling. These are general correctness checks, not ticker patches.
- Required current price inputs must be complete enough for publication. Optional failures remain missing; affected strategies follow existing missing-input rules.

Starting worker limits: eight-second network-task wall clock for research, conservative per-host spacing, explicit request caps, and no automatic quota resets. Production Yahoo keeps existing one-second spacing/two in-flight requests and bounded cooldowns. Research data at approximately4000–5000 stocks stays secondary.

### Stage2: select a reliable news combination

Owner: news-source agent; independent validation by field/review agent.

1. Use the same representative actual-company sample and fixed cutoff for every provider. Include quiet issuers, short names, large/small companies, companies with dated releases and known older/irrelevant results.
2. Test company-name normalization separately from source choice. Exact legal names can miss articles mentioning the ordinary brand; ticker-only searches can match unrelated words.
3. Shared wire feeds are fetched once. Reuse cached verified issuer endpoints. Compare Google RSS discovery and an adapted open-source newscatcher feed database without treating them as independent if they hit the same publishers.
4. With configured keys, add FreeNewsAPI.io and Massive. Eulerpool keyed news and Exa are next candidates, not required blockers for the keyless work.
5. For each source measure successful/failed searches, all companies actually checked, verified relevant articles, exact original publication date, useful original publisher URL, incremental company coverage, duplicated stories, latency and request/page/retry count.
6. Review every candidate result in the small pilot. A raw Google RSS hit, quote page, wrong-company tag or newer rediscovery date is not a verified recent article. Include genuine relevant dated company commentary; a story need not be a material catalyst to qualify as news.
7. Rank combinations by verified incremental coverage and completion reliability. Keep a source only when it adds usable results beyond existing sources or provides meaningful recovery on failures. Cheap quota alone is not proof of coverage.
8. Scale30–50→about150→full actual filtered list. Daily news priority includes all current candidates; no arbitrary fixed top50 omission. Mark any unchecked companies explicitly.
9. If no source adds enough verified coverage, record that outcome and request only the next targeted key/test; do not keep looping through providers indefinitely.

Keyless tests so far show useful discovery and serious date/link validation problems; they do not establish a production-ready winning combination. The keyed sources cannot be ranked until actually tested.

### Stage3: persistent rolling headlines, then summaries

Owner: news implementation agent. Reliability agent supplies the supervisor/checkpoint interface; root integrates.

- Store individual validated stories across runs with ticker/company identity, publisher, original URL, original publish time, first-observed time, source and checks.
- Keep up to three distinct newest eligible stories within cutoff minus four days through cutoff. Newly found stories push older valid stories down; expired stories are removed.
- A cached article never prevents discovery of newer adverse news. Reuse article downloads while still checking for new stories.
- Separate successful no-match, partial search, failed source and not searched. Do not force three stories per stock.
- Summarize only the initial news-independent candidate union and material alerts, using retrieved factual evidence. Preserve the existing four-call Gemini ceiling until measured need justifies a reviewed change.
- Apply existing news-dependent rules after enrichment and before freezing picks. Missing interpretation stays visible.
- A ChatGPT connector bridge is a separate optional actor; ordinary GitHub Python cannot call those tools directly. Daily collection must finish even if the bridge is unavailable.

### Stage4: complete insider histories and repair the denominator

Owner: insider agent, independently checked against original Securities and Exchange Commission filings.

Warm-cache tests recovered counts/shares/values and latest-person details for GRC and NGVT. Both transaction-percentage estimates remain missing because archived insider ownership is missing, despite available shares outstanding.

- Separate initial180-day catch-up from the daily screen. Start with ten-minute chunks, two issuer workers,100 actual HTTP attempts, one retry maximum and per-request wall-clock limits. Increase chunk capacity only after measuring it.
- Persist verified immutable filings and a per-issuer unfinished-document queue. Retain documents needed for the180-day window and linked amendments; size capacity from real counts rather than keep the existing45-day expiry unexamined.
- Complete all necessary metadata pages and original/amendment families before releasing aggregates. Unknown history is not zero.
- Use completed daily indexes for reconciliation, plus current submissions before the decision cutoff. That day's completed index appears late at night; it cannot be the only evening source.
- Match actual issuer identity from ownership XML. Index identifiers can describe reporter or filing agent.
- Preserve the existing TableI purchase/sale estimate definition. These codes cover market or private purchases/sales, not every ownership change.
- Independently validate dated ownership percentage and compatible share denominator. Annual proxy tables are a candidate, not an automatic equivalent to the retained all-insider field.
- A new net purchase/sale measure can be tested as a clearly named research input; never silently substitute it into the frozen percentage strategy.
- Daily work reads completed histories and downloads new eligible filings with a short budget. Enforce public filing acceptance time at the decision cutoff, not only the calendar date.

This stage has two separate coverage targets: complete transaction history and valid percentage inputs. One does not prove the other.

### Stage5: remaining individual source gaps

Owner: field agent. Follow the exact audit rows, rather than reopen every accepted field.

- Preserve accepted ratio, price, float, growth and technical calculations. Recover suitable missing source inputs where that is actually possible.
- Check partial analyst estimates/targets against successful no-coverage outcomes rather than label every blank a bug.
- Use dated primary financial facts for eligible missing financial inputs; preserve fiscal period, units and numerator/denominator definitions.
- Institutional transaction precision and trade count remain lower priority because current frozen strategies do not use them.
- Internal optional fallback columns and naturally undefined ratios do not become repair tasks merely because they are blank.
- Save each completed source fix with per-field evidence. Never merge guessed values or ticker-specific corrections.

## Supervisory limits and status updates

Use the detailed safeguards plan for implementation. These master defaults resolve differences between research recommendations:
- Heartbeat30seconds; human-readable progress60seconds.
- Each completed company/document checkpoints immediately.
- No-progress warning at120seconds and child/stage termination at180seconds, except a known bounded cooldown with a visible end time.
- Initial insider catch-up is ten minutes/100attempts. The safeguards document's larger30-minute/1200-request catch-up scenario is a possible later ceiling, not the first deployment default.
- Initial warm evening total target120minutes including a five-minute save reserve; outer130minutes/workflow150minutes only after measured validation. Stage budgets share one total deadline and are not added together.
- No faster production runtime is claimed. Cold price-history build is a separate bounded catch-up job.
- Never change an existing snapshot, collect morning data at evening prices, or turn a skipped green workflow into a successful fresh run.

Example update: "News:180/300 companies checked;95 with verified recent articles;12 source failures;8minutes remaining." It must show actual task progress as well as heartbeat.

A bounded pilot's independent offline hang check killed a60-second sleeping worker, ended in1.005seconds, and saved partial output. This proves that pilot mechanism, not a deployed production watchdog. Research-harness redirect, date, payload and post-sleep deadline checks are reviewed before saving.

## Acceptance before claiming finished

- Fresh collection, never only a reused or outside-window run.
- All actual filtered companies checked or explicitly listed as unchecked.
- No wrong-company, quote-page, stale/future publication or invented-zero acceptance in the reviewed sample.
- Every complete insider aggregate has full manifest coverage and checked amendment handling; at least ten completed issuers independently reconciled to original filings.
- Valid ownership denominators measured separately; the used percentage field must populate from its actual definition.
- Fault tests: hung call, rate limit, missing key, exhausted quota, crash/resume, corrupt checkpoint, wrong issuer, expired/future news, incomplete history and save conflict.
- Replay/frozen-prompt checks after implementation changes; separate existing strategy inputs from research alternatives.
- One isolated full filtered-list run in GitHub, then at least three distinct genuinely new scheduled sessions with measured median/slowest runtime, coverage, provider failure rates and checkpoint continuity.
- Do not require news on100% of quiet companies. Measure found known-current stories and successful searches independently.

## Keys and secure setup

No new key is needed for the ongoing audit, Google/company RSS, adapted feed-library work or direct Securities and Exchange Commission work.

For the next vendor comparison, preferred free keys are:
- FreeNewsAPI.io → proposed secret FREENEWSAPI_KEY.
- Massive → proposed secret MASSIVE_API_KEY.
Optional follow-ups:
- Eulerpool → EULERPOOL_API_KEY.
- Exa → EXA_API_KEY.

These are proposed adapter names, not a claim adapters already exist. Add keys through repository Settings→Secrets and variables→Actions→New repository secret. Do not paste keys in chat or commit files. Existing workflow references Gemini and other provider keys, but reference names alone do not establish current entitlement or quota. Missing keys must cause immediate not-configured status in scheduled runs.

No paid plan or account signup was performed. The implemented/source-ready/currently-tested labels in the linked documents stay separate.

