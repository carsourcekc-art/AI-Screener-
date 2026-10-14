# Bounded news discovery — October 13 Chicago / October 14 UTC

First resumed task completed and saved. This is an isolated source test, not a production integration or full daily snapshot.

Run: https://github.com/thedukeryan/AI-Screener-/actions/runs/38506142100
Code: 6da00bc89ec3189b9e1fad92e3049952b99c8229 on news-provider-recovery-2026-10-14.
All six local and GitHub guard tests passed. Live discovery completed in 8.188 seconds. Each request has an eight-second wall limit, no automatic retries, and a checkpoint after each batch.

| Provider | Actual result |
|---|---|
| Marketaux | Existing marketauxcom secret available. Six HTTP200 requests; 11 returned records; 10 unique eligible discovery URLs; company identity screened for seven of the 30 stocks. |
| Alpaca | Existing credentials available. One HTTP200 request; nine records; six eligible URLs; identity screened for five stocks. |
| NewsData | Existing newsdataio secret available. First five-stock request returned HTTP422. Stopped after one error; remaining stocks not queried. |
| GNews | Existing gnewsio secret available. First five-company request returned HTTP403. Stopped after one error; remaining stocks not queried. |

The combined Marketaux/Alpaca screened set is ten stocks. Strict full-company-name matching can undercount shortened company names. Provider dates/tags have not independently validated the original publisher page, so do not label these verified coverage or checked-zero companies. NewsData/GNews error bodies need a bounded, redacted diagnostic before determining entitlement, key validity or parameter cause. Do not ask Mike to recreate the existing keys.

Evidence: docs/evidence/news_provider_discovery_2026-10-14.json. The original four-day UTC cutoff is saved there. Candidate membership is the prior 30-stock source sample, not a new screener output. Old immutable snapshots and frozen strategies were not changed.

## Separately confirmed daily failures

Run38490104512 reached its165-minute collector deadline while still advancing price batches. It was slow, not proven stalled. Its failure-health save then failed because uncommitted generated changes prevented git rebase; the artifact11867117062 was preserved.
Run38491676240 failed before collection: test_progress_file_mtime_counts_without_stdout timed out with its0.2-second synthetic stall allowance. Other665tests and31subtests passed. Artifact11867925918 was preserved.

Next small tasks: capture redacted NewsData/GNews error details, independently verify useful returned publisher pages, then fix the demonstrated save/test defects. Diagnose slow Yahoo collection separately; extending the165-minute limit is not an accepted repair.
