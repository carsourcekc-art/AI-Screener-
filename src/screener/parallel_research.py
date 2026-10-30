"""Offline assignment and merge checks for independent ChatGPT research workers.

This module never starts models, searches, APIs, workflows or schedules.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json

from .chatgpt_supplement import (normalize_evidence_schema, reviewed_item, timestamp,
                                 news_field, NEWS_CONTRACT_KEYS, validate_news_contract)
from .research_quality import assess_research_quality

TERMINAL = {"verified", "checked_no_relevant_result", "source_error",
            "unsupported_definition", "not_applicable"}
META = ("cutoff", "news_window_start", "baseline_sha256",
        "compatibility_baseline_sha256")


def canonical_hash(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def evidence_pair(item, cutoff=None, metadata=None):
    kind = item.get("kind")
    if kind == "news":
        field = news_field(item, cutoff, metadata)
    elif kind == "earnings_date":
        field = "Earnings Date"
    elif kind == "field_value":
        field = item.get("field")
    else:
        raise ValueError("Unsupported evidence kind")
    return item.get("ticker"), field


def make_plan(queue, template, run_id, workers=5):
    if type(workers) is not int or not 1 <= workers <= 5:
        raise ValueError("Choose one to five research workers")
    if not str(run_id).strip():
        raise ValueError("A run ID is required")
    if (queue.get("cutoff") != template.get("cutoff")
            or queue.get("baseline_hashes", {}).get("extended.csv") != template.get("baseline_sha256")
            or queue.get("baseline_hashes", {}).get("screener.csv") != template.get("compatibility_baseline_sha256")):
        raise ValueError("Queue/template provenance mismatch")
    validate_news_contract(template, historical_four_days=True)
    if template.get("news_contract_version") == 2:
        if any(queue.get(key) != template.get(key) for key in (*NEWS_CONTRACT_KEYS, "news_window_start")):
            raise ValueError("Queue/template weekly news contract mismatch")
    rows, tickers = [], set()
    for row in queue.get("rows", []):
        ticker = row.get("ticker")
        fields = row.get("missing_fields", [])
        if not isinstance(ticker, str) or not ticker or ticker in tickers:
            raise ValueError("Queue tickers must be unique and nonblank")
        if not fields or len(set(fields)) != len(fields) or not all(isinstance(f, str) and f for f in fields):
            raise ValueError("Each ticker needs unique nonblank fields")
        tickers.add(ticker)
        rows.append(deepcopy(row))
    shards = [{"shard_id": f"batch-{index+1:02d}", "rows": rows[index::workers]}
              for index in range(workers)]
    core = {"version": 1, "run_id": str(run_id), "queue_digest": canonical_hash(queue),
            "evidence_metadata": {name: template[name] for name in (*META, *NEWS_CONTRACT_KEYS) if name in template},
            "checkpoint_tickers": 1, "shards": shards,
            "execution_policy": {
                "coordinator": {"model": "gpt-6-luna", "reasoning": "medium"},
                "research": {"model": "gpt-6-luna", "reasoning": "low"},
                "major_repair": {"model": "gpt-6-luna", "reasoning": "max"},
                "progress_interval_seconds": 1800, "max_launch_attempts": 3,
                "worker_stall_seconds_without_saved_outcome": 600,
                "max_worker_restarts": 2, "automatic_resume_ended_run": False,
                "record_actual_agent_ids_and_models": True}}
    if queue.get("coverage_policy") is not None or queue.get("required_research_coverage_policy") is not None:
        required = queue.get("required_research_coverage_policy", 1)
        quality = assess_research_quality({"coverage_policy": queue.get("coverage_policy")}, required)
        core["coverage_policy"] = {"version": quality["policy_version"]}
        core["required_research_coverage_policy"] = required
    return dict(core, plan_digest=canonical_hash(core))


def _owners(plan):
    core = {k: v for k, v in plan.items() if k != "plan_digest"}
    if canonical_hash(core) != plan.get("plan_digest"):
        raise ValueError("Plan changed after assignment")
    owners, seen_shards = {}, set()
    for shard in plan["shards"]:
        sid = shard["shard_id"]
        if sid in seen_shards:
            raise ValueError("Duplicate shard")
        seen_shards.add(sid)
        for row in shard["rows"]:
            for field in row["missing_fields"]:
                pair = row["ticker"], field
                if pair in owners:
                    raise ValueError("Overlapping shard assignment")
                owners[pair] = sid
    return owners


def merge_shards(plan, template, checkpoints):
    """Merge partial work; never turn incomplete or rejected work into completion.

    Supply only the latest committed checkpoint for each shard. Workers retain
    previous raw notes in their own history; they write one latest attempt per
    ticker/field. The importer remains the final authority for CSV acceptance.
    """
    owners = _owners(plan)
    if {name: template[name] for name in (*META, *NEWS_CONTRACT_KEYS) if name in template} != plan["evidence_metadata"]:
        raise ValueError("Evidence metadata changed")
    merged, items, plugin_checks, models = {}, [], [], {}
    source_checks, policies = [], []
    if plan.get("coverage_policy") is not None:
        assess_research_quality({"coverage_policy": plan["coverage_policy"]})
        policies.append(plan["coverage_policy"])
    rejected, seen_shards, schema_repairs = [], set(), []
    cutoff = timestamp(template["cutoff"])
    start = timestamp(template["news_window_start"])
    for checkpoint in checkpoints:
        sid = checkpoint.get("shard_id")
        if sid not in {s["shard_id"] for s in plan["shards"]} or sid in seen_shards:
            raise ValueError("Unknown or duplicate checkpoint shard")
        seen_shards.add(sid)
        if (checkpoint.get("run_id") != plan["run_id"]
                or checkpoint.get("plan_digest") != plan["plan_digest"]):
            raise ValueError("Checkpoint belongs to another plan/run")
        if type(checkpoint.get("revision")) is not int or checkpoint["revision"] < 1:
            raise ValueError("Checkpoint needs a positive revision")
        models[sid] = checkpoint.get("model") or "unknown"
        if checkpoint.get("coverage_policy") is not None:
            assess_research_quality({"coverage_policy": checkpoint["coverage_policy"]})
            policies.append(checkpoint["coverage_policy"])
        receipts = checkpoint.get("source_checks", [])
        if not isinstance(receipts, list):
            # Keep the malformed raw value visible; never invent receipt fields.
            receipts = [{"raw_source_checks": deepcopy(receipts),
                         "validation_issue": "source_checks must be a list"}]
        for check in receipts:
            if isinstance(check, dict):
                ticker, field = check.get("ticker"), check.get("field")
                if isinstance(ticker, str) and isinstance(field, str) and owners.get((ticker, field)) != sid:
                    raise ValueError("Foreign source receipt ticker/field")
                if "fields" in check:
                    fields = check["fields"]
                    if (not isinstance(ticker, str) or not isinstance(fields, list) or not fields
                            or any(not isinstance(name, str) or owners.get((ticker, name)) != sid for name in fields)):
                        raise ValueError("Foreign source receipt fields scope")
                source_checks.append(dict(deepcopy(check), shard_id=sid))
            else:
                source_checks.append(deepcopy(check))
        for entry in checkpoint.get("attempts", []):
            pair = entry.get("ticker"), entry.get("field")
            if owners.get(pair) != sid or pair in merged:
                raise ValueError("Unknown, foreign or duplicate field attempt")
            if entry.get("checked_at_utc") is not None:
                timestamp(entry["checked_at_utc"])
            elif entry.get("observation_time_status") == "unknown_historical":
                # Preserve any original claimed timestamp in its separate audit
                # field; the save time is never a substitute observation time.
                timestamp(entry.get("saved_at_utc"))
            else:
                raise ValueError("Missing observation time needs explicit historical uncertainty")
            outcome = entry.get("outcome")
            if not isinstance(outcome, str) or not outcome:
                raise ValueError("Attempt needs an outcome")
            if outcome in TERMINAL and not str(entry.get("reason") or "").strip():
                raise ValueError("Terminal attempts need a reason")
            if outcome == "checked_no_relevant_result" and not (
                    entry.get("queries") or entry.get("sources_checked")):
                raise ValueError("No-result needs an actual search/source trail")
            merged[pair] = deepcopy(entry)
        accepted_local = {}
        for item in checkpoint.get("items", []):
            # An unknown evidence kind is a per-item rejection, while a known
            # foreign ticker/field must never cross a worker boundary.
            if not isinstance(item, dict):
                rejected.append({"ticker": None, "field": None, "shard_id": sid,
                                 "reason": "Evidence must be an object", "url": ""})
                continue
            ticker = item.get("ticker")
            if not any(pair[0] == ticker and owner == sid for pair, owner in owners.items()):
                raise ValueError("Foreign evidence ticker")
            try:
                item, repairs = normalize_evidence_schema(item)
                if repairs:
                    schema_repairs.append({"ticker": ticker, "field": item.get("field"),
                                           "shard_id": sid, "repairs": repairs})
                reviewed_item(item, cutoff, start, template)
                pair = evidence_pair(item, cutoff, template)
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                if item.get("field") is not None and owners.get((ticker, item["field"])) != sid:
                    raise ValueError("Foreign evidence field")
                rejected.append({"ticker": ticker, "field": item.get("field"),
                                 "shard_id": sid, "reason": str(exc),
                                 "url": item.get("url", "")})
                continue
            if owners.get(pair) != sid:
                raise ValueError("Foreign evidence ticker/field")
            if pair in accepted_local:
                if template.get("news_contract_version") != 2 or item.get("kind") != "news":
                    raise ValueError("Multiple accepted candidates for one field")
                previous_index = accepted_local[pair]
                previous = items[previous_index]
                if reviewed_item(item, cutoff, start, template)[0] > reviewed_item(previous, cutoff, start, template)[0]:
                    items[previous_index] = deepcopy(item)
                continue
            accepted_local[pair] = len(items)
            items.append(deepcopy(item))
        for check in checkpoint.get("plugin_checks", []):
            if (type(check.get("calls")) is not int or check["calls"] < 0
                    or not check.get("name") or not check.get("status")):
                raise ValueError("Plugin checks need actual name/status/call count")
            plugin_checks.append(dict(deepcopy(check), shard_id=sid))
    supported = {evidence_pair(item, cutoff, template) for item in items}
    retry = []
    for pair, entry in merged.items():
        if entry["outcome"] == "verified" and pair not in supported:
            entry["previous_outcome"] = "verified"
            entry["outcome"] = "source_error"
            entry["reason"] += "; reviewed evidence absent or rejected; repair required"
            if entry.get("retry_after_repair_completed") is not True:
                entry["retry_required"] = True
            retry.append({"ticker": pair[0], "field": pair[1],
                          "shard_id": owners[pair], "reason": "evidence_not_accepted"})
    log = {"run_id": plan["run_id"], "baseline_sha256": template["baseline_sha256"],
           **{key: template[key] for key in ("cutoff", "news_window_start", *NEWS_CONTRACT_KEYS) if key in template},
           "model": models, "attempts": [merged[k] for k in sorted(merged)],
           "plugin_checks": plugin_checks, "source_checks": source_checks}
    if policies:
        # A strict shard or plan cannot be downgraded by a legacy checkpoint.
        log["coverage_policy"] = deepcopy(max(policies, key=lambda value: value["version"]))
    quality = assess_research_quality(log, plan.get("required_research_coverage_policy"))
    quality_pending = {(item["ticker"], item["field"]) for item in quality["pending_fields"]}
    pending = [{"ticker": pair[0], "field": pair[1], "shard_id": owner}
               for pair, owner in sorted(owners.items())
               if pair not in merged or merged[pair]["outcome"] not in TERMINAL
               or (merged[pair]["outcome"] == "source_error"
                   and merged[pair].get("retry_after_repair_completed") is not True)
               or merged[pair].get("audit_requires_retry") is True
               or merged[pair].get("retry_required") is True
               or pair in quality_pending]
    # A missing attempt is unfinished work. A no-result is a researched outcome
    # only after the saved quality checks and retry flags permit it to be final.
    not_researched = [{"ticker": pair[0], "field": pair[1], "shard_id": owner}
                      for pair, owner in sorted(owners.items()) if pair not in merged]
    pending_pairs = {(item["ticker"], item["field"]) for item in pending}
    searched_no_result = [{"ticker": pair[0], "field": pair[1], "shard_id": owners[pair]}
                          for pair, entry in sorted(merged.items())
                          if entry["outcome"] == "checked_no_relevant_result" and pair not in pending_pairs]
    outcome_counts, outcome_counts_by_field = {}, {}
    for pair in owners:
        if pair not in merged:
            label = "not_researched"
        elif pair in pending_pairs:
            label = "pending_review_or_retry"
        elif merged[pair]["outcome"] == "checked_no_relevant_result":
            label = "searched_no_result"
        else:
            label = merged[pair]["outcome"]
        outcome_counts[label] = outcome_counts.get(label, 0) + 1
        field_counts = outcome_counts_by_field.setdefault(pair[1], {})
        field_counts[label] = field_counts.get(label, 0) + 1
    errors = [{"ticker": pair[0], "field": pair[1], "shard_id": owners[pair],
               "reason": "source_error"}
              for pair, entry in sorted(merged.items())
              if entry["outcome"] == "source_error"
              and entry.get("retry_after_repair_completed") is not True]
    # Source errors remain explicit; they are retry candidates after repair,
    # not instructions for endless repeated calls against an unchanged failure.
    report = {"run_id": plan["run_id"], "plan_digest": plan["plan_digest"],
              "expected_tickers": sum(len(s["rows"]) for s in plan["shards"]),
              "expected_fields": len(owners), "logged_fields": len(merged),
              "schema_repairs": schema_repairs,
              "pending_fields": pending, "rejected_evidence": rejected,
              "not_researched_fields": not_researched,
              "searched_no_result_fields": searched_no_result,
              "research_outcome_counts": outcome_counts,
              "research_outcome_counts_by_field": outcome_counts_by_field,
              "retry_candidates": retry + [x for x in errors
                  if (x["ticker"], x["field"]) not in {(r["ticker"], r["field"]) for r in retry}],
              "missing_shards": [s["shard_id"] for s in plan["shards"]
                                 if s["shard_id"] not in seen_shards],
              "plugin_calls": sum(x["calls"] for x in plugin_checks),
              "plugin_calls_basis": "recorded claims; actual receipts measured separately",
              "coverage_policy_version": quality["policy_version"],
              "measured_source_checks": len(quality["checks"]),
              "malformed_source_checks": len(quality["invalid_checks"]),
              "research_quality_pending_fields": quality["pending_fields"],
              "warnings": quality["warnings"],
              "ready_for_import": not pending,
              "verified_import": False, "complete": False}
    already_queued = {(item["ticker"], item["field"]) for item in report["retry_candidates"]}
    report["retry_candidates"].extend({"ticker": ticker, "field": field,
                                       "shard_id": owners[(ticker, field)],
                                       "reason": "research_quality_insufficient"}
                                      for ticker, field in sorted(quality_pending - already_queued))
    evidence = dict(deepcopy(template), items=items)
    return {"research_log": log, "evidence": evidence, "report": report}


def repaired_retry_plan(report, repaired_pairs, already_retried=()):
    """Requeue a failed field once only after its actual failure is repaired."""
    repaired = {tuple(x) for x in repaired_pairs}
    retried = {tuple(x) for x in already_retried}
    return [deepcopy(item) for item in report["retry_candidates"]
            if (item["ticker"], item["field"]) in repaired
            and (item["ticker"], item["field"]) not in retried]


def worker_recovery_actions(plan, report, state):
    """Produce bounded pending-only work for the coordinator's actual agent tools.

    This never launches a model. The coordinator persists actual control results
    in state and calls this again after a worker completion/failure event.
    """
    owners = _owners(plan)
    if any(value.get('run_id') != plan['run_id'] or
           value.get('plan_digest') != plan['plan_digest'] for value in (report, state)):
        raise ValueError('Recovery state belongs to another run/plan')
    if state.get('run_active') is not True:
        return [{'action': 'stop', 'reason': 'explicit run-ID authorization required to resume'}]
    observed = state.get('observed_at_utc')
    now = timestamp(observed) if observed else datetime.now(timezone.utc)
    stall_seconds = plan.get('execution_policy', {}).get(
        'worker_stall_seconds_without_saved_outcome', 600)
    if type(stall_seconds) is not int or stall_seconds <= 0:
        raise ValueError('Invalid worker stall policy')
    pending = {}
    for item in report['pending_fields']:
        pair = item['ticker'], item['field']
        if owners.get(pair) != item['shard_id']:
            raise ValueError('Foreign pending field')
        pending.setdefault(item['shard_id'], {}).setdefault(pair[0], []).append(pair[1])
    actions = []
    for sid, tickers in pending.items():
        worker = state.get('workers', {}).get(sid, {})
        launches = worker.get('launch_attempts', 0)
        failures = worker.get('worker_failures', 0)
        if any(type(count) is not int or count < 0 for count in (launches, failures)):
            raise ValueError('Invalid worker attempt counters')
        replacement_number = None
        if worker.get('status') == 'running' and worker.get('agent_id'):
            # Heartbeats are intentionally ignored. Recovery age is measured
            # from saved research outcomes; no saved outcome means launch time.
            saved = worker.get('last_saved_outcome_at_utc') or worker.get('started_at_utc')
            stalled = False
            if saved:
                saved_at = timestamp(saved)
                stalled = (now - saved_at).total_seconds() >= stall_seconds
            if stalled:
                replacements = worker.get('replacement_count', 0)
                if type(replacements) is not int or replacements < 0:
                    raise ValueError('Invalid worker replacement counter')
                action = 'replace_stalled_pending' if replacements < 2 else 'coordinator_fallback'
                if action == 'replace_stalled_pending':
                    replacement_number = replacements + 1
            else:
                action = 'wait_for_event'
        elif state.get('agent_controls_available') is False or launches >= 3 or failures >= 3:
            action = 'coordinator_fallback'
        else:
            action = 'restart_pending' if launches or failures else 'launch'
        actions.append({'shard_id': sid, 'action': action,
                        'agent_id': worker.get('agent_id'),
                        'replacement_count': replacement_number,
                        'rows': [{'ticker': ticker, 'missing_fields': fields}
                                 for ticker, fields in list(tickers.items())[:20]],
                        'remaining_tickers': max(0, len(tickers) - 20)})
    return actions


