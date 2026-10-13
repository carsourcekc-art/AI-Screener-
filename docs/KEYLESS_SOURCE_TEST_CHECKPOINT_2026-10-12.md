# Completed test checkpoint — October 12, 2026

All five diagnostic agents finished, including the later newspaper3k/Crawl4AI worker. The earlier in-progress note below is historical. Final comparison: [KEYLESS_SOURCE_RESULTS_2026-10-12.md](KEYLESS_SOURCE_RESULTS_2026-10-12.md); recovery: [CONTINUATION_BACKUP_2026-10-12.txt](CONTINUATION_BACKUP_2026-10-12.txt). Saved reports/evidence replace pending filenames. No worker is assumed to survive an ended conversation. No production integration was made in this phase.

# Keyless source test checkpoint — October12,2026

Mike explicitly authorized substantive live keyless/non-vendor news and insider tests with multiple agents. These tests are in progress, not production repairs. Shared news cutoff:2026-10-12T23:54:12.944591+00:00; start:2026-10-08T23:54:12.944591+00:00. Insider transaction window is180days ending at the same cutoff. Historical October9 snapshot is never edited.

Owners and files:
- Open News agent: install and real public-library Google/DuckDuckGo discovery, article extraction and publisher-date validation. Target docs/KEYLESS_OPEN_NEWS_TEST_2026-10-12.md and evidence/keyless_open_news_test_2026-10-12.json.
- Google library agent: actual pygooglenews and GNews Python calls and documented original-link resolution. Target docs/KEYLESS_GOOGLE_LIBRARY_TEST_2026-10-12.md and evidence/keyless_google_library_test_2026-10-12.json.
- Feeds/extraction agent: verified/current issuer and wire feeds, old/refreshed newscatcher catalog, Saurav feed and lightweight article extractors. Target docs/KEYLESS_FEED_EXTRACTION_TEST_2026-10-12.md and evidence/keyless_feed_extraction_test_2026-10-12.json.
- Insider agent: current raw-form collector, OpenInsider public table, independent SEC XML comparisons and dated proxy ownership checks. Target docs/KEYLESS_INSIDER_SOURCE_TEST_2026-10-12.md and evidence/keyless_insider_source_test_2026-10-12.json.
- Root: verify evidence, compare works/doesn't-work/not-tested separately, choose valuable components, save results and complete handoff/backup. No API account signup, paid services, proxy evasion or production deployment.

Interim findings (not final coverage): Open News1.0.4 installed and searches returned records, but its extraction can fall back to updated-date as publication. It also imports a decoder name missing in its installed decoder dependency, silently disabling Google-original-link resolution; one bounded compatibility adaptation is being tested. pygooglenews0.1.3 and GNews0.8.3 installed; pygooglenews appears to make two identical HTTP requests/search. Current insider tests cover eight actual candidates and verify source acceptance times.

Test controls: isolated installation<=60seconds plus at most one compatibility repair; source calls in bounded child processes<=8–10seconds; live stage<=8minutes; per-worker request caps45–55; source progress/checkpoint after each company/document; root progress at least every minute where possible. Read success, relevant issuer story, original URL, original date, complete insider manifest and valid ownership denominator remain separate measures. Raw RSS results are not verified news.

If interrupted, read this file, NEWS_SOURCE_SHORTLIST_2026-10-12.md, NEWS_SOURCE_FOLLOWUP_2026-10-12.md and COMPLETION_GAME_PLAN_2026-10-12.md; then inspect saved evidence files before repeating calls. A listed filename may be pending until final tests save. Do not infer that an agent remains running across a ended conversation. Preserve existing accepted fields, frozen strategies, missing-input rules and immutable snapshots.
