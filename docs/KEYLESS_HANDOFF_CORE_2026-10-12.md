# Continue here — completed keyless testing, October 12, 2026

Repository: **thedukeryan/AI-Screener-**, main. Local session checkout: `/workspace/scratch/995d37e572d9/AI-Screener-` (partial checkout without local git metadata). Do not assume scratch survives. Durable GitHub reports/evidence are the authority. These October 12 filenames refer to the Chicago session even though tests/save crossed October 13 UTC.

Mike's latest request was to actually test non-API options with multiple agents, preserve all suggestions, list what works/does not, choose components worth adding, and create a backup. **That diagnostic work is complete. Production integration and full daily coverage are not complete.** No new key or paid service was required. No source account was created and no API key should be pasted into chat or committed.

## Read these before taking action

1. `docs/KEYLESS_SOURCE_RESULTS_2026-10-12.md`: current comparison, exact outcomes, integration decisions, limitations and evidence links.
2. `docs/CONTINUATION_BACKUP_2026-10-12.txt`: this core handoff plus full comparison, current source shortlist and individual-field list, for recovery without reading chat.
3. `docs/NEWS_SOURCE_SHORTLIST_2026-10-12.md`: preserves every supplied name, corrected links, keyed-source research, plugin results and unresolved candidates.
4. `docs/COMPLETION_GAME_PLAN_2026-10-12.md` and `docs/DAILY_RUN_SAFEGUARDS_PLAN_2026-10-12.md`: concrete remaining implementation/acceptance requirements.
5. `docs/FIELD_LIST_PLAIN_2026-10-12.md` and `docs/INDIVIDUAL_FIELD_AUDIT_2026-10-12.md`: exact individual fields, current process, missing/conditional status and suggested repairs. All 362 saved schema columns are in audit evidence; 109 main/diagnostic rows and 100 optional helpers are separately listed. Fifty primary problem rows are not a claim all others work.
6. `docs/AI_SCREENER_HANDOFF.md`, `docs/CONVERSATION_SETUP.md`, current field queue and accepted-field locks: operating rules and prior implementation history. Latest section supersedes older missing-field assertions.

## What actually worked

- Direct SEC Form 4: eight real candidates tested. GRC and NGVT complete with previously verified XML; ADX and ATII checked no filings. All 30 GRC/NGVT required documents independently parsed, with purchase/sale counts, shares and values matching. FCEL resumes reused five saved documents and added three, proving incremental progress but not completion. No SEC 403/429 in this test.
- BeautifulSoup/original publisher metadata: five known pages, four fresh dates and one correctly rejected stale story. Generic legal-suffix identity repair checked offline for St. Joe. Original publication must belong to the actual fetched article; dateModified is not datePublished.
- Verified issuer pages: reachable investor pages; Anixa primary press index had ten dated links, latest October 5 (no observed fresh release in the window).
- Current PRNewswire and GlobeNewswire public feeds parse. Each latest 20-item page matched zero of the prior 30-company sample; their value is shared low-cost discovery and future rolling accumulation, not demonstrated broad four-day coverage.
- Optional article extractors: Open News fetched five known controls; newspaper3k fetched/parsed three; Crawl4AI built-in HTTP strategy fetched two after using the runtime's normal proxy configuration. These extractors require known original URLs and independent identity/date checks.
- edgartools parsed one real cached Form 4 correctly after one controlled reporter metadata request. Useful second parser; hidden network calls need limits.
- Proxy statements provided dated group ownership evidence; they did not establish a compatible current percentage denominator.

## Concrete failures and unfinished tests

- Google wrappers returned discovery records but zero complete automatically verified original URL/date stories. pygooglenews: four of six raw-feed successes, repeated GET defect. GNews Python: one of six returned only a quote page, four timeouts and one error. Open News: eight of ten had raw records, zero resolved originals.
- Decoder import/function/parser mismatches were followed through, not merely noted. Compatible selectolax restored execution; five real links across agents still failed from timeout/302 without required metadata. No endless repair loop.
- DDGS issuer discovery had mostly wrong/old/relative-date results. Different exact-headline plus publisher-site fallback tried three queries; all hit eight-second deadlines.
- Saurav hosted endpoint failed; raw GitHub dataset successfully checked, newest May 2022. Exclude this dataset from current daily news.
- OpenInsider: three actual public routes 502. Failed in this runner, not a universal outage claim.
- LYTS Form 4 amendment history blocked complete aggregation. FCEL/STGW/VIR cold histories remained partial at 20-second issuer limits. Partial totals stay missing.
- Crawl4AI browser mode: actual call blocked by missing browser; one installation failed corrupted/truncated downloads. Browser collection not validated. HTTP mode did work.
- newspaper4k: install/import attempted, first missing dependency repaired, second missing dependency stopped. Not fully live-tested.
- Exact long Google topic RSS: accessible 46 records but zero sample-company matches. Not core company discovery.
- Newscatcher: 4,505-entry catalog read, current Globe endpoint worked, old URLs/package path not validated unchanged. **Personal use is allowed**; reliability is why unchanged deployment is not recommended.
- lite.cnn.com and individual news-please/fundus/news-crawler/news-crawl packages were not tested. Do not mark them rejected or pretend every listed service got a live test.

