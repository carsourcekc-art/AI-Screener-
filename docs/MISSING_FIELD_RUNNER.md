# Missing-field controller

Built October 28, 2026. **Build only: no screener run authorized or started.**

This adds a CSV completion controller alongside the existing source collectors.
It preserves the exact original CSV, freezes the cutoff and assignments, saves
one cumulative checkpoint after each ticker result, tracks actual reported source
usage across retries, and refuses a COMPLETE export while any field is PENDING.
Existing collectors, workflows, strategy definitions and schedules are unchanged.

## What is implemented and what is not proved

- `scripts/missing_field_runner.py` prepares, validates, records, retries and
  exports one session. It uses only the Python standard library on Linux.
- Work comes from CSV `missing_fields` or an existing hash-bound
  `chatgpt_work_queue.json`. Existing source snapshots can feed this controller;
  preparing a queue does not recollect data or contact any provider.
- Actual ChatGPT Work agents can submit receipts through `record`. The active
  conversation must use the real agent controls and log them through `control`.
  This program cannot create ChatGPT Work agents or change the selected model.
- An explicitly configured executable adapter can run automatically, five shards
  in parallel, with at most three attempts per ticker and one optional separate
  coordinator fallback. Only remaining PENDING fields are retried. A process
  adapter is not a ChatGPT agent. There is no default adapter, hidden paid API,
  workflow dispatch, scheduled task or background worker.
- Existing ChatGPT app connections are not credentials for an external adapter.
  No new provider adapter or live source connection is claimed by this change.
  A later authorized live run must establish actual source/model access and
  completion. Offline fixtures do not establish unattended daily readiness.

## Prepare only after a new explicit run request

Do not execute these commands merely because this document exists. Obtain the
baseline and cutoff from that run request; there are no embedded ticker counts,
financial periods or fixed test dates in the controller.

```bash
python scripts/missing_field_runner.py prepare \
  --baseline ORIGINAL.csv --cutoff ISO_TIMESTAMP_WITH_TIMEZONE \
  --session NEW_UNIQUE_DIRECTORY --workers 5
```

For a saved source-stage CSV instead, add `--queue chatgpt_work_queue.json`.
The controller verifies that the queue's cutoff and extended.csv hash match.
No automatically selected old run is resumed. A pre-existing directory is
rejected. The manifest supplies the unique run ID, original ticker order,
immutable field assignments and shard ownership. Existing valid research_batch
values 1..5 are honored; other inputs are assigned in original row order.

## Conversation agent mode

1. Prepare the immutable snapshot/checkpoint before researching.
2. Read `manifest.json`. Launch real agents using its assignments, not a copied
   manual ticker list. Record actual control results. Do not confuse scripts
   with agent launches or infer execution models from requested model settings.
3. Each worker sends one receipt after each ticker, covering multiple requested
   fields together. `record` validates and checkpoints all accepted fields;
   rejected individual fields remain pending. The worker retains raw notes.
4. Run `next` after worker completion events. Reassign only pending work, at most
   twice. Log control attempts before retrying. After bounded worker failures,
   the coordinator researches pending fields using remaining source budgets.
5. Run a normal export. It fails with exit code 2 if work remains. The coordinator
   must continue available recovery instead of delivering a pending run as done.
   For a genuine execution limit, export with `--allow-partial`, then `stop`.
   Partial export also returns exit code 2 and lists exact pending ticker/fields.

```bash
python scripts/missing_field_runner.py next --session DIRECTORY
python scripts/missing_field_runner.py control --session DIRECTORY --receipt ACTUAL_CONTROL.json
python scripts/missing_field_runner.py record --session DIRECTORY --receipt TICKER_RECEIPT.json
python scripts/missing_field_runner.py export --session DIRECTORY --output NEW_RESULT.csv
python scripts/missing_field_runner.py stop --session DIRECTORY
```

Successful export closes the session. Explicit `stop` closes an incomplete
session without changing its pending fields. This version never automatically
resumes ended sessions. Preserve their original run IDs and checkpoints.

Control event: `run_id`, `shard` (1..5), `action` (launch/followup/failed/completed/
fallback), actual `agent_id`, requested model and confirmed model or `unknown`.
The controller enforces three launch/followup events per shard; fallback remains
explicit. Log every actual launch error without inventing an agent ID. The controller blocks reassignment and normal final export while a logged agent
is running, and requires completion/failure events to match that agent ID. The
coordinator remains responsible for truthful actual control-call receipts.

