# Compact daily screener implementation

Independent entrypoint: python scripts/run_compact.py. No strategy, digest AI call, broad archive capture, archive reuse or scoring prerequisite. Existing rolling publisher-verified news and SEC catch-up adapters are retained. Legacy strategy and archive code/settings remain unchanged.

Fresh Yahoo discovery uses the active current profile for exchange (NASDAQ/NYSE), market cap ($100M–$10B), price (>$2), and average volume (>100k). Float, relative volume, and performance remain later filters because the source query does not provide those exact cuts. A single reported one-row change or overlap is accepted and recorded; larger changes are restarted once, and duplicate/malformed pages still fail. Provider recall remains unproved. The small live test samples at most 200 discovered tickers before price-history work, then caps later detailed-data lookups at 150. It writes only under outputs/compact/tests. Current metadata collection timestamps remain separate from price session.

Independent .cache/compact namespace; optional read-only one-time copy of existing caches; no archive execution is needed. Per-symbol last price dates determine incremental update, including resumed incomplete price batches. Every5 price batches cache is saved; partial cache survives failures and is restored next run.

90s discovery process budget;29min collection process budget;180s real-progress stallguard; explicit price/fundamental/news/insider/advanced/export stage caps. Code pushes run regression and frozen-file checks only. Manual workflow dispatch offers checks-only, a live test capped at 200 first-pass tickers and 150 detailed candidates, or full live collection. Cold passes may remain partial; no automatic whole-job retry.

Exact72headers/units; percent-distance technicals retained, marketcap/sales/float/shortinterest in millions, averagevolume in thousands. Revenue Surprise alias connected. Finviz officialhelp confirms performance5/21/63/126/252 sessions; compact year fixes legacy251 without altering legacy outputs. Exact total insider/institutional ownership change and lifetime high/low stay blank; existing estimates/five-year ranges remain in extended.csv. Trades retains prior missing/parked behavior. Main publication reports PARTIAL while field/completeness limits persist. Digest retains existing deterministic text; no FinvizAI equivalence claimed.

Publication uses fully flushed temp bytes, atomic no-overwrite CSV links and a complete staging directory; committed SHA256/shape/duplicates checked before immutable reuse. Existing snapshots never rewritten.

Local syntax checks and 20 focused compact tests pass; one calendar-dependent test is skipped. GitHub check run 38700595506 passed before live collection was canceled after it began refreshing 2,613 daily price histories; one batch completed in 3½ minutes. The 1,200-name capped retry then completed 1 of 30 price batches in 2½ minutes before cancellation, still before company/news providers. The small live test is now capped at 200 first-pass names. Checks for that workflow-only change are pending.

Scheduling changes: NONE. Compact code pushes are test-only; live collection requires manual workflow dispatch. The compact daily schedule remains disabled until a valid CSV and repeated-session reliability are demonstrated. The old broad workflow schedule remains a separate pending cleanup item.

Evidence to read: outputs/compact/latest_attempt.json, checks/<runid>.log, attempts/<runid>.json, session health/comparison/extended/exclusions, and artifact compact-evidence-<runid>.


October 14 runtime correction: metadata HTTP admission stops after 420 seconds; the 480-second hard cap remains. October 15 discovery correction accepts/logs one-row membership drift and retries larger changes once. Deferred rows are recorded and never saved as newly fresh metadata. The gate is restored in finally. A separate 240-second bulk-filter/cached-fallback stage follows. Existing valid cached news/SEC/sector/selected fields are retained; duplicate uncached per-stock fallback loops are deferred. The accepted fresh verified-news and bulk float/final field adapters remain active. Required unknown inputs cannot pass publication. This explicitly trades current partial coverage for a bounded useful output; it does not establish complete recall.