The five detailed agent reports, eight diagnostic Python harnesses, seven evidence JSON files and candidate fixture are saved with the comparison. Original shared four fresh article controls were reused across agents; do not multiply them into coverage. Counts measure separate discovery/extraction/history stages. Per-agent pacing was not globally serialized team traffic, and DDGS internals are opaque.

## Production state, already implemented changes and proof limits

- Last inspected canonical evening file remained October 9 with two rows, ADX/ASG. No new full October 12 evening or morning snapshot was found at these inspections. Latest green morning jobs arrived outside their collection window and did not collect. Reused/skipped files are not fresh-run success.
- Separate older 241-row full validation was collected October 11 for October 9, before later fixes. It is used for candidate membership and diagnosis, not strictly historical fundamentals/backtesting. Backup fixture `diagnostics/fixtures/keyless_candidates_2026-10-12.json` stores membership and archived inputs with this warning. It is not a new production file.
- Old 241-row field baseline: first-news coverage 5/241; second and third 4/241; digest absent. Insider Ownership and Institutional Ownership 161/241 but scope/accuracy unresolved. Transaction percentage absent. Eight transaction aggregates had seven checked-zero rows; latest-person fields absent. Earlier 223 invalid XML cases were before the parser repair, not current measured failure counts.
- SEC XML/timezone collision and strict provenance NaN serialization repaired in commit `0f9e65a661733e531264dd812410d0b9cae07bc2`. Existing SEC header gate was already adequate; latest keyless test confirms this sample did not fail for missing headers.
- Daily-first Yahoo/detail pacing implemented in `0e3ab4a1910626118a3a3aa4911cde9fe0f3d023`. All current price candidates remain eligible. Stable 500-symbol SHA256 research cohort is only extra detailed research; it does not force the daily screener to repeat the same 500 stocks. Broad price/archive universe remains approximately 4,900. Historical backtest enrichment is lower priority.
- Policy replay reduced 4,877 detail tasks to 840, preserving 380 price candidates, all 241 final members and available price data. Local 604 tests plus 31 subtests and eight frozen prompts passed. GitHub two-symbol actual Yahoo probe had zero rate errors, max two in-flight starts and one-second spacing. Full new daily runtime/coverage remains unvalidated.
- Field/source audit saved at `7a4758066be62d78c33658e274d9b53593bd37a5`; clarification/source links at `91d446f8fff19a4aa5838656f799d8dc0981c2fd`; initial bounded-test checkpoint at `f237068c19f606138ccc7d34a0312da2e3f312f4`. Final delivery commit is the commit containing this file; identify it from GitHub history, do not hardcode a guessed self-SHA.
- Accepted ratio, price, share, float, growth and technical fields stay accepted with recorded exceptions. Trades closed/unused; Institutional Transactions precision deprioritized. Do not reopen these for cosmetic Finviz differences. Preserve all eight frozen strategies, missing-input behavior, morning/evening separation and immutable snapshots.
- Prior seven-session strategy return discussion was a tiny equal-weight open-to-close/no-cost sample, not a robust performance finding; this phase did not recheck it. Coverage or green CI does not prove investment performance.

## Next implementation plan using separate agents

1. **Reliability agent:** shared source budget/deadline supervisor, actual progress counters, heartbeat every 30 seconds/live line 60 seconds, process-group termination, request caps, explicit stop reasons and durable checkpoints. Fix error-versus-no-match reporting before increasing source volume. Keep optional failures missing, reserve time for saving. Review analyst-action false zeros, unavailable-news false flags, earnings-revision missing-side zeros and fiscal-date mislabeling without altering frozen rules.
2. **News adapter agent:** maintained HTTP/feedparser/BeautifulSoup, verified issuer endpoint registry and press HTML indexes, current wire feeds into persistent four-day ledger. One bounded Google adapter only if original publisher links are recoverable; don’t add multiple wrappers as independent sources. Story fields: issuer/ticker/title/publisher/original URL/original publication/first observed/source/status. Canonical URL deduplication and exact timezone-aware cutoff. Keep up to three newest distinct valid stories; expired stories removed; cached stories never suppress a check for new adverse news.
3. **Insider agent:** separate durable 180-day catch-up queue, complete manifests, original/amendment family validation, raw XML retention and current acceptance timestamps. Start ten-minute chunks/100 actual HTTP attempts/two issuer workers, globally paced across workers. Warm daily path processes only new documents. No partial totals or inferred zero ownership. Compatible dated insider ownership and shares are a separate denominator workstream; dated proxy groups are not silent replacements for the used percentage field.
4. **Independent validation agent:** use the same 30–50 actual company sample, fixed window and known-current/stale/wrong-company controls; classify searched/no-news, blocked, partial and unchecked separately. Independently reconcile at least ten complete insider histories, including amendments. Count unique incremental verified issuer articles, not raw headlines. Scale to 150, then all current candidates. Root integrates and reviews non-overlapping files.
5. **Acceptance:** meaningful hang/rate-limit/crash-resume/corrupt-cache/expired-date/wrong-issuer/save-conflict checks, existing regression and frozen-prompt checks, isolated full filtered-list GitHub run, then three genuinely new scheduled sessions with coverage/runtime/source-error records. This request’s finished diagnostic backup does not need to wait three days; the daily reliability claim does.