## Ticker receipt contract

```json
{
  "receipt_id": "unique-id-for-this-ticker-submission",
  "run_id": "COPY_FROM_MANIFEST",
  "ticker": "ASSIGNED_TICKER",
  "worker_id": "ACTUAL_AGENT_ID_OR_ADAPTER_ID",
  "observed_at": "ACTUAL_ISO_OBSERVATION_TIME_WITH_TIMEZONE",
  "queries": ["exact actual company and ticker search query"],
  "opened_urls": ["https://issuer.example/original-release"],
  "results": {
    "News Title": {
      "outcome": "FOUND",
      "value": "Original release headline",
      "publication_date": "YYYY-MM-DD",
      "url": "https://issuer.example/original-release",
      "reason": "Identity and original publication date verified"
    }
  }
}
```

The example is a schema, not evidence. Use actual observed times, queries,
source URLs, values and errors. The program retains submitted raw receipts;
it cannot prove the truth of a worker's web-search claim. Independently inspect
sampled findings and no-results before publishing a real dataset.

Each new receipt lists only newly executed queries and page opens, including
failed calls/retries. Source material from an earlier receipt may be reused
without counting a fictitious new open. Unique receipt IDs make importing the
same receipt idempotent; reusing an ID with changed content is rejected.

Outcomes: FOUND, NOT_FOUND, SOURCE_FAILED, DEFINITION_UNCLEAR, PENDING.
Terminal outcomes need an actual source/search trail and a reason. Source
failure additionally needs its actual error. Unresearched work stays PENDING;
exhausted retries never convert it to NOT_FOUND. `NA` is emitted only for
attempted unresolved outcomes. Existing useful values and original rows remain.

News: classify by original publication date relative to the fixed New York
cutoff: title 0..7 days; 2w 8..14; 3w 15..21; 4w 22..28. Direct URLs must be in
the actual opened-source trail. Date and Nd age columns are filled separately.
Financial FOUND values require `available_at` no later than cutoff, `period`,
`units` and a `definition` matching the requested column. Revenue Surprise %
maps to Revenue Surprise. Earnings Date requires `confirmed: true` and the
information's `available_at`; an estimated calendar date is rejected.

The four-query/five-page-open limits are cumulative per ticker, across all
recorded receipts and retries. Evidence that exceeds them is rejected and
further adapter calls for that ticker stop. Adapter requests include remaining
budgets. Workers/adapters must enforce those budgets before actual calls;
post-hoc validation cannot undo calls that a worker already made. If an adapter
crashes before reporting usage, the unknown usage remains an execution error,
not an invented search count or evidence of no result.

## Explicit external adapter mode

Adapters must read one JSON request from stdin and return one ticker receipt
object on stdout. Requests contain run_id, company/ticker, pending fields,
cutoff, worker_id and remaining source budgets. The adapter owns provider
access, call pacing, receipt accuracy and credentials. Never print secrets.

```bash
python scripts/missing_field_runner.py run --session DIRECTORY \
  --worker-command '["python", "EXPLICIT_INSTALLED_ADAPTER.py"]' \
  --fallback-command '["python", "EXPLICIT_FALLBACK.py"]'
```

No shell is used. Timeouts kill the process group; malformed/failed results
remain pending. Attempts and errors are checkpointed. A lock prevents two
controllers from launching duplicate session work. Retries are bounded and
preserve completed fields. This mode has only been tested with synthetic,
network-free adapters; no live adapter is configured by this branch.

## Verification receipt

20 standard-library regression tests passed locally, plus Python compilation.
They cover original input/order preservation; 50 synthetic tickers and 218
fields across five adapter shards; invalid dates/period definitions; estimated
earnings rejection; budget accumulation; duplicate receipt imports; bounded
failure/timeouts; pending-only fallback; foreign runs/fields; concurrent
controllers; baseline/manifest tampering; and refusal to resume ended work.

```bash
PYTHONPATH=src python -m unittest discover -s tests -p test_missing_field_runner.py -v
python -m py_compile src/screener/missing_field_runner.py scripts/missing_field_runner.py
```

These tests use fake data and no network. The pre-existing full regression
suite was not rerun in this partial checkout. No source run, provider call,
workflow dispatch, source-request file or schedule change was made.
