# Continuity and ChatGPT Daily Digest audit — 2026-10-21

Scope: engineering inspection only, using the local partial checkout and three
read-only GitHub file fetches pinned to
`f86a82cddfe6aba39e589f823f04e67cc0f9197c`. Actual audit model:
`gpt-6.1-sol`, high reasoning. No provider calls, digest generation, workflow
launches, shared-state changes or production-code changes were made. This report
is the only file written by this audit worker.

## Answer on saved continuity

The repository retains enough explicit operating state to resume this saved
run without repeating collection. It does **not** prove that every sentence,
suggestion, topic or test from every earlier conversation was captured. There
is no complete conversation-to-repository reconciliation or universal suggestion
ledger in the inspected materials. A future conversation must load these files;
the files do not automatically transfer the entire previous chat into its context.

| Retained | Evidence and practical meaning |
|---|---|
| Product goals, data retention, frozen-strategy constraints and source exclusions | `docs/SCREENER_GOALS.md`, `AGENTS.md`, `docs/RESEARCH_SOURCE_QUALITY.md`; pinned `docs/CONVERSATION_SETUP.md` and `docs/SCREENER_DECISIONS_2026-10-15.md` |
| Recovery/start prompt and full sequence | `docs/RUN_FULL_SCREENER.txt`, `docs/FULL_RUN_PROCEDURE.md`, `docs/PARALLEL_RESEARCH_PROCEDURE.md`, `docs/SCREENER_RECOVERY.md` |
| Current task, run, output paths, commits, limitations, pause and next action | `docs/SCREENER_STATE.json`, especially `active_run`, `full_run_process`, `last_verified_combined_run`, `remaining_limitations` |
| Dated change/test/run history | `docs/SCREENER_PROGRESS.jsonl`, state review/diagnostic pointers and dated reports. These include recorded historical results; this inspection did not rerun them. |
| Research work and what remains | Per-run work queue, evidence/log, isolated worker checkpoints, candidate review, merge/reconciliation, import reports, retry queue and source health |
| Saved outputs and verification provenance | `chatgpt/reviewed-002/manifest.json`, CSVs and `outputs/research/full_runs/39392576802.json` |
| Earlier decisions and pauses absent from this local subset | Read successfully from the pinned GitHub commit: `docs/CONVERSATION_SETUP.md`, `docs/SCREENER_DECISIONS_2026-10-15.md`, `docs/PAUSED_AND_NEXT_STEPS_2026-10-16.md`. Local absence is not repository absence. |

Limits are material: historical raw financial search receipts are incomplete;
314 historical observation clocks remain unknown; legacy plugin totals are
claims rather than independently recounted calls. The saved source-health
receipt also identifies 619 genuine receipts with no retained actual fetch
time. These facts cannot be reconstructed by relabeling a save/review clock.
The old GitHub failure before its first step is still unexplained. It is not
evidence of a Gemini failure. Current successful file access and local completion
supersede historical claims that execution/file delivery is wholly unavailable.

Several documents deliberately retain old status paragraphs below later
updates. In particular the source `full_run_status.json` remains
`AWAITING_CHATGPT_RESEARCH`, and reviewed-002's status remains `READY_TO_SAVE`:
neither supersedes the later pinned completion receipt. Older goal/recovery
paragraphs and state subentries must be read as history. One remembered cursor
or a single old paragraph is insufficient for recovery.

## Recovery entrypoint and exact saved position

In a future chat: open repository `thedukeryan/AI-Screener-`, read `AGENTS.md`
and `docs/RESEARCH_SOURCE_QUALITY.md`, then `docs/RUN_FULL_SCREENER.txt`, the
current state, full/parallel procedure, goals and recovery note. Fetch known
paths through the working GitHub connector when absent locally. Read the
latest progress entries and the exact receipt/output files before taking action.

The current position recorded in state and receipt is:

- Run `39392576802`; original source directory
  `outputs/research/2026-10-19/39392576802`.
- Final reviewed directory `chatgpt/reviewed-002` under that directory, saved
  output commit `ef34716e66703a20b5b2fd26f224fcbc76a9846e`.
- Receipt `outputs/research/full_runs/39392576802.json`; state/receipt save
  commit supplied for this audit: `f86a82cddfe6aba39e589f823f04e67cc0f9197c`.
