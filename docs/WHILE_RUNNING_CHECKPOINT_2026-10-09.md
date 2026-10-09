# Work continued while daily collection ran — October 9, 2026

Implementation commits:

- `a6427bb56b9ecd4ea4bb031612ba9494fea1e4e6`: batches20/22, separate 150-record insider history planning from20 new XML requests, resumable verified document cache, reject malformed empty indexes, reuse existing selected-company websites for news recovery. Quick Verification37902133180 succeeded.
- `0acd0f39fbb69263a1d29c04f757bd661e11615d`: batch21, strictly linked explicit full restatements only after complete whole-window resolution. All27 written Git blobs verified; three critical files read back exactly.

Latest local checks:499 tests+31subtests, four production modules compile, eight frozen prompts unchanged. No per-ticker repairs, larger request/time limits or daily AI calls.

At this checkpoint:

- [Original daily run37899409617](https://github.com/thedukeryan/AI-Screener-/actions/runs/37899409617) remains in progress at Run screener and uses implementation21fdf941204c987454054594d02b539b6667a927. It was not canceled/restarted. Its eventual output cannot verify later fixes.
- [New quick verification37903551560](https://github.com/thedukeryan/AI-Screener-/actions/runs/37903551560) is in progress. Local passing tests are not a claim of completed remote verification.
- [New daily run37903551470](https://github.com/thedukeryan/AI-Screener-/actions/runs/37903551470) is pending. A replay of an immutable output does not verify new-code population. Check the next actually new collection using the saved implementation.

Remaining source problems: Insider Ownership accuracy, Institutional Ownership accuracy, Insider Transactions % Est equivalence, complicated/partial amendment chains and complete current histories, news headline completeness. Narrow full-restatement processing is implemented; no claim that all insider fields are solved. Preserve accepted ratios and the closed Trades decision.

Next: inspect fresh output and coverage, record source/count/flags and news recovery; keep source-search problems separate from that one operational verification. FIELD_STATUS_CURRENT.md is the short authority. Batch21 documents real historical family proof separately from synthetic complete-window process tests and real whole-window rejection.
