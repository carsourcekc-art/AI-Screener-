# Shared screener notes
Last checked: 2026-10-23

This folder is the shared record for screener ideas, sources, tests, decisions, and conversation handoffs. It is documentation only; it does not start runs or change GitHub Actions.

## Current project snapshot
From the repository guidance last updated 2026-10-21: the latest saved combined run is 39392576802 (COMPLETE_WITH_GAPS); daily schedules are paused, and the repository says no new live run is authorized. This is a recorded repo status, not a fresh run or verification.

For an actual run, use its saved receipt and output files. The top-level repository guide and the files below it remain the source of run instructions.

## Read this much
1. Read this page.
2. Find the matching entry in [catalog.csv](catalog.csv).
3. Read only the note for the category and date you need.
4. For a specific run, verify the original receipt, state file, and saved output.

Do not load every conversation note or copy large CSVs into this folder. Link to the evidence in the repository. Paths in catalog.csv are relative to the repository root.

## Where things go
- [suggestions/](suggestions/README.md) — ideas to consider, with status and reason.
- [sources/](sources/README.md) — provider coverage, limits, freshness, and tested fields.
- [tests/](tests/README.md) — dated test and trial results, with evidence.
- [decisions/](decisions/README.md) — accepted, rejected, or deferred choices and why.
- [conversations/](conversations/README.md) — short checkpoints by conversation, not full transcripts.
- [templates/](templates/NOTE_TEMPLATE.md) — the small form to reuse for new notes.
- [MODEL_GUIDE.md](MODEL_GUIDE.md) — starting model choice for low-cost updates and harder review.

## Record a useful update
After a meaningful test, decision, source check, or handoff:
- Create one dated note in the right category.
- Add a row to catalog.csv with the note date, event date, conversation title, model, status, evidence path, and next step.
- Save the finding and evidence pointer, not every chat message.
- Mark whether evidence is reported, inspected, tested offline, tested live, partial, or failed.
- Do not describe a suggestion or offline check as a live result.
- Do not change the screener, start a live run, or enable schedules unless the user authorizes that action.

## Evidence priority
For an actual run, use the run's saved output and receipt first, then docs/SCREENER_STATE.json, then the newest relevant docs/SCREENER_PROGRESS.jsonl entry. Dated notes and conversation summaries help locate evidence but do not replace it.

## ChatGPT Project setup
For chats to share these records, start them inside the same ChatGPT Project and add this repository (or at minimum docs/shared/START_HERE.md and the needed category notes) to the project's Sources. Project instructions should say to read this page first and update a dated note after meaningful results. Chats outside that project will not automatically get this context.

Suggested short Project instruction:
Read docs/shared/START_HERE.md first. Read only the relevant category note. After a meaningful test, decision, or source check, save a dated note and update catalog.csv. Keep the conversation title, date, model, status, evidence link, and next step. Save conclusions, not every turn. Preserve uncertainty. Do not change the screener or start a live run without the user's authorization.
