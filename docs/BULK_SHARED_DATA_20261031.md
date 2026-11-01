# Optional broad snapshot and shared data

Prepared October 31, 2026. No live call or test run was started.

The normal discovery path remains Yahoo. Setting `collection.discovery_provider`
to `tradingview` selects the optional TradingView first scan. This uses the
existing scanner request transport in `collectors/field_enrichment.py`; it does
not add a second wrapper or a paid service.

The optional path reads primary US stocks in bounded pages, with a maximum of
12,000 raw rows, a 20 second optional source budget, and the existing request timeout. It checks stable totals,
unique listing identities, exact response columns, currency, issuer country,
and the requested quote session. Missing dates or wrong quote sessions reject
the optional result. A failed request, block, changed total or unsupported
schema sends discovery back to the normal Yahoo path. It does not keep retrying
the failed scanner.

The raw provider snapshot is saved before the existing price, market cap and
average volume cuts. It is still limited by the provider's primary US stock
coverage. It is not proof that every listed company was returned.

The snapshot supplies compatible basic quote facts. All normal price history,
financial comparison, and fallback checks continue. A quote snapshot cannot
replace the price history needed for technical fields. Current snapshot facts
also cannot prove that a financial value was known at an earlier cutoff. The
optional path therefore does not remove Yahoo detail calls yet. Its real time
saving and coverage must be measured before that further change.

Each saved source run can include these extra files:

| File | Contents |
|---|---|
| `tradingview_snapshot.json.gz` | Optional raw broad snapshot before numeric cuts, with original columns and retrieval time |
| `bulk_discovery_report.json` | Optional source attempt, request count, row counts, and whether Yahoo fallback was used |
| `shared_data_contract.json` | Scope, existing discovery cuts, file meanings, and inactive future long hold view |

`basic_all.csv` remains basic discovery facts only. It must not claim that its
rows received news, filings or history research. `extended.csv` contains selected
rows with each row's collection status. `screener.csv` remains the current output.
The future long hold profile is disabled and has no filters or output file.
There is no new ranking system or schedule.

The default Yahoo setting preserves the existing cache identity. The optional
TradingView path has a different identity so different source scopes cannot be
silently mixed.

Storage proposal for later: keep one compressed raw broad snapshot per chosen
collection session; store shared news by stable evidence identity; keep source
publication and retrieval times; and link detailed runs to those shared facts.
Choose a retention period before expanding histories. This work does not delete
history, move storage, or turn on an automatic cleanup rule.

Fifteen offline tests cover successful paging, incomplete or changed pages,
duplicates, identity and currency checks, quote dates, actual discovery entry
selection and fallback, the disabled future long hold profile, and preservation
of the existing Yahoo cache identity. The HTTP counter also excludes attempts
skipped before a network request because the time budget expired. No result here proves live TradingView
coverage or speed.
