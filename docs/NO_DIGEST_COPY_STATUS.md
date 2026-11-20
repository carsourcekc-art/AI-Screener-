# Existing screener without digest

Status: implemented and checked offline. No live run started.

Copy branch: existing-screener-no-digest
Source branch: planning/api-improvements-20261029-oul8h6
Source commit: 1a8c47e8119407f59e19c6eb581f708427945ce9

## Changes

The copy starts from the complete existing API based screener tree. It uses the same stock sources, financial and technical calculations, selection settings, pacing, quota limits and partial saves. It does not use the recent lean screener.

The copy keeps news titles, URLs, original dates, weekly buckets and provenance. It skips publisher article downloads and company research that requires those downloads. Dated feed or API news is labeled source supplied, not publisher verified. Unresolved search candidates remain pending. Without publisher checks, some candidate headlines may remain unavailable.

All digest providers, extractive fallbacks, model credentials, digest cache restores and digest quota steps are excluded from its supported collection workflow. Direct collection also forces digest and GPT research off. Cached summaries and digests are removed from final and partial CSV delivery. Market price context remains, with headline links and no source description paragraphs.

## Launch after explicit authorization

Use research-screener.yml on existing-screener-no-digest. Display name: Existing Screener Without Digest. Supply a fresh request_id, target and fresh_sources choice. The existing request file route also works on this copy under outputs/research/source_requests. The launcher sends only options supported by the copy workflow.

Outputs keep the existing dated outputs/research layout on the copy branch. Results, state and quota records are saved on this branch through config/screener_version.json and the existing branch guard. This copy has a snapshot of quota state, not an account wide shared quota service across branches. Do not run both versions concurrently against shared provider allowances without reconciling their latest ledgers.

Schedules remain off. Do not resume old runs or start a run from build authorization. Original working branch, main and original backup remain untouched. Historical datasets inherited with the branch retain their original summaries and dates; they are not new output from this copy.

## Offline validation

Three regression checks passed: a feed headline keeps its URL and date with a trap that rejects any publisher or issuer request; unresolved search candidates stay pending; cached digest and nested summary text cannot leak into delivery while financial values remain identical.

Python compilation passed for changed files. Workflow YAML and static call checks passed: no model credentials or digest cache/quota steps in the copy workflow, no digest calls in enrichment, no publisher requests in RollingNewsSources.items_for.

The first check attempt needed local dependency path correction, and the sample headline needed an explicit ticker to meet the existing issuer identity rule. Production identity matching was unchanged.

The full original test suite and live sources were not run. Live coverage, runtime and API availability remain unverified. Frozen prompts and all unlisted source files are inherited unchanged from the source commit.

## Resume

Implementation is complete. Next action is an explicitly requested run of this copy, followed by its saved results. Do not rebuild, merge this branch into the original, or repeat source research to continue this task.

