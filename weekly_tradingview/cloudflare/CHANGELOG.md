# Production activation record

## Live status (December 31, 2026, Central time)

TradingView A only: Cloudflare is active. Original GitHub cron is commented out, not deleted. Production workflow commit `2a069a0200fda065be4b55251970308602efb6c9`; exact previous workflow blob `97de5b39cfb3e71d5fe5b2d457006f3434d4a2c5`. New workflow blob `12a7fdb4f2dddb1e5767910c00b9275e016cc1e1`. The entire job body from its environment declaration onward is byte-for-byte unchanged. Run time allowance changed from 95 to 180 minutes; queued time is distinct from the execution limit. Manual dispatch and Drive settings unchanged. No new paid plan authorized.

Worker `tradingview-a-scheduler`, active version `ce663a79-306b-4ce5-a7d0-b17f493c0a8e`, deployment `2ef1f1d6-27b8-4d55-a420-d4224797f4c6`. Encrypted nonexpiring repository-scoped GitHub token bound as `GITHUB_TOKEN`. ENABLED=true. Cron `7,17,23,27,37,47,57 1-11 * * 2-6`, Central time gate 8:23 PM primary and 9:47 PM conditional backup. Public and version URLs both disabled. No manual screener launched. The temporary read-only version test returned HTTP 200 for identity, workflow, run history and monthly release, correct account and workflow, zero active runs. The temporary test URL was disabled. GitHub confirmed zero push runs for the cutover commit. Automatic dispatch and actual Drive saving still require observation of the next scheduled run.

Source, tests and original plan: [staged source and rollback notes](https://github.com/carsourcekc-art/AI-Screener-/tree/staged/tradingview-a-cloudflare-2026-12-31/weekly_tradingview/cloudflare). To revert, disable Cloudflare first (deploy disabled version `e8985194-9a34-478c-8d7d-578b717ed03c` and remove cron). Then restore the original schedule lines and job guard only, keeping any subsequent legitimate changes; do not restore the entire repository. If rolling back the timeout as well, restore 95 minutes only with user approval. Do not cancel active runs. B, Finviz, sources, schema and storage untouched.

---

## Original staged plan (historical)

# TradingView A Cloudflare scheduling change — 2026-12-31

## Status: staged, no production cutover yet
Only TradingView A (`carsourcekc-art/AI-Screener-`, main, `.github/workflows/tradingview_weekly.yml`) is in scope. B (`carsourcekc-art/Screener-`) remains paused. Finviz and all other workflow files, 193 field schema, sources, filters, storage, OIDC gateway, manual modes, push request paths, concurrency and publication logic are unchanged.

Baseline main commit: 2e46eb7dfb936da0c7acc83089a6825c4d36fb6d. Baseline workflow blob: 97de5b39cfb3e71d5fe5b2d457006f3434d4a2c5. Existing cron lines: 23 1, 23 2, 47 2, 47 3 UTC, Tue–Sat; timeout 95 min. The staged workflow comments out (does not delete) these cron lines, additionally blocks schedule jobs, changes timeout to 180 min, and labels workflow_dispatch run titles by existing mode (no new inputs). Underlying source-specific budgets remain unchanged. All code/credentials previously configured remain intact.

Cloudflare account: Michaelmt8665@gmail.com's Account. New worker only: tradingview-a-scheduler. The unrelated reliablelifts-ai Worker was not touched. Worker deployed with ENABLED=false and no cron schedules, public HTTP requests cannot start anything. No paid plan or product requested. Source and offline tests are in this branch. GitHub secret GITHUB_TOKEN must be created through the user's GitHub account and placed in the new Cloudflare Worker as an encrypted secret (not in repository code, chat or documentation). Fine-grained token for only AI-Screener-, Actions read/write and Contents read. No token value is recorded.

## Cutover procedure (not yet performed)
1. Verify token binding and actual read-only access to workflow state, run history and monthly release. Verify no active A run. If unable to verify stop and do not change main.
2. Compare production main to baseline and merge only the documented workflow diff, not unrelated files or old data. Keep native cron commented, preserve dispatch and push. No direct live test run.
3. Configure one free cron `7,17,23,27,37,47,57 1-11 * * 2-6` then enable Worker. It gates times using America/Chicago and both UTC offsets automatically. Primary 8:23 PM Central, conditional backup 9:47 PM Central, and checks through the 6 AM cutoff. Exactly one primary and one conditional backup maximum per session as identified by existing recovery/manual_snapshot dispatch run titles. Missing/failed primary permits backup; if active or queued, defer until next check; verified same-date Drive receipt prevents dispatch. A successful workflow without a verified receipt may be recovered. Market holidays are handled by existing native market calendar. No manual workflow call in setup. Public HTTP handler returns 404. API errors fail closed rather than starting a speculative run. GitHub Actions queue delays remain possible.
4. Verify state after cutover, then observe next organic automatic run and its Drive receipt. Do not manually start or cancel it. Track any token expiration separately. Cloudflare itself may delay cron propagation; don't announce successful scheduling until verified.

## Rollback
Disable new Worker by setting ENABLED=false first; set its cron list to empty if desired, without deleting Worker. Revert only scheduler cutover changes in the current workflow: uncomment the original four cron entries, remove schedule job guard, return timeout to 95 and remove run-name line if rolling back completely. Original exact workflow at baseline commit above. Keep the existing worker source, notes, production history, checkpoints and Drive authorization. Never restore the entire old repository or overwrite newer data. If rollback occurs during a run, do not cancel it. B and Finviz are never touched.

## Verification so far
Worker uploaded with no schedules and ENABLED=false; 15 offline assertions passed (DST, weekday boundaries, receipt match, primary/backup deduplication, active protection and disabled behavior), no production runs triggered. Actual GitHub credential and automatic dispatch/Drive upload are not yet verified. Next tasks (GitHub results layout and Drive organization) deliberately not started.

## Pages and Drive cleanup (December 31, 2026)

Updated `TRADINGVIEW_START_HERE.md` with the manual mode meanings and a direct link to the active December folder. Updated `TRADINGVIEW_RESULTS.md` to show the latest verified capture in a compact, phone friendly layout, with current GitHub and Drive links. The latest receipt was read from Drive before writing: trading date 2026-12-30, 2,446 tickers, 179 field entries, 765 new news records with title, URL, publisher and publication date filled for all 765, and Drive CSV and Parquet verified. The field guide documents 14 additional catalyst fields; this receipt does not contain them, so the page marks 193 as unconfirmed for this saved run.

Drive path is unchanged: the workflow's configured root contains the `daily` folder, then a month folder such as `2026-12`; each monthly dataset is cumulative. No production files were moved or renamed. The single `probe-52691818189.json` connection test was moved to Drive Trash (recoverable), and its now empty folder was renamed `Old connection test (empty)`. To reverse that cleanup, restore the JSON file from Drive Trash and rename the folder back to `connection-test`. No workflow, schedule, collection logic, schema, filters, CSV or Parquet files were changed.
