# Continue here — October 13 Chicago / October 14 UTC

## Applied and tested

NewsData company-query discovery and Alpaca batched news are now connected to the daily evening rolling news stage on main. Applied merge:4c6ac81a3da379b1fca21c5294db130535fd25ed, change request12. Main files were read back after merge. Existing Yahoo fallback, four-day expiry, original publisher URL/date verification, accepted fields, immutable snapshots and all eight frozen prompt files remain.

Final integration check38507590358 passed678tests plus31subtests and verified8frozen prompts. The actual integrated news stage visited30diagnostic stocks, returned independently publisher-verified headlines for15, and used49HTTP hops in about19seconds. All30rows correctly carried partial source coverage. There were15HTTP errors and1worker error, zero wall timeouts. Earlier integrated check38507444782 also returned15/30 in about21seconds. These are real news-stage launches, not full daily price/picks runs or proof of complete coverage.

NewsData used7successful company-query requests; Alpaca1successful request. NewsData's live endpoint rejected the documented symbol parameter, then rejected queries above100characters. Both observed issues are repaired through full company phrase queries and length-aware grouping. The stand-alone corrected discovery test returned37eligible URLs/16company matches; the combined three-source discovery set had20stocks, but discovery is not independently verified coverage.

## Connections and limits

- Exact existing keys are preserved through workflow aliases:newsdataio,marketauxcom,gnewsio. Do not request or disclose key values.
- NewsData and Alpaca are enabled. Each actual HTTP hop uses the existing8-second hard process wall limit, shared request budget, per-host failure stop and pacing. Each provider batch saves partial discovery/report files and emits actual progress. Daily caps are20NewsData calls and8Alpaca calls; the existing overall news-stage ceiling remains480seconds/1200requests. These are limits, not a promise of whole-universe coverage.
- Source discoveries enter the existing observed-link ledger. Only independently verified original publisher dates/identity can populate headlines. Provider tags alone do not establish identity; feed/API dates do not replace publisher date checks. Existing headlines still permit fresh discovery and expire after4days.
- Standard page-request headers were live tested; per-host circuit isolation allowed Benzinga verification after GuruFocus blocked access.
- GNews is not enabled:the actual API says account email verification is required. Mike needs to activate the existing account at https://gnews.io/dashboard. No new key is required by the current evidence.
- Marketaux is not enabled:the key and six live API calls worked, but its sampled GuruFocus original pages blocked verification with403responses. Preserve it as a tested potential backup, not a failed-key claim.

## Daily failure repairs and remaining problem

Run38490104512 made steady price-batch progress but exhausted the165-minute collection ceiling. This was a slow progressing collector, not proof GitHub itself froze. Its failure-health push also failed because dirty generated files prevented rebase. The workflow now uses --autostash; a real local git simulation proved that failure health publishes after a remote update while dirty partial scores remain local and are not published. Same-path conflicts still stop safely; artifacts preserve partial results.

Run38491676240 never collected:the progress-file test had a0.2-second synthetic stall limit and failed on the hosted runner. It now permits1second startup/progress tolerance while running1.5seconds, so file updates are still needed to avoid stalling. Full GitHub tests passed after this fix. Production180-second stall protection was not relaxed.

**Next task:repair daily price collection throughput.** Inspect actual Yahoo request counts, history batch size, cache coverage and request spacing. Keep broad required prices/volume, source-date guards and accepted fields. Do not merely extend the165-minute limit or claim a green skipped run produced a new snapshot. A genuinely new full evening file and three distinct-session reliability checks remain pending. Insider LYTS amendment/percentage work remains pending and was not changed here.

New main workflows started after applying the code. Their displayed running state alone is not evidence of progress or a completed snapshot. This chat does not need to remain active for GitHub jobs to finish.

## Durable evidence

- docs/evidence/news_integration_final_2026-10-14.json:final actual launch and provider details.
- docs/evidence/news_integration_launch_2026-10-14.json:earlier actual launch.
- docs/evidence/news_provider_rejections_2026-10-14.json:exact redacted rejection reasons.
- docs/evidence/newsdata_full_discovery_2026-10-14.json:corrected30-stock NewsData discovery.
- docs/evidence/news_provider_combined_discovery_2026-10-14.json:combined same-window discovery.
- docs/evidence/news_publisher_header_retest_2026-10-14.json and newsdata_publisher_sample_2026-10-14.json:bounded original-page tests and limitations.
- docs/RECOVERY_CHECKPOINT_2026-10-13.md:recovered chat stopping point.
- Older source inventory, accepted-field locks and insider evidence remain in docs/CONTINUATION_BACKUP_2026-10-13.txt and prior reports. Do not restart completed inventory.
