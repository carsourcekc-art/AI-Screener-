# Compact daily screener implementation

Independent entrypoint: python scripts/run_compact.py. No strategy, digest AI call, broad archive capture, archive reuse or scoring prerequisite. Existing rolling publisher-verified news and SEC catch-up adapters are retained. Legacy strategy and archive code/settings remain unchanged.

Fresh Yahoo source discovery exhausts reported total, with broadened cap50M–20B/price>1/averagevolume>50k and NasdaqORNYSE. No static reference membership or hidden stock cap; failed/inconsistent discovery stops, never falls back to histories for all listings. Source membership completeness remains unproved pending aligned comparison. History work is limited to these potential candidates. Research detail cohort is0. Exact final known-USA/known-float filter guards apply before output. Current metadata collection timestamps remain declared separately from price session.

Independent .cache/compact namespace; optional read-only one-time copy of existing caches; no archive execution is needed. Per-symbol last price dates determine incremental update, including resumed incomplete price batches. Every5 price batches cache is saved; partial cache survives failures and is restored next run.

90s discovery process budget;29min collection process budget;180s real-progress stallguard; explicit price/fundamental/news/insider/advanced/export stage caps. First workflow45min total incl setup/fulltests. Cold passes may remain partial; no automatic whole-job retry.

Exact72headers/units; percent-distance technicals retained, marketcap/sales/float/shortinterest in millions, averagevolume in thousands. Revenue Surprise alias connected. Finviz officialhelp confirms performance5/21/63/126/252 sessions; compact year fixes legacy251 without altering legacy outputs. Exact total insider/institutional ownership change and lifetime high/low stay blank; existing estimates/five-year ranges remain in extended.csv. Trades retains prior missing/parked behavior. Main publication reports PARTIAL while field/completeness limits persist. Digest retains existing deterministic text; no FinvizAI equivalence claimed.

Publication uses fully flushed temp bytes, atomic no-overwrite CSV links and a complete staging directory; committed SHA256/shape/duplicates checked before immutable reuse. Existing snapshots never rewritten.

Local10contracttests pass, syntax/YAML checks pass. Independent reviewer identified percentage-in-news-text and interrupted-publication defects; both repaired with tests. GitHub full regression/frozen checks and actual source launch still required.

Scheduling changes: NONE yet. Compact workflow initial push/manual only. Old broad scheduled workflow is preserved until compact live validation passes; then remove its schedule and enable one compact after-close run using actual market-calendar/ET gate. No running job was interrupted.

Evidence to read: outputs/compact/latest_attempt.json, checks/<runid>.log, attempts/<runid>.json, session health/comparison/extended/exclusions, and artifact compact-evidence-<runid>.


October 14 runtime correction: live pagination restarts once only after a total change, discarding all pages. Metadata HTTP admission stops after 420 seconds; existing 480-second hard cap stays. Deferred rows are recorded and never saved as newly fresh metadata. The gate is restored in finally. A separate 240-second bulk-filter/cached-fallback stage follows. Existing valid cached news/SEC/sector/selected fields are retained; duplicate uncached per-stock fallback loops are deferred. The accepted fresh verified-news and bulk float/final field adapters remain active. Required unknown inputs cannot pass publication. This explicitly trades current partial coverage for a bounded useful output; it does not establish complete recall.