- `COMPLETE_WITH_GAPS`, 500 preserved selected rows; 79 additions comprising
  31 news, 42 earnings dates and six financial values; 146 total news rows.
- 813 queued fields recorded terminal, zero pending, eight source-error fields;
  whole-queue independent certification remains false.
- 146 missing Daily Digests, zero generated, zero Gemini calls for this finish.
  No available Gemini key; daily schedules remain paused; fresh unattended
  operation remains unproven.

Local inspection independently counted 500 rows, 146 nonblank `News Title`
cells and **zero** nonblank `Daily Digest` cells in reviewed-002's extended
CSV. It has 376 columns, and the only Digest columns present are `Daily Digest`
and `Daily Digest AI Status`. The receipt records prior pinned remote
read-back; this worker did not repeat that entire verification.

To make continuity stronger now, the coordinator should save the present audit,
its recommendations and all other current requested topics in one indexed
handoff with explicit labels: agreed, implemented, tested (with exact command,
result and commit), proposed, blocked or rejected. Link it from the next
state/progress update, record current user holds, and fetch the committed bytes
back before saying it is saved. Append new facts; preserve old history. A
durable index plus explicit recovery prompt is an auditable safeguard; it is
not proof that every past conversation detail was retained. This audit did
not update shared state or claim remote publication of this new report.

## Actual Daily Digest import support

ChatGPT in the conversation can compose the summaries from opened, verified
source material without an OpenAI API or Gemini key. That is compatible with
the existing requirement to use conversation web/plugins rather than the
mistaken automatic GPT API route. **The current news importer cannot yet
import those summaries directly into `Daily Digest`.**

Evidence:

1. `src/screener/chatgpt_supplement.py::reviewed_item` supports only `news`,
   `earnings_date` and three defined `field_value` types. A digest kind is
   rejected as unsupported; `field_value` for Daily Digest is unsupported.
2. `apply_reviewed` maps a news item's `summary` into **News Title**, with URL,
   publication metadata and `Daily Digest AI Status=PENDING_GEMINI_AFTER_CHATGPT_SUPPLEMENT`.
   It fills missing News Title cells only. A ticker with existing news cannot
   use this route to fill a missing digest. A digest must not be disguised as
   a new news headline to circumvent that constraint.
3. `src/screener/full_run.py::finalize` already accepts a
   `digest_enricher(stage, cutoff, news_symbols)` callback after reviewed import
   and before manifest creation. This is the minimal provider-independent
   integration seam; tests already exercise a synthetic digest callback.
4. `scripts/finish_full_screener_run.py` exposes only `--run-directory`,
   `--evidence`, `--research-log`, `--output`. Its callback is hardwired to
   `gemini_followup`; there is no supported `--digest-evidence` input or
   ChatGPT digest provider switch.
5. `_write_digest_updates` is a private CSV mutation helper, not a reviewed
   external-artifact validator. The Gemini success checkpoint similarly caches
   text/status/signatures, not proof of model identity or article verification.
   Injecting ChatGPT text into that checkpoint would misstate provenance.

The current Gemini path summarizes **saved dated headlines and links**, not
article bodies. `news_digest.py::_gemini_digest_batch` says so explicitly in
its prompt. It checks citation IDs syntactically against each ticker's allowed
IDs; that is not an independent factual-entailment check. `_headline_records`
uses up to three dated headline slots per ticker and the saved cutoff, including
conservative date-only handling. Do not call those outputs verified article
summaries merely because citation syntax passed. Likewise the presence of a
saved news title, URL or earlier verification label alone does not establish
that a new summarizing conversation has read the article content.

## Minimal future extension, not implemented in this audit

Add an offline reviewed-digest JSON loader/validator and an explicit
`--digest-evidence PATH` completion option. Let its callback fill missing digest
cells for both reviewed CSVs, return `updated_tickers` and digest result counts,
and save the accepted artifact/import report inside the reviewed directory
before manifest creation. Keep Gemini optional and disabled for this chosen
route; do not add an OpenAI API dependency. The existing Gemini path can remain
an explicitly selected alternative.