Controls: warning after 120 seconds without task progress, terminate at 180 unless a finite visible cooldown is active. Child call wall limits; one diagnosed retry maximum; stages share total deadline. Proposed warm target 120 minutes including five-minute save reserve, outer 130/workflow 150 only after measured validation. These are proposed production limits, not deployed or measured guarantees. Cold broad research/history work belongs in separate bounded jobs. Keep evidence under diagnostics/docs to avoid production scripts-path triggers.

## All suggestions remain in scope

Earlier model responses (Copilot, Google web, Grok, Gemini, Perplexity, Bing, Deepseek, Muse, Meta, Glade) suggested slowing Yahoo, batching price pulls, screening before optional research, caching, ticker plus company queries, shared public feeds, direct SEC XML, bulk current/daily filing indexes, edgartools, public insider screeners and selected summaries. Preserve useful approaches but do not adopt unverified quota/unlimited-access claims or claim the five-success pattern proved rate limits. Real latest tests identify link/date, cold-history and amendment problems too.

Mike's complete API/library list, corrected links and advertised quotas is attached in the text backup and maintained in NEWS_SOURCE_SHORTLIST. Current vendor keys have not been tested: FreeNewsAPI.io, Massive/Polygon, Eulerpool keyed API, Exa, gnews.io, NewsData.io, TheNewsAPI, Currents, Marketaux, NewsRank, NewsAPI.org, NewsAPI.ai, commercial NewsCatcher, Webz.io, InsightSentry, Sentimentick. Finnhub, Alpha Vantage, API Ninjas and Alpaca are earlier suggestions, not proven new integrations. Alpaca is not selected and credentials are not assumed. GNews API allows personal-use free plan per prior docs; it is distinct from GNews Python. Commercial NewsCatcher is distinct from its open-source catalog.

Unresolved names: Headlinefeed.dev readable docs, Peixe.io identity/access, Oruk.ai current speech service versus older news descriptions, Juhe first-news-api entitlement. Corrected RealtyAPI spelling and firat→first links are retained. public-apis/public-apis and free-news-api/news-crawlers are directories, not news coverage services. Do not lose or overstate them.

Earlier insider alternatives Form4API, XOOMAR, Equibles, Tracefour, FilingPulse, stockdata.dev, Earnings Feed and Insidewell are retained but their actual account entitlements, six-month completeness and precise definitions remain unverified. OpenInsider now has actual failed access evidence. Direct SEC is the tested baseline.

Earlier connected-tool experiments: TipRanks useful articles/SEC links but wrong-company tags; The Fly dated events with selected registration link rather than original article; Bigdata bounded empty sample; Financial Datasets account zero credits; GDELT returned 429 and requested five-second spacing. They are optional complements, not demonstrated daily sources. GitHub Python cannot directly call ChatGPT connector tools. A plugin-search→GitHub bridge is a separate actor/workflow that must be built, source-verified and allowed to fail without stopping daily collection. Never treat plugin access in chat as deployed Python integration.

If keyless combination still leaves major verified discovery gaps, test one direct-link API on the same sample. Preferred previously documented free candidates are FreeNewsAPI.io/Massive; Eulerpool/Exa later. Add securely through GitHub Actions secrets, never chat. Keys are not prerequisites for implementing the working keyless components.

## Reproduction and continuity safeguards

Saved scripts contain actual executed calls, but use isolated scratch dependency paths. Read their reports, recreate clean dependency versions, and adapt input paths before rerunning. Some read the prior validation CSV; the membership fixture is not automatically wired into them. Verified warm insider seed XML was not uploaded; cold behavior must be measured if that cache is gone. Do not promise the 3–4 second warm-history times on a fresh checkout.

All saved evidence JSON parsed and eight new Python harnesses compiled. Live tests ran installed APIs and original public pages/XML; these are not mocked-success claims. No full copyrighted article text or credentials are included. Supplemental evidence limitations and bounded repairs remain visible. Do not repeat completed source research or relaunch a failed search loop merely because a conversation changed.

After every finished task, save code, evidence, status and next step to GitHub; use an expected-SHA/non-force main update and preserve concurrent work. Read back saved files. Update this handoff and source registry together. Give short progress updates while work runs. If a source is persistently blocked, save the concrete reason and continue the independent tasks.
