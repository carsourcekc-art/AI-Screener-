# Fresh full-run repairs — 2026-10-12

Recovered the interrupted save after inspecting fresh full run 38103394129. The fixes were still local; GitHub main remained at 820f504b941382ec2e7564af06140a4cda53d9e0 before this save.

## Fixed

- SEC Form 4 XML parsing used ET, which the collector later assigns to its Eastern timezone. Import ElementTree inside the parser so valid raw ownership XML parses in the actual runtime.
- Field provenance saving failed on unavailable numeric metadata. Convert missing and nonfinite metadata to JSON null during serialization, preserving source values and the output frame.
- In archive mode, prioritize current price-filter candidates in initial news requests and retry missing news only for final current-filter candidates. Archive requests remain recorded.
- Retry Gemini HTTP 502/503/504 once, counting retries within the existing four-call budget. Persistent failures and budget limits remain explicit.
- Disable inner Yahoo threads inside the existing outer five-year-history workers to prevent nested concurrency.

## Validation and limits

Before the interrupted save, the conversation reported 582 tests and 31 additional subtest checks passed. Those results are the prior local validation report; they are not a new GitHub check.
Eight new regression tests are included in tests/test_fresh_run_repairs.py and tests/test_news_digest.py.
Recovery compared the local changes against current GitHub files. Re-running pytest in the recovery environment was unavailable because pytest was not installed; rely on the previously reported local results and the new commit's GitHub checks rather than claim a recovery rerun passed.

The prior bounded live SEC probe is saved at docs/evidence/fresh_run_insider_repair_2026-10-12.json. GRC yielded a complete accepted history, including one qualifying sale. NGVT remained unavailable because one filing request failed. This does not establish broad population or ownership-percentage accuracy.

Provider outages remain: Yahoo request blocking and incomplete news availability are not fixed by these changes. A fresh scheduled full output must confirm insider population, field_provenance.json saving, and news/digest statuses. Successful code checks alone are not that confirmation.
Frozen strategies, accepted financial fields and immutable historical snapshots are retained.

## Next steps

1. Read the GitHub checks for this commit.
2. Verify the next genuinely new scheduled file and its provenance, insider and news statuses.
3. Keep unavailable source data missing. Do not rerun or rewrite the October 9 snapshot to manufacture validation.
