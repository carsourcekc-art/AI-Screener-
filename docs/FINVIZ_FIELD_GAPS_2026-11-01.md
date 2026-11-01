# Finviz field definitions and remaining gaps — 2026-11-01

The supplied `1030smuni.csv` contains 72 columns and 710 rows. Its transaction
columns are percentages, and its `All-Time High` and `All-Time Low` columns
are percentage distances rather than price levels. Matching this schema does
not establish complete or equal live data coverage.

## Direct Finviz ownership changes

Finviz's [official screener help](https://finviz.com/help/screener), checked
November 1, defines Insider Transactions as the percentage change in total
insider ownership and Institutional Transactions as the percentage change in
total institutional ownership. Those definitions support copying Finviz's
explicitly reported `Insider Trans` and `Inst Trans` quote values. They do not
support substituting net Form 4 purchases/sales or sampled holder changes.

The existing bounded `finvizfinance==1.5.0` fallback now requests the same
single quote snapshot when either transaction field is missing, in addition
to its five previously supported ownership/short fields. It makes no separate
transaction endpoint call. It accepts signed finite percentages from those
two explicitly named source fields, including zero; unlabeled numbers,
missing markers and ownership declines below -100% are rejected. Existing
populated internal values are preserved.

Accepted direct reports carry status
`FINVIZ_REPORTED_OWNERSHIP_CHANGE_PERIOD_UNKNOWN`, their exact source field,
source definition, quote URL, definition URL and retrieval time. The quote
snapshot does not establish reporting dates or a measurement period; those
dates stay blank and the period is explicitly unknown. This status does not
mean the percentage was independently reconstructed from complete filings.
The pre-existing `OK_EXPLICIT_TOTAL_POSITION_CHANGE` path remains the distinct
acceptance route for complete comparable ownership reports from other sources.
All other transaction statuses, including estimates, retain their export gate.

The fallback still runs only for missing fields in final retained rows, only
for the latest completed market session. Its hard subprocess timeout, paced
requests, total stage deadline and stop on provider block/rate-limit remain.
Unavailable wanted fields are recorded individually even when the quote fetch
succeeds. A partial quote response is reported as partial coverage.

## All-time distances remain unavailable

No saved fixture or supported quote mapping establishes a reliable Finviz
all-time percentage-distance field through this wrapper. No new lifetime
history request or all-time calculation was added. Five-year high/low prices
and their percentage distances remain separately named extras. Legacy
collector fields named `All-Time High`/`Low` actually contain rolling five-year
prices; the coordinator removes these before delivery. They must never become
the reference file's all-time percentage fields by name alone.

All-time export cells therefore remain blank unless a later, explicitly
qualified source supplies the correct lifetime percentage-distance values.
Short-interest estimates and other source-specific extras are likewise not
promoted into unrelated Finviz columns.

## Validation scope

Offline fixtures cover positive, negative and zero reported transaction
percentages, malformed/unlabeled values, source metadata, unknown dates,
missing-only enrichment and preservation of estimates in extras. Current
snapshots remain blocked for historical sessions. These checks do not prove
current provider access or transaction coverage on the selected tickers.
The focused backup, final-pass and financial-transactions suites pass all 27
tests; the existing pandas fragmentation warnings remain. Inspection of the
installed pinned wrapper confirms that `raw=True` retains snapshot labels and
their percentage strings without a numeric-unit conversion.

No screener collection, live quote request, workflow dispatch, schedule change
or remote result save was performed for this repair. A later authorized fresh
test must measure actual populated fields and source failures.
