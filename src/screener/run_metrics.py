"""Build honest, offline summaries from receipts already saved for one run."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


KEY_FIELDS = (
    "Price", "Volume", "Market Cap", "Shares Float", "Short Float",
    "Short Ratio", "Short Interest", "Insider Ownership",
    "Institutional Ownership", "Insider Transactions",
    "Institutional Transactions", "EPS Growth This Year", "EPS Surprise",
    "Revenue Surprise", "Analyst Recom", "Earnings Date", "News Title",
    "Daily Digest", "Current Ratio", "Quick Ratio", "LT Debt/Equity",
    "Total Debt/Equity",
)


def _json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _csv(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))
    except (OSError, UnicodeError, csv.Error):
        return []


def _present(value: Any) -> bool:
    if value is None:
        return False
    return str(value).strip().lower() not in {"", "nan", "none", "null", "<na>"}


def _rows_by_ticker(rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    result = {}
    for row in rows:
        ticker = (row.get("Ticker") or row.get("Yahoo Ticker") or "").strip().upper()
        if ticker:
            result[ticker] = row
    return result


def _status_counts(values):
    counts: dict[str, int] = {}
    for value in values:
        key = str(value)
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def _failure_count(report: dict[str, Any]) -> int | None:
    if isinstance(report.get("failures"), int):
        return report["failures"]
    counts = report.get("http_status_counts")
    if isinstance(counts, dict):
        total = 0
        for code, count in counts.items():
            try:
                if not 200 <= int(code) < 300:
                    total += int(count)
            except (TypeError, ValueError):
                continue
        return total
    statuses = report.get("http_statuses")
    if isinstance(statuses, list):
        return sum(1 for code in statuses if _not_2xx(code))
    records = report.get("requests")
    if isinstance(records, list):
        return sum(1 for item in records if isinstance(item, dict) and (
            _not_2xx(item.get("http_status")) or _not_2xx(str(item.get("status", "")).removeprefix("HTTP_"))
            or str(item.get("status", "")).upper().startswith(("SOURCE_FAILED", "SOURCE_TIMEOUT", "SOURCE_BLOCKED"))
            or str(item.get("status", "")).upper()
            in {"ERROR", "FAILED", "TIMEOUT", "RATE_LIMITED", "BLOCKED"}))
    if isinstance(report.get("http_errors"), int):
        # Keep timeouts and worker errors separate below; receipts do not prove
        # that these categories never describe the same failed item.
        return report["http_errors"]
    return None


def _not_2xx(value):
    try:
        code = int(value)
    except (TypeError, ValueError):
        return False
    return not 200 <= code < 300


def _retry_count(report: dict[str, Any]) -> int | None:
    for key in ("retries", "retry_count", "retry_attempts", "retries_used"):
        value = report.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _skip_reason(report: dict[str, Any], requests):
    for key in ("skip_reason", "skipped_reason", "reason", "error_message"):
        value = report.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()[:240]
    status = str(report.get("status", "")).strip().upper()
    if "CREDENTIAL" in status or status == "KEY_MISSING":
        return "CREDENTIALS_MISSING"
    if "NOT_CONFIGURED" in status or report.get("configured") is False:
        return "SOURCE_NOT_CONFIGURED"
    if "NO_ELIGIBLE" in status or "NO_CANDIDATE" in status or "NO_MISSING" in status:
        return "NO_ELIGIBLE_ROWS_OR_FIELDS"
    if "COOLDOWN" in status or "RATE_LIMIT" in status or "429" in status:
        return "PROVIDER_COOLDOWN_OR_RATE_LIMIT"
    if requests == 0:
        return "NO_ATTEMPT_REASON_NOT_RECORDED"
    return None


def _usage_row(source, provider, requests, report, *, quota=None):
    if not isinstance(report, dict):
        report = {}
    waits = report.get("rate_limit_wait_seconds")
    if waits is None:
        waits = report.get("rate_limit_wait_seconds", report.get("rate_limit_wait", 0))
    failures = 0 if requests == 0 else _failure_count(report)
    return {
        "source": source,
        "provider": provider,
        "requests": requests if isinstance(requests, int) else None,
        "failures": failures,
        "timeouts": report.get("timeouts"),
        "worker_errors": report.get("worker_errors"),
        "retries": _retry_count(report),
        "rate_limit_wait_seconds": round(float(waits), 3) if isinstance(waits, (int, float)) else None,
        "quota_headers": quota if isinstance(quota, dict) else report.get("quota_headers", {}),
        "http_status_counts": report.get("http_status_counts") or _status_counts(report.get("http_statuses", [])),
        "result_status": report.get("status"),
        "skipped_reason": _skip_reason(report, requests),
        "duration_seconds": report.get("duration_seconds", report.get("runtime_seconds",
            report.get("elapsed_seconds"))),
    }


def _fill_receipts(output: Path) -> dict[str, int]:
    """Count only accepted fills named explicitly in saved provider receipts."""
    fills: dict[str, set[str]] = {}
    candidates = [
        output / "financial_apis/priority_api_report.json",
        output / "financial_apis/financial_enrichment_report.json",
        output / "financial_apis/finviz_report.json",
        output / "finviz_final_report.json",
    ]
    for path in candidates:
        report = _json(path)
        sequences = [report.get("fills"), report.get("accepted_fills"), report.get("filled")]
        finviz = report.get("finviz")
        if isinstance(finviz, dict):
            sequences.extend((finviz.get("filled"), finviz.get("accepted_fills")))
        for sequence in sequences:
            if not isinstance(sequence, list):
                continue
            for item in sequence:
                if not isinstance(item, dict):
                    continue
                field = str(item.get("field") or item.get("column") or "").strip()
                ticker = str(item.get("ticker") or item.get("symbol") or "").strip().upper()
                value = item.get("value", item.get("new_value", ""))
                if field and ticker and _present(value):
                    fills.setdefault(field, set()).add(ticker)
    return {name: len(values) for name, values in sorted(fills.items())}


def _provider_usage(output: Path, health: dict[str, Any]):
    sources = []
    discovery = health.get("discovery_requests")
    if isinstance(discovery, dict):
        sources.append(_usage_row("universe discovery", discovery.get("provider", "Yahoo screener"), discovery.get("requests"), discovery))
    optional_discovery = _json(output / "bulk_discovery_report.json")
    if optional_discovery.get("fallback_used") is True:
        sources.append(_usage_row("bulk discovery before Yahoo fallback", "TradingView scanner",
                                  optional_discovery.get("requests"), optional_discovery))
    bulk = health.get("bulk_price_report")
    if isinstance(bulk, dict):
        sources.append(_usage_row("bulk history", bulk.get("source", "Alpaca bulk history"),
                                  bulk.get("requests"), bulk,
                                  quota=bulk.get("quota_headers")))
    collection = health.get("collection")
    yahoo = collection.get("yahoo_request_report") if isinstance(collection, dict) else None
    if isinstance(yahoo, dict):
        sources.append(_usage_row("ticker details and history", "Yahoo", yahoo.get("requests"), yahoo))

    for stage, folder in (("news", output),
                          ("unvisited row news", output / "unvisited_source_news")):
        news = _json(folder / "keyed_news_discovery_report.json")
        keyless = _json(folder / "keyless_news_report.json")
        # The unvisited stage originally saved its HTTP receipt inside extras.
        if stage == "unvisited row news" and not keyless:
            keyless = (_json(output / "extras_report.json").get("stages", {})
                       .get("unvisited_source_news", {}))
        keyless = keyless if isinstance(keyless, dict) else {}
        http = keyless.get("http") if isinstance(keyless.get("http"), dict) else {}
        shared_count = http.get("requests")
        providers = news.get("providers") if isinstance(news.get("providers"), dict) else {}
        for provider, report in sorted(providers.items()):
            if not isinstance(report, dict):
                continue
            row = _usage_row(stage + " search attempts", provider, report.get("requests"), report)
            # APIs use this same BoundedHttpClient. Their attempts are a
            # breakdown of the parent receipt, not extra network requests.
            row["counted_in_total"] = not isinstance(shared_count, int)
            row["request_basis"] = "provider attempts; may include a stopped circuit"
            sources.append(row)
        if isinstance(shared_count, int):
            sources.append(_usage_row(stage + " shared HTTP transport",
                "news APIs, feeds and publisher pages", shared_count, http))

    tested = _json(output / "tested_sources_report.json")
    for provider, report in sorted(tested.get("providers", {}).items()):
        if isinstance(report, dict):
            sources.append(_usage_row("tested field adapters", provider,
                                      report.get("requests"), report))

    priority = _json(output / "financial_apis/priority_api_report.json")
    attempts = priority.get("requests")
    if isinstance(attempts, list):
        grouped: dict[str, list[dict[str, Any]]] = {}
        for attempt in attempts:
            if isinstance(attempt, dict):
                grouped.setdefault(str(attempt.get("provider") or "unknown"), []).append(attempt)
        for provider, records in sorted(grouped.items()):
            report = {"requests": records,
                      "http_status_counts": _status_counts([x.get("http_status", "unknown") for x in records])}
            sources.append(_usage_row("priority financial fields", provider, len(records), report))
    configured = priority.get("configured")
    if isinstance(configured, dict):
        for provider, is_configured in sorted(configured.items()):
            if is_configured is False:
                sources.append(_usage_row("priority financial fields", provider, 0,
                    {"configured": False, "status": "NOT_CONFIGURED"}))
    finviz = _json(output / "finviz_final_report.json") or priority.get("finviz")
    if isinstance(finviz, dict) and isinstance(finviz.get("attempted"), int):
        sources.append(_usage_row("missing-field backup", "Finviz",
                                  finviz["attempted"], {**finviz, "requests": finviz.get("attempts", [])}))

    production = _json(output / "production_digest_receipt.json")
    providers = production.get("providers")
    if isinstance(providers, dict):
        for provider, details in sorted(providers.items()):
            if isinstance(details, dict) and isinstance(details.get("requests"), int):
                sources.append(_usage_row("weekly digest dispatcher", provider, details["requests"], details))

    gemini = _json(output / "gemini_request_usage.json")
    if isinstance(gemini.get("requests"), int) and not (isinstance(providers, dict) and "gemini" in providers):
        sources.append({"source": "daily digest", "provider": "Gemini", "requests": gemini["requests"],
                        "failures": None, "retries": None, "rate_limit_wait_seconds": None,
                        "quota_headers": {}, "http_status_counts": {},
                        "result_status": "attempts recorded; per-request HTTP outcomes are in digest statuses"})

    known = sum(row["requests"] for row in sources if isinstance(row.get("requests"), int)
                and row.get("counted_in_total", True))
    unknown = []
    if not isinstance(collection, dict) or not isinstance(yahoo, dict):
        unknown.append("Yahoo detail route")
    if not _json(output / "keyless_news_report.json"):
        unknown.append("publisher/web page retrieval")
    if not _json(output / "financial_apis/priority_api_report.json"):
        unknown.append("priority financial providers")
    # These source routes do not yet save one complete run-level request ledger.
    if not any("tradingview" in str(x.get("provider", "")).lower() for x in sources):
        unknown.append("TradingView scanner")
    if not any("SEC" in str(x.get("provider")) for x in sources):
        unknown.append("SEC filing and XBRL requests")
    for route in unknown:
        sources.append({"source": "source route receipt", "provider": route,
                        "requests": None, "failures": None, "retries": None,
                        "timeouts": None, "worker_errors": None,
                        "rate_limit_wait_seconds": None, "quota_headers": {},
                        "http_status_counts": {}, "result_status": "NOT_REPORTED",
                        "skipped_reason": "NO_PER_RUN_RECEIPT"})
    return {"known_requests_lower_bound": known,
            "total_status": "PARTIAL_TOTAL" if unknown else "REPORTED_TOTAL",
            "not_reported_or_not_separately_counted": unknown,
            "sources": sources,
            "counting_note": "Shared news transport is counted once. Provider attempts within it are a breakdown and excluded from the sum. Missing source receipts keep the total incomplete."}


def _timing_lists(output: Path, health: dict[str, Any]):
    phases = health.get("phase_timings") if isinstance(health.get("phase_timings"), list) else []
    stage_report = _json(output / "stage_timings.json")
    inner = stage_report.get("stages") if isinstance(stage_report.get("stages"), list) else []
    stage_values = [item for item in [*inner, *phases]
                    if isinstance(item, dict) and isinstance(item.get("duration_seconds"), (int, float))]
    # Keep the outer collector total out when its internal stages are present.
    if inner:
        stage_values = [item for item in stage_values if item.get("stage") != "collector"]
    slow = sorted(stage_values, key=lambda x: x["duration_seconds"], reverse=True)[:5]
    return {"slowest_stages": [{"stage": item.get("stage"),
                                 "seconds": round(float(item["duration_seconds"]), 3),
                                 "status": item.get("status", "UNKNOWN")}
                                for item in slow],
            "collector_stages": inner,
            "top_level_phases": phases,
            "provider_timings": "NOT_REPORTED"}


def _cache_counts(rows):
    if not rows:
        return {"status": "UNKNOWN_NO_SAVED_ROWS", "fields": {}}
    fields = [key for key in rows[0] if "cache status" in key.lower()]
    result = {}
    for field in fields:
        values = [str(row.get(field, "")).strip() for row in rows if _present(row.get(field))]
        result[field] = {"statuses": _status_counts(values),
                         "rows_marked_cached_or_reused": sum(1 for value in values
                            if value.lower() in {"cached", "reused", "cache_hit", "hit", "dated_cache_retained"})}
    return {"status": "ROW_STATUS_INDICATORS_ONLY", "fields": result,
            "note": "Counts use saved field status labels; they do not count every internal cache lookup."}


def _feature_delivery(output, rows):
    """Describe actual delivered outputs, independently of planned feature status."""
    weekly = {}
    for week in range(1, 5):
        news = "News Title" if week == 1 else f"News {week}w"
        digest = f"Digest {week}w"
        delivered = [row for row in rows if _present(row.get(digest))]
        weekly[str(week)] = {
            "news_rows": sum(_present(row.get(news)) for row in rows),
            "digest_rows": len(delivered),
            "digest_providers": _status_counts([row.get(digest + " Provider") or "UNREPORTED" for row in delivered]),
            "digest_statuses": _status_counts([row.get(digest + " AI Status") or "UNREPORTED" for row in rows]),
            "rows": len(rows),
        }
    artifacts = {f"market_report_{period}.md": (output / f"market_report_{period}.md").is_file()
                 for period in ("daily", "weekly", "monthly")}
    primary = _csv(output / "finviz.csv")
    columns = list(primary[0]) if primary else []
    counts = {field: sum(_present(row.get(field)) for row in primary) for field in columns}
    return {"weekly_news_and_digests": weekly, "market_reports": artifacts,
            "digest_dispatch_receipt": "production_digest_receipt.json"
                if (output / "production_digest_receipt.json").is_file() else None,
            "missing_market_reports": [name for name, present in artifacts.items() if not present],
            "primary_display": {"rows": len(primary), "columns": len(columns),
                "populated_cells": sum(counts.values()), "possible_cells": len(primary) * len(columns),
                "field_counts": counts},
            "interpretation": "Output presence and nonblank counts establish delivery, not factual accuracy or complete source coverage."}


def build_run_summary(output_directory, health: dict[str, Any] | None = None):
    """Summarize only already-saved reports. Makes no network or model calls."""
    output = Path(output_directory)
    health = health if isinstance(health, dict) else _json(output / "health.json")
    final_path = next((output / name for name in
                       ("extended.csv", "screener.csv", "partial_screener.csv", "source_checkpoint.csv")
                       if (output / name).is_file()), None)
    final_rows = _csv(final_path) if final_path else []
    baseline_rows = _csv(output / "selected_basic.csv")
    final_by_ticker = _rows_by_ticker(final_rows)
    baseline_by_ticker = _rows_by_ticker(baseline_rows)
    fields = sorted(set().union(*(row.keys() for row in final_rows))) if final_rows else []
    fills = _fill_receipts(output)
    field_counts = {}
    for field in fields:
        populated = sum(1 for row in final_rows if _present(row.get(field)))
        added = sum(1 for ticker, row in final_by_ticker.items()
                    if not _present(baseline_by_ticker.get(ticker, {}).get(field))
                    and _present(row.get(field)))
        field_counts[field] = {"populated": populated, "missing": max(0, len(final_by_ticker) - populated),
                               "newly_populated_since_basic_snapshot": added,
                               "accepted_new_fills_in_provider_receipts": fills.get(field)}
    if "Revenue Surprise" not in field_counts and "Revenue Surprise %" in field_counts:
        field_counts["Revenue Surprise"] = dict(field_counts["Revenue Surprise %"])
    key_gaps = []
    total = len(final_by_ticker)
    for field in KEY_FIELDS:
        if field in field_counts:
            key_gaps.append({"field": field, "filled": field_counts[field]["populated"],
                             "missing": field_counts[field]["missing"], "rows": total})
    key_gaps.sort(key=lambda item: (item["filled"], item["field"]))
    usage = _provider_usage(output, health)
    provider_times = []
    for item in usage.get("sources", []):
        seconds = item.get("duration_seconds", item.get("runtime_seconds", item.get("elapsed_seconds")))
        if isinstance(seconds, (int, float)):
            provider_times.append({"provider": item.get("provider"), "source": item.get("source"),
                                   "seconds": round(float(seconds), 3)})
    provider_times.sort(key=lambda x: x["seconds"], reverse=True)
    timings = _timing_lists(output, health)
    return {
        "schema_version": 1,
        "run_id": health.get("run_id"),
        "session": health.get("session"),
        "cutoff": health.get("cutoff"),
        "report_created_utc": datetime.now(timezone.utc).isoformat(),
        "run_status": health.get("status", "UNKNOWN"),
        "collection_runtime_seconds": health.get("runtime_seconds"),
        "rows_retained": total,
        "selected_rows": health.get("selected_rows"),
        "basic_rows_saved": health.get("saved_basic_rows", health.get("discovered_rows")),
        "collection_complete": health.get("collector_completed"),
        "source_cache": health.get("source_cache", {"mode": "NOT_RECORDED"}),
        "field_counts": field_counts,
        "feature_delivery": _feature_delivery(output, final_rows),
        "key_gaps": key_gaps,
        "provider_usage": usage,
        "cache_usage": _cache_counts(final_rows),
        **timings,
        "slowest_providers": provider_times[:5],
        "provider_timings": "RECORDED" if provider_times else "NOT_REPORTED",
        "interpretation": {
            "newly_populated_since_basic_snapshot": "Can include a saved cache value; it is not proof of a new API response.",
            "accepted_new_fills_in_provider_receipts": "Counted only when a saved provider receipt names the ticker, field and accepted value. Missing means not reported, not zero.",
            "source_dates": "This report does not change source dates. Missing source dates remain unknown.",
        },
    }


def save_run_summary(output_directory, health=None):
    """Best effort reporting must never prevent saving the actual source CSV."""
    output = Path(output_directory)
    try:
        report = build_run_summary(output, health)
    except Exception as exc:
        report = {'schema_version': 1, 'status': 'REPORT_FAILED',
                  'error_type': type(exc).__name__}
    try:
        temporary = output / 'run_summary.json.tmp'
        temporary.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
        temporary.replace(output / 'run_summary.json')
    except (OSError, ValueError, TypeError):
        pass
    return report
