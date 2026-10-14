# Recovery checkpoint — October 13, 2026 Chicago

Recovered from the shared conversation and current GitHub state on October 14 UTC. This corrects the stopping point in the older October 13 backup; it does not replace completed field/source evidence.

## Latest actual stopping point

- October 13, 2:52 PM Chicago: Mike reported adding news credentials under the exact secret names `marketauxcom`, `newsdataio`, and `gnewsio`.
- 2:55 PM: Mike switched models, provided the secret-name screenshot, and authorized doing as much work as possible independently.
- 2:57 PM: the last substantive assistant update said the daily workflow was not passing those news secrets into the collector and that wiring/testing was being started.
- The shared conversation then contains redacted tool activity and repeated reports that the conversation froze. Started agents or announced changes do not establish completed implementation.
- Current main workflow independently confirms no Marketaux, NewsData, or GNews secret references. No new provider adapter/test result was found in the inspected main and Alpaca pilot trees, recent main commits, or recent workflow list. There were no open change requests returned. Unsaved work in the old conversation is not recovered.

## Completed and independently checked

- Existing source connection report records 666 tests plus 31 subtests, eight unchanged frozen prompts, and seven of eight complete SEC insider histories.
- LYTS amendment reconciliation and a compatible insider percentage denominator remain unresolved.
- Keyless news discovery previously verified zero fresh articles for the 30-stock sample; Yahoo fallback remains.
- Alpaca pilot run 38449314767 succeeded on `alpaca-news-pilot-2026-10-13`. Its actual logs report eight recent articles, five of 30 tickers covered, one page, HTTP 200, and 0.23 seconds. It is a separate pilot, not a daily integration.
- Main inspected at b232c456ff19efa2de2c6dd9ed78f59a9ebc1182. Its latest automated commit contains an outside-window health record, not a new collection. The preceding backup remains the detailed implementation/source history.

## Live scheduled state at inspection

Run 38490104512 was reported in progress at the Run screener step; code tests and frozen-prompt checks had succeeded. Run 38491676240 was pending and had no jobs returned. The running job's log download returned 404, so actual recent collector progress could not be verified. Do not call either run completed or healthy solely from its status.

## Resume next

1. Use the three exact existing secret names as workflow aliases, without requesting keys again or exposing their values.
2. Run a bounded isolated comparison of Marketaux, NewsData, GNews, and Alpaca on the same candidate membership and cutoff. Record original URLs, publication dates, identity checks, duplicates, incremental coverage, errors, limits, and runtime.
3. Connect only sources that demonstrate useful validated coverage; preserve Yahoo fallback and four-day ledger.
4. Resolve insider amendments and percentage inputs separately.
5. Verify a genuinely new full daily file, then reliability over three distinct sessions. Preserve accepted fields, frozen strategies, morning/evening separation, and immutable archives.

This recovery changed documentation only. No provider was connected or retested during recovery.

## Evidence

- Shared conversation: https://chatgpt.com/share/6acee8df-9068-83ea-8c33-17fbcf238d49
- Existing backup: docs/CONTINUATION_BACKUP_2026-10-13.txt
- Source result: docs/SOURCE_CONNECTION_2026-10-13.md
- Alpaca pilot: https://github.com/thedukeryan/AI-Screener-/actions/runs/38449314767
- Active daily run at inspection: https://github.com/thedukeryan/AI-Screener-/actions/runs/38490104512
