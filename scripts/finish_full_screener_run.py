#!/usr/bin/env python3
"""Finish the SAME source run; do not repeat stock discovery or provider pulls."""
import argparse
from contextlib import contextmanager
import csv
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
from screener.chatgpt_supplement import timestamp
from screener.full_run import finalize, read_csv, blank
from screener.chatgpt_supplement import apply_file
from screener.news_digest import DIGEST_WARNING_LABELS
from screener.digest_runtime import (CHECKPOINT, RECEIPT, DIGEST_FIELDS, FALLBACK_LABELS,
    LEGACY_FIELDS, bucket_fields, bucket_signature, digest_provenance, evidence_signature, field_value,
    quota_directory, state_directory)


@contextmanager
def digest_run_budget(run_root, cutoff, request_limit):
    values = {"SCREENER_GEMINI_USAGE_PATH": str(Path(run_root) / "gemini_request_usage.json"),
              "SCREENER_GEMINI_RUN_ID": Path(run_root).name,
              "SCREENER_SOURCE_CUTOFF": cutoff,
              "SCREENER_GEMINI_REQUEST_BUDGET": str(request_limit)}
    previous = {key: os.environ.get(key) for key in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _write_digest_updates(stage, updates):
    """Change digest fields only, keeping original CSV string representations."""
    for name, compatibility in (("extended_chatgpt_reviewed.csv", False),
                                ("screener_chatgpt_reviewed.csv", True)):
        file = stage / name
        fields, data = read_csv(file)
        for row in data:
            if row["Ticker"] not in updates:
                continue
            for field, value in updates[row["Ticker"]].items():
                if field not in fields and compatibility:
                    continue
                if field not in fields:
                    fields.append(field)
                row[field] = value
            if "Populated Field Count" in row:
                row["Populated Field Count"] = sum(
                    not blank(value) for field, value in row.items()
                    if field != "Populated Field Count")
        temporary = file.with_suffix(".csv.tmp")
        with temporary.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(data)
        temporary.replace(file)


def _signature(row, cutoff, *, weekly=False):
    names = ["Ticker", "News Source Method", "News Publication Precision",
             "News Published Date"]
    for suffix in ("", " 2", " 3"):
        names.extend("News " + field + suffix for field in ("Title", "URL", "Published At"))
        names.extend("News " + field + suffix for field in
                     ("Summary", "Source", "Provenance", "Source Description")
                     if not blank(row.get("News " + field + suffix)))
    if weekly:
        from screener.news_history import NEWS_HISTORY_COLUMNS
        names.extend(NEWS_HISTORY_COLUMNS)
    value = {"cutoff": cutoff, "evidence": {name: row.get(name, "") for name in names}}
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _is_gemini_digest(fields):
    """Recognize a saved Gemini digest that must be retained on replay."""
    fields = fields if isinstance(fields, dict) else {}
    provider = fields.get("Daily Digest Provider")
    provider = "" if blank(provider) else str(provider).strip().lower()
    return (not blank(fields.get("Daily Digest"))
            and fields.get("Daily Digest Method") == "gemini_headline_digest"
            and provider in {"", "gemini"})


def _is_gemini_success(fields):
    """Recognize a completed Gemini result suitable for checkpoint reuse."""
    fields = fields if isinstance(fields, dict) else {}
    return (_is_gemini_digest(fields)
            and fields.get("Daily Digest AI Status") in {"OK", "EXISTING_DIGEST"})

def _is_checkpoint_digest(fields):
    return (_is_gemini_digest(fields)
            and (_is_gemini_success(fields)
                 or fields.get("Daily Digest AI Status") in DIGEST_WARNING_LABELS))


def _digest_failure(status):
    return {"Daily Digest": "", "Daily Digest Method": "",
            "Daily Digest Provider": "", "Daily Digest AI Status": status}


def restore_digest_successes(stage, cutoff, checkpoint_path):
    """Restore exact-evidence Gemini output and any warning, without a model call."""
    if checkpoint_path is None:
        return {}, None
    checkpoint_path = Path(checkpoint_path)
    if not checkpoint_path.exists():
        return {}, None
    try:
        saved = json.loads(checkpoint_path.read_text())
        if (not isinstance(saved, dict) or saved.get("cutoff") != cutoff
                or not isinstance(saved.get("successes"), dict)):
            return {}, "STALE_OR_INVALID_CHECKPOINT"
    except (OSError, ValueError, TypeError):
        return {}, "UNREADABLE_CHECKPOINT"
    _, rows = read_csv(Path(stage) / "extended_chatgpt_reviewed.csv")
    updates = {}
    for row in rows:
        if _is_gemini_digest(row) and saved.get("version") != 2:
            continue
        entry = saved["successes"].get(row["Ticker"], {})
        entry = entry if isinstance(entry, dict) else {}
        fields = entry.get("fields", {})
        fields = fields if isinstance(fields, dict) else {}
        if saved.get("version") == 2 and entry.get("signature") == _signature(row, cutoff, weekly=True):
            weekly = {}
            for week in range(1, 5):
                prefix = f"Digest {week}w"
                valid = (not blank(fields.get(prefix)) and fields.get(prefix + " Method") == "gemini_headline_digest"
                         and fields.get(prefix + " Provider") in {None, "", "gemini"})
                existing = (not blank(row.get(prefix)) and row.get(prefix + " Method") == "gemini_headline_digest")
                if valid and not existing and not (week == 1 and _is_gemini_digest(row)):
                    weekly.update({name: value for name, value in fields.items()
                                   if name == prefix or name.startswith(prefix + " ")})
            if weekly:
                updates[row["Ticker"]] = weekly
            continue
        if (entry.get("signature") == _signature(row, cutoff)
                and _is_checkpoint_digest(fields)
                and ("News Evidence JSON" not in fields
                     or isinstance(fields["News Evidence JSON"], str))
                ):
            updates[row["Ticker"]] = {
                name: fields[name] for name in
                ("Daily Digest", "Daily Digest AI Status", "Daily Digest Method",
                 "Daily Digest Provider", "News Evidence JSON")
                if name in fields}
    if updates:
        _write_digest_updates(Path(stage), updates)
    return updates, None



def _weekly_gemini_followup(stage, cutoff, symbols, checkpoint_path):
    """Complete missing calendar buckets with one shared Gemini request budget."""
    import pandas as pd
    from screener.news_digest import enrich_news_frame
    from screener.news_history import WEEKLY_DIGEST_COLUMNS, NEWS_BUCKETS
    _, rows = read_csv(stage / "extended_chatgpt_reviewed.csv")
    checkpoint_path = Path(checkpoint_path) if checkpoint_path else None
    restored, warning = restore_digest_successes(stage, cutoff, checkpoint_path)
    if restored:
        _, rows = read_csv(stage / "extended_chatgpt_reviewed.csv")
    request_limit = int(os.getenv("SCREENER_GEMINI_REQUEST_BUDGET", "16"))
    if not 1 <= request_limit <= 32:
        raise ValueError("Gemini request budget must be between 1 and 32")
    disabled = os.getenv("SCREENER_SKIP_GEMINI", "").lower() in {"1", "true", "yes"}
    key = None if disabled else os.getenv("GEMINI_API_KEY")
    updates, saved = {}, {}
    def accept(enhanced):
        for row in enhanced.to_dict("records"):
            symbol = row["Ticker"]
            fields = {field: ("" if blank(row.get(field)) else row[field]) for field in
                (*WEEKLY_DIGEST_COLUMNS, "Daily Digest", "Daily Digest Method", "Daily Digest Provider",
                 "Daily Digest AI Status", "News Evidence JSON")}
            if disabled:
                for week in range(1, 5):
                    if blank(fields[f"Digest {week}w"]):
                        fields[f"Digest {week}w AI Status"] = "SKIPPED_BY_REQUEST"
                fields["Daily Digest AI Status"] = fields["Digest 1w AI Status"]
            updates[symbol] = fields
            # Keep returned Gemini text and any warning bound to its evidence.
            success = {}
            for week in range(1, 5):
                prefix = f"Digest {week}w"
                if fields[prefix] and fields[prefix + " Method"] == "gemini_headline_digest":
                    success.update({field: value for field, value in fields.items()
                                    if field == prefix or field.startswith(prefix + " ")})
            if success:
                original = next(item for item in rows if item["Ticker"] == symbol)
                saved[symbol] = {"signature": _signature(original, cutoff, weekly=True), "fields": success}
        _write_digest_updates(stage, updates)
        if checkpoint_path:
            from screener.compact import atomic_json
            atomic_json(checkpoint_path, {"version": 2, "cutoff": cutoff, "successes": saved})
    run_root = checkpoint_path.parent.parent if checkpoint_path and checkpoint_path.parent.name == "chatgpt" else stage
    with digest_run_budget(run_root, cutoff, request_limit):
        enhanced = enrich_news_frame(pd.DataFrame(rows), gemini_key=key,
            now=timestamp(cutoff), lookback_days=7, max_requests=request_limit,
            priority_tickers=set(symbols), on_checkpoint=accept)
    accept(enhanced)
    outcomes = enhanced.attrs.get("gemini_bucket_outcomes", {})
    bucket_counts = {f"{week}w": int(enhanced[f"Digest {week}w"].fillna("").astype(str).str.strip().ne("").sum())
                     for week in range(1, 5)}
    result = {"status": "SKIPPED_BY_REQUEST" if disabled else "ATTEMPTED" if key else "GEMINI_API_KEY_MISSING",
              "eligible": len(rows), "new_digests": bucket_counts["1w"],
              "newly_generated_digests": sum(value == "OK" for value in outcomes.values()),
              "reused_checkpoint_digests": len(restored), "digests_by_bucket": bucket_counts,
              "remaining_digests": sum(value != "OK" and value not in DIGEST_WARNING_LABELS
                                       for value in outcomes.values()),
              "retained_with_warnings": sum(
                  int(enhanced[f"Digest {week}w AI Status"].isin(DIGEST_WARNING_LABELS).sum())
                  for week in range(1, 5)),
              "gemini_request_attempts": enhanced.attrs.get("gemini_request_count", 0),
              "gemini_request_budget": request_limit, "updated_tickers": list(updates),
              "bucket_outcomes": outcomes, "batches": enhanced.attrs.get("gemini_batch_reports", [])}
    if warning:
        result["checkpoint_warning"] = warning
    return result

def gemini_followup(stage, cutoff, symbols, checkpoint_path=None, *, lookback_days=4, durable_quota=False):
    """Retry missing summaries independently; failures cannot discard good batches.

    Checkpoints bind returned text and its status to the exact dated evidence
    and cutoff. Provider failures without text are not cached as digests.
    """
    if lookback_days == 7:
        return _weekly_gemini_followup(stage, cutoff, symbols, checkpoint_path)
    _, rows = read_csv(stage / "extended_chatgpt_reviewed.csv")
    selected = [
        row for row in rows if not _is_gemini_digest(row)
        and (row["Ticker"] in symbols
             or str(row.get("Daily Digest AI Status") or "").startswith("GEMINI_ERROR_")
             or row.get("Daily Digest AI Status") == "AI_INPUT_LIMIT"
             or not blank(row.get("News Title")))
    ]
    existing = sum(row["Ticker"] not in symbols for row in selected)
    if not selected:
        return {"status": "NO_MISSING_DIGESTS", "new_digests": 0,
                "eligible": 0, "retried_existing": 0}

    updates = {}
    saved_successes = {}
    checkpoint_error = None
    checkpoint_path = Path(checkpoint_path) if checkpoint_path else None
    if checkpoint_path:
        updates, checkpoint_error = restore_digest_successes(stage, cutoff, checkpoint_path)
        try:
            old_checkpoint = json.loads(checkpoint_path.read_text())
            if old_checkpoint.get("cutoff") == cutoff and isinstance(old_checkpoint.get("successes"), dict):
                saved_successes = {ticker: entry for ticker, entry in old_checkpoint["successes"].items()
                    if isinstance(entry, dict) and _is_checkpoint_digest(entry.get("fields"))}
        except (OSError, ValueError, AttributeError):
            pass
        updates = {row["Ticker"]: updates[row["Ticker"]] for row in selected
                   if row["Ticker"] in updates}
    reused = len(updates)
    reused_successes = sum(_is_gemini_success(fields) for fields in updates.values())

    def summary_success(fields):
        return _is_gemini_success(fields)

    def save_successes():
        nonlocal checkpoint_error
        if not checkpoint_path:
            return
        successes = dict(saved_successes)
        for row in selected:
            fields = updates.get(row["Ticker"], {})
            if _is_checkpoint_digest(fields):
                successes[row["Ticker"]] = {
                    "signature": _signature(row, cutoff), "fields": fields}
        try:
            checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = checkpoint_path.with_suffix(checkpoint_path.suffix + ".tmp")
            temporary.write_text(json.dumps({"version": 1, "cutoff": cutoff,
                                            "successes": successes}, indent=2) + "\n")
            temporary.replace(checkpoint_path)
        except OSError as exc:
            checkpoint_error = type(exc).__name__

    key = os.getenv("GEMINI_API_KEY")
    disabled = os.getenv("SCREENER_SKIP_GEMINI", "").lower() in {"1", "true", "yes"}
    status = "ATTEMPTED"
    batch_results = []
    invocations = retry_count = requests_used = 0
    request_limit = int(os.getenv("SCREENER_GEMINI_REQUEST_BUDGET", "16"))
    if not 1 <= request_limit <= 32:
        raise ValueError("Gemini request budget must be between 1 and 32")
    pending_rows = [row for row in selected if row["Ticker"] not in updates]
    if not pending_rows:
        status = "COMPLETE_FROM_CHECKPOINT"
    elif disabled or not key:
        status = "SKIPPED_BY_REQUEST" if disabled else "GEMINI_API_KEY_MISSING"
        for row in pending_rows:
            updates[row["Ticker"]] = _digest_failure(status)
    elif pending_rows:
        import pandas as pd
        from importlib import import_module
        news_digest = import_module('screener.news_digest')
        enrich_news_frame = news_digest.enrich_news_frame
        # Keep wrapper batches aligned with the adapter's documented limit.
        # The hard cap protects this orchestration boundary if an adapter
        # configuration is raised accidentally. Test doubles without the
        # exported setting retain the conservative legacy batch size.
        adapter_limit = getattr(news_digest, "MAX_GEMINI_TICKERS", 5)
        try:
            batch_size = min(40, max(1, int(adapter_limit)))
        except (TypeError, ValueError):
            batch_size = 5

        try:
            budget = min(900.0, max(0.0, float(os.getenv("SCREENER_GEMINI_SECONDS", "480"))))
        except ValueError:
            budget = 480.0
        deadline = time.monotonic() + budget
        digest_options = {}
        if durable_quota:
            try:
                from screener.digest_dispatch import MODEL_LIMITS, _Quota
                account_deadline = time.time() + budget
                digest_options["account_quota"] = _Quota(
                    "gemini", quota_directory(ROOT), MODEL_LIMITS["gemini"], account_deadline)
            except (OSError, ValueError):
                for row in pending_rows:
                    updates[row["Ticker"]] = _digest_failure("QUOTA_LEDGER_INVALID")
                pending_rows = []
                status = "PARTIAL"
        permanent_failure = None
        for start in range(0, len(pending_rows), batch_size):
            batch = pending_rows[start:start + batch_size]
            pending = batch
            batch_requests = 0
            for attempt in range(2):
                if not pending:
                    break
                if (permanent_failure or time.monotonic() >= deadline
                        or requests_used >= request_limit or batch_requests >= 3):
                    status = "PARTIAL"
                    for row in pending:
                        updates[row["Ticker"]] = _digest_failure(
                            permanent_failure or ("GEMINI_REQUEST_BUDGET_EXHAUSTED"
                                if requests_used >= request_limit or batch_requests >= 3
                                else "GEMINI_DEFERRED_TIME_BUDGET"))
                    break
                try:
                    invocations += 1
                    received = {}
                    wanted = {row["Ticker"] for row in pending}
                    invocation_requests = 0
                    def accept(enhanced):
                        nonlocal requests_used, batch_requests, invocation_requests
                        used = int(enhanced.attrs.get("gemini_request_count", 0))
                        requests_used += max(0, used - invocation_requests)
                        batch_requests += max(0, used - invocation_requests)
                        invocation_requests = max(invocation_requests, used)
                        received.clear()
                        for row in enhanced.to_dict("records"):
                            symbol = str(row.get("Ticker") or "").strip().upper()
                            if symbol not in wanted or symbol in received:
                                raise ValueError("Unexpected or duplicate digest ticker")
                            result = {"Daily Digest AI Status":
                                      str(row.get("Daily Digest AI Status") or "GEMINI_ERROR_EMPTY_STATUS")}
                            for field in ("News Evidence JSON", "Daily Digest Method", "Daily Digest Provider"):
                                if field in row:
                                    result[field] = row[field]
                            result["Daily Digest"] = "" if blank(row.get("Daily Digest")) else row["Daily Digest"]
                            received[symbol] = result
                            if not blank(result.get("Daily Digest")):
                                updates[symbol] = result
                        save_successes()
                        _write_digest_updates(stage, updates)
                    run_root = checkpoint_path.parent.parent if checkpoint_path and checkpoint_path.parent.name == "chatgpt" else stage
                    with digest_run_budget(run_root, cutoff, request_limit):
                        model_rows = [dict(row, **{"Daily Digest": "", "Daily Digest Method": "",
                                                   "Daily Digest Provider": ""})
                                      if not _is_gemini_digest(row)
                                      else row for row in pending]
                        enhanced = enrich_news_frame(pd.DataFrame(model_rows), gemini_key=key,
                            now=timestamp(cutoff), lookback_days=lookback_days,
                            max_requests=min(request_limit - requests_used, 3 - batch_requests),
                            on_checkpoint=accept, **digest_options)
                    accept(enhanced)
                    for row in pending:
                        symbol = row["Ticker"]
                        updates[symbol] = received.get(symbol, _digest_failure("GEMINI_ERROR_MISSING_ROW"))
                except Exception as exc:
                    for row in pending:
                        if not _is_checkpoint_digest(updates.get(row["Ticker"], {})):
                            updates[row["Ticker"]] = _digest_failure(
                                "GEMINI_ERROR_ADAPTER_" + type(exc).__name__.upper())
                # A bad key/model cannot be repaired by repeating every ticker.
                errors = {updates[row["Ticker"]]["Daily Digest AI Status"] for row in pending}
                fatal = sorted(errors & {"GEMINI_ERROR_400", "GEMINI_ERROR_401",
                                         "GEMINI_ERROR_403", "GEMINI_ERROR_404"})
                if fatal:
                    permanent_failure = fatal[0]
                retry = [row for row in pending
                         if not _is_checkpoint_digest(updates[row["Ticker"]])
                         and updates[row["Ticker"]]["Daily Digest AI Status"].startswith("GEMINI_ERROR_")]
                save_successes()
                _write_digest_updates(stage, updates)
                pending = retry if attempt == 0 and not permanent_failure else []
                retry_count += len(pending)
            batch_results.append({"tickers": len(batch), "statuses": {
                row["Ticker"]: updates[row["Ticker"]]["Daily Digest AI Status"] for row in batch}})
    _write_digest_updates(stage, updates)
    save_successes()
    success = sum(summary_success(value) for value in updates.values())
    fallback_count = sum(value.get("Daily Digest Method") == "headline_roundup_fallback"
                         for value in updates.values())
    counts = {}
    for value in updates.values():
        outcome = value.get("Daily Digest AI Status", "")
        counts[outcome] = counts.get(outcome, 0) + 1
    result = {"status": status, "eligible": len(selected),
              "retried_existing": existing, "new_digests": success,
              "newly_generated_digests": success - reused_successes,
              "reused_checkpoint_digests": reused,
              "remaining_digests": len(selected) - sum(_is_checkpoint_digest(value) for value in updates.values()),
              "retained_with_warnings": sum(value.get("Daily Digest AI Status") in DIGEST_WARNING_LABELS
                                            for value in updates.values()),
              "headline_roundup_fallbacks": fallback_count,
              "batch_invocations": invocations, "retried_after_error": retry_count,
              "gemini_request_attempts": requests_used, "gemini_request_budget": request_limit,
              "updated_tickers": list(updates), "statuses": counts,
              "batches": batch_results}
    if checkpoint_path:
        result["checkpoint_path"] = str(checkpoint_path)
    if checkpoint_error:
        result["checkpoint_warning"] = checkpoint_error
    return result


def restore_production_digests(stage, cutoff, checkpoint_path):
    """Load only exact-cutoff and exact-bucket outcomes from a prior attempt."""
    import pandas as pd

    if not checkpoint_path or not Path(checkpoint_path).is_file():
        return {}, None
    try:
        saved = json.loads(Path(checkpoint_path).read_text())
        if (saved.get("version") != 1 or saved.get("cutoff") != cutoff
                or not isinstance(saved.get("digests"), dict)):
            return {}, "STALE_OR_INVALID_PRODUCTION_CHECKPOINT"
    except (OSError, ValueError, AttributeError):
        return {}, "UNREADABLE_PRODUCTION_CHECKPOINT"
    _, rows = read_csv(stage / "extended_chatgpt_reviewed.csv")
    updates = {}
    for raw in rows:
        row = pd.Series(raw)
        symbol = row["Ticker"]
        by_week = saved["digests"].get(symbol)
        if not isinstance(by_week, dict):
            continue
        for week in range(1, 5):
            entry = by_week.get(str(week))
            if not isinstance(entry, dict):
                continue
            signature = bucket_signature(row, cutoff, week)
            fields = entry.get("fields")
            prefix = f"Digest {week}w"
            if (not signature or signature != entry.get("signature")
                    or not isinstance(fields, dict) or not isinstance(fields.get(prefix), str)
                    or not fields[prefix].strip() or fields.get(prefix + " Cutoff") != timestamp(cutoff).isoformat()
                    or evidence_signature(fields.get(prefix + " Evidence JSON")) != signature
                    or not digest_provenance(fields.get(prefix + " Method"), fields.get(prefix + " Provider"))):
                continue
            if (not blank(row.get(prefix)) and row.get(prefix + " Cutoff") == fields.get(prefix + " Cutoff")
                    and row.get(prefix + " Evidence JSON") == fields.get(prefix + " Evidence JSON")
                    and digest_provenance(row.get(prefix + " Method"), row.get(prefix + " Provider"))):
                continue
            restored = updates.setdefault(symbol, {})
            restored.update({field: fields.get(field, "") for field in bucket_fields(week)})
            if week == 1:
                restored.update({field: fields.get(field, "") for field in LEGACY_FIELDS})
    if updates:
        _write_digest_updates(stage, updates)
    return updates, None


def production_digest_followup(stage, cutoff, symbols, checkpoint_path, *, run_id, run_root, provider_names=None):
    """Finish weekly digests while saving any available provider's dated output."""
    import pandas as pd
    from screener.compact import atomic_json
    from screener.digest_budget import GeminiRequestBudget
    from screener.digest_dispatch import enrich_production_digests

    _, rows = read_csv(stage / "extended_chatgpt_reviewed.csv")
    baseline = {row["Ticker"]: pd.Series(row) for row in rows}
    signatures = {(ticker, week): bucket_signature(row, cutoff, week)
                  for ticker, row in baseline.items() for week in range(1, 5)}
    restored, warning = restore_production_digests(stage, cutoff, checkpoint_path)
    if restored:
        _, rows = read_csv(stage / "extended_chatgpt_reviewed.csv")
    budget_path = run_root / "gemini_request_usage.json"
    configured_limit = os.getenv("SCREENER_GEMINI_REQUEST_BUDGET")
    if configured_limit is None:
        try:
            configured_limit = json.loads(budget_path.read_text())["limit"]
        except (OSError, ValueError, KeyError, TypeError):
            try:
                configured_limit = json.loads((run_root / "health.json").read_text())["local_runtime_budgets"]["gemini_request_budget"]
            except (OSError, ValueError, KeyError, TypeError):
                configured_limit = 16
    request_limit = int(configured_limit)
    budget = GeminiRequestBudget(budget_path, request_limit, run_id, cutoff)
    updates = dict(restored)
    last_receipt = {}

    def accept(enhanced):
        nonlocal last_receipt
        changed, saved = {}, {}
        for row in enhanced.to_dict("records"):
            ticker = row["Ticker"]
            fields = {field: "" if pd.isna(row[field]) else row[field]
                      for field in DIGEST_FIELDS if field in row}
            if any(field_value(value) != field_value(baseline[ticker].get(field))
                   for field, value in fields.items()):
                changed[ticker] = fields
            for week in range(1, 5):
                prefix = f"Digest {week}w"
                signature = signatures[ticker, week]
                if (signature and field_value(fields.get(prefix))
                        and fields.get(prefix + " Cutoff") == timestamp(cutoff).isoformat()
                        and evidence_signature(fields.get(prefix + " Evidence JSON")) == signature
                        and digest_provenance(fields.get(prefix + " Method"), fields.get(prefix + " Provider"))):
                    names = bucket_fields(week) + (LEGACY_FIELDS if week == 1 else ())
                    saved.setdefault(ticker, {})[str(week)] = {
                        "signature": signature, "fields": {field: fields.get(field, "") for field in names}}
        if checkpoint_path:
            atomic_json(checkpoint_path, {"version": 1, "cutoff": cutoff, "digests": saved})
        if changed:
            _write_digest_updates(stage, changed)
            updates.update(changed)
        receipt = enhanced.attrs.get("production_digest_receipt")
        if isinstance(receipt, dict):
            atomic_json(stage / RECEIPT, receipt)
            last_receipt = receipt
        print("Completion digest checkpoint saved", flush=True)

    error = None
    try:
        enhanced = enrich_production_digests(
            pd.DataFrame(rows), now=timestamp(cutoff), priority_tickers=set(symbols),
            ledger_root=state_directory(ROOT), quota_root=quota_directory(ROOT),
            run_id=run_id, gemini_budget=budget, provider_names=provider_names,
            max_gemini_requests=request_limit, deadline_seconds=780, on_checkpoint=accept)
        accept(enhanced)
    except Exception as exc:
        # Keep validated batches already saved by the callback if later work stops.
        error = type(exc).__name__
        if updates:
            _write_digest_updates(stage, updates)
    _, final_rows = read_csv(stage / "extended_chatgpt_reviewed.csv")
    bucket_counts, providers, statuses = {}, Counter(), Counter()
    newly_generated = remaining = warned = 0
    for week in range(1, 5):
        prefix = f"Digest {week}w"
        bucket_counts[f"{week}w"] = 0
        for row in final_rows:
            ticker = row["Ticker"]
            if not signatures[ticker, week]:
                continue
            status = row.get(prefix + " AI Status") or "UNREPORTED"
            statuses[status] += 1
            if blank(row.get(prefix)) or not digest_provenance(
                    row.get(prefix + " Method"), row.get(prefix + " Provider")):
                remaining += 1
                continue
            bucket_counts[f"{week}w"] += 1
            providers[row.get(prefix + " Provider") or "gemini"] += 1
            if (field_value(baseline[ticker].get(prefix)) != field_value(row[prefix])
                    and not field_value(restored.get(ticker, {}).get(prefix))):
                newly_generated += 1
            if status in DIGEST_WARNING_LABELS or status in FALLBACK_LABELS:
                warned += 1
    result = {"status": "PARTIAL" if error or remaining else "COMPLETE",
              "provider": "production", "eligible": sum(bool(value) for value in signatures.values()),
              "new_digests": bucket_counts["1w"], "newly_generated_digests": newly_generated,
              "reused_checkpoint_digests": sum(
                  any(key == f"Digest {week}w" and bool(value) for week in range(1, 5))
                  for fields in restored.values() for key, value in fields.items()),
              "digests_by_bucket": bucket_counts, "remaining_digests": remaining,
              "retained_with_warnings": warned, "provider_counts": dict(providers),
              "statuses": dict(statuses), "updated_tickers": list(updates),
              "production_digest_receipt": last_receipt}
    if error:
        result["error_type"] = error
    if warning:
        result["checkpoint_warning"] = warning
    return result


def choose_digest_followup(provider, evidence_path, contract, checkpoint):
    """Select a declared provider; this selection makes no model/API call."""
    if provider not in {"auto", "gemini", "chatgpt", "skip"}:
        raise ValueError("Unknown digest provider")
    if evidence_path and provider in {"gemini", "skip"}:
        raise ValueError("Digest evidence requires the auto or chatgpt provider")
    if provider == "chatgpt" and not evidence_path:
        raise ValueError("ChatGPT digests require a reviewed --digest-evidence file")
    lookback = 7 if contract.get("news_contract_version") == 2 else 4
    disabled = os.getenv("SCREENER_SKIP_GEMINI", "").lower() in {"1", "true", "yes"}
    hosted_keys = ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY") if lookback == 7 else ("GEMINI_API_KEY",)
    hosted_available = not disabled and any(os.getenv(key) for key in hosted_keys)
    checkpoint = Path(checkpoint) if checkpoint else None
    run_root = checkpoint.parent.parent if checkpoint and checkpoint.parent.name == "chatgpt" else None
    if evidence_path and (provider == "chatgpt" or provider == "auto" and not hosted_available):
        from screener.reviewed_digest import reviewed_digest_followup
        reviewed = reviewed_digest_followup(evidence_path, run_id=contract["run_id"],
                                            baseline_hashes=contract["baseline_hashes"],
                                            lookback_days=lookback)
        def restored_review(stage, cutoff, symbols):
            restored, warning = restore_digest_successes(stage, cutoff, checkpoint)
            if lookback == 7 and run_root:
                production, production_warning = restore_production_digests(stage, cutoff, run_root / CHECKPOINT)
                restored.update(production)
                warning = warning or production_warning
            result = reviewed(stage, cutoff, symbols)
            result["updated_tickers"] = list(dict.fromkeys(
                [*restored, *result.get("updated_tickers", [])]))
            result["reused_checkpoint_digests"] = len(restored)
            if warning:
                result["checkpoint_warning"] = warning
            return result
        return restored_review
    if provider == "skip" or disabled and provider in {"auto", "gemini"}:
        return lambda stage, cutoff, symbols: {"status": "SKIPPED_BY_REQUEST", "provider": "skip",
                                              "new_digests": 0, "updated_tickers": []}
    if provider in {"auto", "gemini"} and lookback == 7:
        def production(stage, cutoff, symbols):
            root = run_root or stage
            options = {"provider_names": {"gemini"}} if provider == "gemini" else {}
            return production_digest_followup(stage, cutoff, symbols,
                root / CHECKPOINT, run_id=str(contract["run_id"]), run_root=root, **options)
        return production

    def followup(stage, cutoff, symbols):
        result = gemini_followup(stage, cutoff, symbols, checkpoint_path=checkpoint,
                                 lookback_days=lookback, durable_quota=True)
        result["provider"] = "gemini"
        if result.get("remaining_digests", 0):
            result["next_action"] = ("Save the Gemini checkpoint, prepare a new digest template "
                                     "from the original source plus matching checkpoint successes, review the "
                                     "remaining headline evidence in ChatGPT, then import that bound artifact "
                                     "with --digest-provider chatgpt. Do not recollect stocks.")
            if provider == "auto" and result["status"] == "GEMINI_API_KEY_MISSING":
                result["status"] = "CHATGPT_DIGEST_EVIDENCE_REQUIRED"
        return result
    return followup


def cache_accepted_news(stage, cutoff, *, cache_dir=None):
    """Carry accepted, reviewed news forward without caching rejected candidates."""
    from collectors.news_ledger import RollingNewsSources, canonical_url
    from screener.news_history import NEWS_BUCKETS, publication_value
    stage = Path(stage)
    report = json.loads((stage / 'extended_chatgpt_reviewed.report.json').read_text())
    accepted = {(item['ticker'], item['field'], item['source'])
                for item in report.get('applied', [])}
    ledger = RollingNewsSources(cache_dir=cache_dir or ROOT / '.cache/compact',
                                cutoff=timestamp(cutoff), feeds=())
    count = 0
    for row in read_csv(stage / 'extended_chatgpt_reviewed.csv')[1]:
        for bucket in NEWS_BUCKETS:
            url = row.get(bucket['url'])
            if (row['Ticker'], bucket['title'], url) not in accepted:
                continue
            published = publication_value(row.get(bucket['published']) or
                (row.get('News Published Date') if bucket['title'] == 'News Title' else None))
            if published is None:
                continue
            ledger.state['stories'][canonical_url(url)] = {
                'publication_verified': True, 'symbols': [row['Ticker']],
                'publication_precision': 'timestamp' if hasattr(published, 'hour') else 'date',
                'first_observed': row.get('News Enriched At UTC', ''),
                'source_scope': 'accepted reviewed publisher evidence',
                'content': {'title': row[bucket['title']], 'pubDate': published.isoformat(),
                            'canonicalUrl': {'url': url}}}
            count += 1
    if count:
        ledger._save()
    return count


def main():
    parser = argparse.ArgumentParser()
    for name in ("run-directory", "evidence", "research-log", "output"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--digest-provider", choices=("auto", "gemini", "chatgpt", "skip"), default="auto",
                        help="auto uses the free production digest stack; gemini selects the legacy Gemini adapter")
    parser.add_argument("--digest-evidence", help="Reviewed ChatGPT digest JSON; no OpenAI API is called")
    parser.add_argument("--digest-template", help="Write a bound review template only, without finalizing or model calls")
    args = parser.parse_args()
    allowed = (ROOT / "outputs/research").resolve()
    for value in (args.run_directory, args.evidence, args.research_log, args.output,
                  args.digest_evidence, args.digest_template):
        if value is None:
            continue
        if not Path(value).resolve().is_relative_to(allowed):
            parser.error("All run paths must stay inside outputs/research")
    contract = json.loads((Path(args.run_directory) / "full_run_status.json").read_text())
    if args.digest_template:
        from screener.reviewed_digest import build_reviewed_digest_template
        target = Path(args.digest_template)
        if target.exists():
            parser.error("Choose a new digest template path to preserve previous review work")
        with tempfile.TemporaryDirectory() as work:
            stage = Path(work)
            for source, output, compatibility in (("extended.csv", "extended_chatgpt_reviewed.csv", False),
                                                   ("screener.csv", "screener_chatgpt_reviewed.csv", True)):
                apply_file(Path(args.run_directory) / source, args.evidence, stage / output,
                           compatibility=compatibility)
            restore_digest_successes(stage, contract["cutoff"],
                                     Path(args.run_directory) / "chatgpt/gemini_checkpoint.json")
            if contract.get("news_contract_version") == 2:
                restore_production_digests(stage, contract["cutoff"], Path(args.run_directory) / CHECKPOINT)
            template = build_reviewed_digest_template(
                stage, run_id=contract["run_id"], cutoff=contract["cutoff"],
                baseline_hashes=contract["baseline_hashes"],
                lookback_days=7 if contract.get("news_contract_version") == 2 else 4)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(template, indent=2) + "\n")
        print(json.dumps({"status": "DIGEST_TEMPLATE_SAVED", "path": str(target), "model_calls": 0}))
        return
    checkpoint = Path(args.run_directory) / "chatgpt/gemini_checkpoint.json"

    try:
        followup = choose_digest_followup(args.digest_provider, args.digest_evidence, contract, checkpoint)
    except ValueError as exc:
        parser.error(str(exc))

    result = finalize(args.run_directory, args.evidence, args.research_log, args.output,
                      digest_enricher=followup, continue_on_rejected=True)
    try:
        result['news_cached_for_future_runs'] = cache_accepted_news(args.output, contract['cutoff'])
    except (OSError, ValueError, KeyError):
        result['news_cache_status'] = 'CACHE_SAVE_FAILED; completed CSVs preserved'
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

