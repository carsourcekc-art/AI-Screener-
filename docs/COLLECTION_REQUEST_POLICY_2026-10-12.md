# Daily-first collection and Yahoo pacing — 2026-10-12

Daily candidate detail requests now take priority over optional research. Broad daily price/volume capture remains intact. Detailed provider work is limited to every current price-stage candidate plus a stable 500-symbol research cohort. No cap is applied to current candidates and no frozen selection rules changed.

## Settings and behavior

Settings are saved under collection.request_policy in config/system.json and included in archive settings/checksums:

| Setting | Default |
|---|---|
| research_detail_limit | 500 listing symbols, chosen by a stable symbol hash |
| yahoo_max_inflight | 2 HTTP calls at most |
| yahoo_spacing_seconds | 1 second between HTTP starts |
| yahoo_cooldown_seconds | 60 seconds after HTTP 429 |
| yahoo_optional_request_limit | 1,000 HTTP calls across research detail stages |

The research cohort depends on the listing set, not returns or future outcomes. Daily candidates may overlap the cohort. It is not rotated each day; listing additions/removals can change membership. Lowering the research limit, including zero, never removes daily candidates.

Prices still cover the broad universe. Fundamentals, news, advanced fields, five-year histories and intraday detail pulls operate on the smaller selected detail set. At each detailed Yahoo stage, primary jobs finish before research jobs start. One shared browser-compatible yfinance session paces HTTP calls, including cookie, quote and news calls. Inner ticker threading is disabled; batches have at most 40 symbols. Morning intraday downloads use the same pacing and batch limits in their own process.

Each HTTP call gets at most one retry after 429. Two 429 responses disable further optional Yahoo research; four disable remaining Yahoo requests for the run. The research HTTP allowance also stops optional Yahoo work without stopping essential Yahoo calls. Access errors such as 401 are not blindly retried by the gate. Other providers retain their existing budgets and verified values.

Research limits can leave sampled rows partially enriched. Detailed rows carry Detail Collection Tier/Status; deferred rows retain the captured technical fields and daily bars, with PRICE_VOLUME_ONLY_DETAILS_DEFERRED and NOT_REQUESTED_RESEARCH_LIMIT. A missing daily candidate triggers an error rather than silent omission. Archive manifests record detail counts/cohort and HTTP spacing/status/count evidence. Expanded research views now have partial detail coverage; their row count is not full expanded-universe coverage. Available basic prices and volumes remain broad. Old immutable snapshots are not rewritten.

## Verification

- Full local suite: 604 tests and 31 subtests passed. Eight frozen prompts verified; all changed Python modules compiled.
- Includes 22 new policy tests covering actual GET/POST pacing, concurrency, cooldown/retry limits, session compatibility, ticker properties/methods, company-search scope, primary-before-research stages, batching, optional budgets, morning downloads and archive preservation. Existing ratio cache tests now load the real submission helper alongside the real production functions; their numerical assertions are retained.
- Offline replay of saved Oct9 input: detail work drops from 4,877 to 840 rows (82.8% reduction): 380 current price candidates and 460 additional research rows. All 241 final current members and their existing fields are unchanged. All 4,897 listing rows and 4,894 available daily-bar rows are retained; all available prices/volumes are unchanged. 4,037 technical rows explicitly defer detail work. Expanded replay contains 484 sufficiently evidenced rows, compared with the prior broad enriched 2,153. This is an offline replay, not a rewritten production file.
- Local four-symbol live probe returned SOURCE_INCOMPLETE: Yahoo returned two 429 responses before prices were available. Only three HTTP calls were made; cooldown and optional-stop evidence is saved. The gate worked, but live Yahoo access is not claimed restored.

Evidence: docs/evidence/collection_policy_replay_2026-10-12.json and docs/evidence/yahoo_pacing_live_2026-10-12.json. Yahoo Collection Policy Check runs the focused tests and a bounded read-only Yahoo probe from GitHub; provider availability is reported separately from code checks. The normal full suite still runs in existing GitHub checks.

## Next validation

Verify GitHub tests and its small source probe. Then check the next genuinely new scheduled evening output, archive counts, detail statuses, HTTP report and total runtime. A small source success or code-test pass does not establish full-universe reliability. The one-second setting is a starting point, not a guaranteed Yahoo allowance; a first broad history download can take much longer than before. Persistent Yahoo blocking remains an external limitation and missing values must remain explicit.

## Saved GitHub verification

Implementation commit 0e3ab4a1910626118a3a3aa4911cde9fe0f3d023 is applied on main; all 16 saved files were read back exactly. Daily Automated Screener [38238211295](https://github.com/thedukeryan/AI-Screener-/actions/runs/38238211295), Quick Enrichment Verification [38238211536](https://github.com/thedukeryan/AI-Screener-/actions/runs/38238211536), and Yahoo Collection Policy Check [38238211292](https://github.com/thedukeryan/AI-Screener-/actions/runs/38238211292) all succeeded. Both full checks confirm 604 tests and31 subtests passed; focused policy check confirms22 cases and8 frozen prompts. GitHub's live Yahoo probe returned both requested price histories, six HTTP calls, zero429 responses, and minimum measured spacing 1.000092 seconds. This verifies transport/source access from that runner, not full-scale reliability. The daily workflow explicitly reused the existing immutable Oct9 output; no new broad production collection is claimed. The local blocked probe remains separately recorded.

Consolidated saved evidence: docs/evidence/collection_policy_github_2026-10-12.json.
