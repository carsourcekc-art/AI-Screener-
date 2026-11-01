# Run link and monitoring policy — November 1, 2026

The latest saved source validation is [run 41339682868](https://github.com/carsourcekc-art/AI-Screener-/actions/runs/41339682868).
It saved 25 rows with partial optional-field coverage. The pinned CSV is
[available here](https://github.com/carsourcekc-art/AI-Screener-/raw/a86b2a074304fb0d33b60dc1b8464ecaa78ba549/outputs/research/2026-10-30/41339682868/screener.csv).
The generic quote/profile news-title filter was repaired offline after that
run. Another live validation requires the user's explicit start; this work
did not dispatch a run or change schedules.

## Launch handoff

On an explicitly authorized future launch, the coordinator provides the
confirmed child source-run URL in the same response that confirms launch. The
request launcher writes that URL into its GitHub Actions job summary and
persists it as `source_run_url` in the request result. The child source-run URL
identifies the collection job; the request file and launcher job have separate
URLs. If the child run cannot be identified, report launch as unconfirmed and
do not send another dispatch while the first may have succeeded.

The launcher may make its existing bounded checks for up to 18 seconds after
one API dispatch to identify the child run. This confirms the launch and
produces the actual URL; it is not ongoing monitoring.

## Monitoring

After providing the link, ChatGPT does not continuously poll status, reread
logs, or send periodic progress messages. The user can monitor the linked
Actions page and request a status check. A bounded status or log check is
appropriate when the user asks for it or when it is needed to reproduce and
fix a concrete problem. Do not claim that ChatGPT will keep watching after
the active conversation ends; saved instructions cannot wake an inactive
conversation.

## Implementation and verification

`scripts/source_screener_request.py` now appends the confirmed child run ID and
URL to `GITHUB_STEP_SUMMARY`. Its existing result record and console output
continue to retain the run ID and URL. The focused source-launch tests cover
the summary link and ensure dispatch confirmation uses the returned child URL.
The source-launch and result-publication suites passed (13 and 4 tests); Python
compilation and the saved state JSON parse also passed. These are offline
checks and do not establish a live launch.

`docs/SCREENER_STATE.json` now points to run 41339682868, using the saved
`source_delivery.json`, `run_summary.json`, `health.json`, and the current
working-branch state. Historical run records remain intact. `AGENTS.md`,
`docs/RUN_FULL_SCREENER.txt`, and `docs/CONVERSATION_SETUP.md` state the current
link and monitoring rules and the no-new-run authorization. The request
launcher can write its summary only while the launcher workflow is active; the
coordinator still needs to provide the confirmed URL to the user in chat.

The current source fixes are implemented and offline-verified. Run 41339682868
validated the fresh-source cache mode but predates the generic quote/profile
title filter. Live validation of that filter is pending an explicit user start;
there is no authorized new run. The saved state keeps this pending validation
separate from future Finviz and API work. Finviz's retained-row eligibility
still needs review after a saved run recorded zero attempts and fills. Groq
and NVIDIA remain isolated comparison results rather than production
fallbacks; see the linked plans and comparison report in `SCREENER_STATE.json`.

No Actions workflow, provider, or source collection was run for this change.
