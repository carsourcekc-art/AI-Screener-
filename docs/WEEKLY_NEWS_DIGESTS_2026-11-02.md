# Four company-news periods and Gemini digests

This offline implementation changes new `finviz.csv` deliveries to 85 columns.
The existing 69 non-news columns remain in their existing order, including
5-Year High and 5-Year Low. The final 16 columns are four consecutive groups:

| Period | Headline | Publication date | Age | Gemini digest |
| --- | --- | --- | --- | --- |
| 1w | News 1w | News 1w Date | News 1w Days Old | Digest 1w |
| 2w | News 2w | News 2w Date | News 2w Days Old | Digest 2w |
| 3w | News 3w | News 3w Date | News 3w Days Old | Digest 3w |
| 4w | News 4w | News 4w Date | News 4w Days Old | Digest 4w |

The former primary News Time, News Title and Daily Digest columns are replaced
by these groups. Original columns remain in `screener_details.csv`, with
original units, precision, source summaries and metadata. `screener.csv` and
`extended.csv` retain existing columns: News Title and Daily Digest are aliases
for the first period. Legacy exports also include the new weekly digest
columns and their status, method, provider, evidence JSON and cutoff.
Existing saved runs and the original reference schema are unchanged.

## Exact date boundaries

The periods are **nonoverlapping calendar-age buckets**, not cumulative
lookbacks: ages 0–7 days, 8–14 days, 15–21 days and 22–28 days, inclusive.
Calendar age is the saved cutoff's date in America/New_York minus the original
publication date in that zone. The first bucket includes eight calendar dates
because it includes the cutoff date and day seven. For a November 2, 2026
cutoff, the calendar dates are October 26–November 2, October 19–25,
October 12–18 and October 5–11. Timezone-aware publication timestamps must
also be at or before the exact cutoff instant. A date-only source is eligible
only after its entire New York calendar day has ended; no midnight timestamp
or publication time is invented. Ages are displayed as `Nd` and dates as
`MM/DD/YY`. Daylight saving transitions use New York calendar dates.

The existing newest distinct eligible headline in each period is displayed.
The first digest can use up to three retained current articles; older digests
use the saved story in their corresponding bucket. A missing bucket stays
blank with its reason in details. Raw news archives remain unchanged.

## Production and request controls

The source optional-enrichment stage and version-2 completion both run the
four-period Gemini adapter. Original four-day contracts retain their existing
adapter. Requests batch several ticker/period items together, bounded by the
existing item count and input-character limits. Every item's evidence includes
the company, period, saved cutoff, original publication precision, URL,
source summary, source and provenance. Each digest is requested at up to 600
characters including references. Evidence IDs are checked against each item's
own bucket. Returned text with missing, invalid or cross-bucket references
or excessive length is kept intact. The primary CSV shows the warning with
the text; the details CSV keeps the original text and a separate status.

All four periods share the existing atomic saved-run Gemini attempt ledger.
Every attempt, including a transient retry, reserves from that same budget;
no quota is reset. The four-period expansion can exhaust a small existing
request allowance before all available buckets receive summaries. Unprocessed
items report `GEMINI_REQUEST_BUDGET_EXHAUSTED`; larger workloads do not
silently raise the approved budget. Provider failures, model omissions,
invalid citations and unavailable keys remain explicit per-period statuses.
API summaries are Gemini inputs only and never stand in for generated text.

Previously returned Gemini summaries and their warnings are retained
independently per period. Batch checkpoints save them immediately, bound to the
same evidence and cutoff. Completion can restore later periods even when Daily
Digest already exists. Article merges and rebucketing clear only affected
summaries rather than attaching old text to new stories.

No live provider request, Gemini call, collection, workflow dispatch, resume or
schedule change was performed for this implementation. Offline fake-provider
checks establish code behavior, not live coverage or provider quality.
