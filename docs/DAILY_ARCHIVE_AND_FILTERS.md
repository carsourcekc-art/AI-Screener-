# Daily archive and adjustable filters

Updated collection policy, October 12: broad daily prices/volume remain captured, while detailed provider work prioritizes all current price candidates plus a stable 500-symbol research cohort. Expanded research detail coverage is now partial; omitted details are labeled, not treated as failed prices or zero values. Yahoo requests share pacing and bounded retry/research limits. Exact settings, tests and remaining live limits: [COLLECTION_REQUEST_POLICY_2026-10-12.md](COLLECTION_REQUEST_POLICY_2026-10-12.md).

Implemented October 8, 2026 (America/Chicago). Code/config and offline checks are complete. First new live evening archive still needs coverage/runtime verification. Nothing was rewritten in older dated files.

## What runs daily

| File | Purpose | Sends stocks to production picks? |
|---|---|---|
| data/archives/evening/YYYY-MM-DD/manifest.json and its referenced captures | Broad saved stock data before numeric selection cuts | No |
| data/snapshots/evening/YYYY-MM-DD_evening_full.csv | Current screener using its existing rules | Yes |
| data/snapshots/expanded/YYYY-MM-DD_evening_expanded.csv | Broader research screener, including falling stocks | No |

Both daily views come from the same captured data. The archive retains working fields, internal source/identity information and missing-value statuses. It also retains failed/short-history candidates instead of silently losing them. Archive membership means a listing candidate was captured, not that every provider supplied every value.

Supported listing scope remains NASDAQ/NYSE non-ETF equity candidates with existing security-type/name exclusions (warrants, units, preferred and identified foreign-security types, etc.). Unknown and known foreign issuer candidates can remain in the audit archive; current/expanded USA policies exclude known foreign issuers. This is not a promise to capture every security on every exchange.

## Change settings in one file

Edit config/system.json:

- universe controls the current screener.
- collection.expanded_daily controls the wider research file.
- collection.exchanges controls the broad listing capture.
- A numeric null means that cut is disabled. Do not put zero in place of null for performance filters: zero means positive performance.
- min_price, min_average_volume, min_week_performance_pct and min_month_performance_pct are strict greater-than cuts; relative volume uses greater-than-or-equal. Market cap and float bounds include their endpoints.
- Missing float is allowed by the existing policy; allow_missing_float=false requires a known float. Missing required cap/price/volume/performance values fail their enabled cuts.
- Exchange support is currently NASDAQ/NYSE, with the existing USA issuer policy. Other exchange/country expansion needs source support, not just a setting edit.

Current settings remain $100M–$10B; price >$2; average volume >100K; float 7.5M–140M if known; RVOL >=0.7; Week >-5%; Month >0%.

Expanded settings are $25M–$25B; price >$2; average volume >100K; no Week/Month/RVOL/float cuts. Working return/float/RVOL columns remain present.

Settings are validated before collection. Effective source/version/profile hashes and session date are part of universe-cache identity. Old prefiltered caches are invalidated. Within a session, supported cached sources can be reused with their original retrieval/cache dates.

## Reuse a saved day with different filters

No provider download or AI request is required:

```bash
python scripts/export_archive_view.py \
  --manifest data/archives/evening/2026-10-08/manifest.json \
  --profile expanded
```

The example date must actually exist. The original filters captured that day are used unless --settings is supplied:

```bash
python scripts/export_archive_view.py \
  --manifest data/archives/evening/2026-10-08/manifest.json \
  --profile expanded \
  --settings config/system.json
```

Outputs go to outputs/research/views with the date/profile/hash in the filename. A matching .settings.json records exact rules and source archive checksum. --output can choose a research path. Existing files cannot be overwritten with different content.

This changes a research view, not old frozen picks. Replay can use only captured inputs. It cannot invent missing historical news, float or estimates.

## Saved evidence and failure recovery

Each attempt gets a unique captures/ID directory under the session. Security list, settings, technical values and target-session OHLCV are saved before slower enrichment. A failed attempt leaves its partial capture; it is not called a complete archive. The COMPLETE dated manifest is published after full collection and optional headline/digest processing.

The completed manifest records exact settings, hashes, timestamps, source cache dates, exclusions, field coverage and file checksums. Gzip is used for the growing archive. Files/manifest are immutable. Existing current snapshots skip collection; if an archive is complete but current-file publishing was interrupted, the daily files can be reconstructed from that archive without recollection.

GitHub Actions already includes data/ in its success commit and its always-run 30-day output artifact backup. Failed-run partial captures are in that artifact; they are not claimed durably committed when the job fails.

Current candidates have first access to existing bounded enrichment and Gemini budgets. Digest processing still allows at most four calls; the research universe does not create unlimited AI summarization. Available dated raw headlines/evidence survive even when summaries are limited.

## Verification and remaining limits

106 tests plus 19 subtests passed. Eight frozen prompt files and changed Python modules verified. Checks include original cut boundaries, negative-performance expansion, actual collector broad capture, missing stock retention, immutable/checksum protections, offline filtered replay, current-only production routing and interrupted-file recovery.

The next new evening collection must measure runtime, row counts, source coverage, manifests and digest statuses. A duplicate-session skip is not live validation.

Daily OHLCV is preserved with explicit vendor/adjustment labels. Separate split/dividend records, complete historical delisting outcomes and 7–90-session return tables are not part of this batch. Cached fundamentals preserve what this run had, not a claim that vendor effective dates are known. This is an evening archive; current morning operation remains separate and overlays the current evening selection.

Four-hour performance is unchanged: completed regular-session bars roughly noon to close, allowing the established five-minute baseline tolerance. A different Finviz window can legitimately differ; matching its values is not a repair requirement.