Keep news research evidence/log and digest artifacts separate: digest generation
does not add news, change a no-news outcome or clear an unrelated source error.
Use a fresh reviewed revision, original run root and existing authoritative
approved evidence/log; do not use reviewed-002 itself as a new source run root
or overwrite its snapshots. Bind the digest artifact to the current reviewed
input hashes and the exact staged news signature so reusing old text against
changed evidence is rejected. The callback must inspect all eligible saved
news with missing digests, including the 115 existing-news rows, not only the
31 newly imported news tickers passed as `news_symbols`.

A proposed schema, **not a currently supported input contract**, is:

```json
{
  "schema_version": 1,
  "run_id": "39392576802",
  "cutoff": "2026-10-19T23:59:59-04:00",
  "news_window_start": "2026-10-15T23:59:59-04:00",
  "input_commit": "ef34716e66703a20b5b2fd26f224fcbc76a9846e",
  "input_sha256": {
    "extended_chatgpt_reviewed.csv": "EXACT_SHA256",
    "screener_chatgpt_reviewed.csv": "EXACT_SHA256"
  },
  "digests": [{
    "ticker": "ACTUAL_TICKER",
    "news_signature": "HASH_OF_EXACT_DATED_NEWS_AND_CUTOFF",
    "digest": "One factual sentence supported by retained evidence [ACTUAL_EVIDENCE_ID].",
    "basis": "reviewed_article_content",
    "created_at_utc": "ACTUAL_CREATION_TIME",
    "model": "ACTUAL_MODEL_OR_UNKNOWN",
    "reasoning": "ACTUAL_SETTING_OR_UNKNOWN",
    "reviewed_by": "ACTUAL_REVIEWER_AND_PROCESS",
    "sources": [{
      "evidence_id": "ACTUAL_EVIDENCE_ID",
      "url": "https://original-publisher.example/actual-article",
      "source_kind": "issuer",
      "publication_precision": "timestamp",
      "published_at": "ACTUAL_ORIGINAL_PUBLICATION_WITH_TIMEZONE",
      "receipt_ref": "ACTUAL_OPEN_RECEIPT",
      "article_content_reviewed": true,
      "reviewed_facts": ["Brief factual notes supporting the sentence"],
      "checked_at_utc": "ACTUAL_REVIEW_TIME"
    }]
  }]
}
```

For date-only publication use `publication_precision=date` plus `published_date`
and omit `published_at`; require the entire original New York publication day
inside the saved news window. Preserve unknown actual fetch times explicitly;
a known review clock is not a fetch clock. Use `basis=headline_only` and
`article_content_reviewed=false` if only saved headlines were available, with
no claim of article verification. Save brief factual support and actual receipt
references rather than reproducing entire restricted or copyrighted articles.
Any fact not verifiable from permitted content stays out of the sentence.
Actual model/setting metadata must not be inferred from the preferred model
named in a prompt.

The importer should validate unique known tickers, exact cutoff/window, approved
public source type/URL, evidence ownership, publication precision and dates,
nonempty bounded text, citation IDs, supported facts and review/model provenance.
Keep accepted/rejected counts separate. Reject malformed/cross-ticker/stale
evidence without discarding valid independent digests. Record provider/method,
model, basis, generated/reviewed times and evidence references in a manifested
sidecar; keep the 72-column compatibility export unchanged. An extended metadata
column is optional if consumers need it. Existing digest text must be preserved.

Focused checks for that extension should cover successful offline imports into
both CSVs; existing and newly added news; preservation of all 500 ticker rows,
order, existing values and nonblank digests; unknown/duplicate ticker rejection;
wrong run/hash/cutoff/signature; after-cutoff and ambiguous date-only sources;
cross-ticker/missing citation IDs; no-news versus failed-news preservation;
honest headline-only provenance; accepted-only checkpoint reuse; partial-failure
rollback; manifest/report inclusion; and saved-byte read-back verification.
No test should invoke Gemini/OpenAI/provider APIs. Existing tests relevant to
the integration seam are `tests/test_full_run_contract.py` and
`tests/test_gemini_resume.py`; their prior reported success is not a live GPT
digest import test. No new test was necessary for this inspection-only report.

After a separately authorized implementation, a small reviewed offline fixture
should prove this path before producing/importing the 146 real digests. Future
live daily readiness still needs its own authorized end-to-end execution and
does not follow from an offline digest importer passing tests.
