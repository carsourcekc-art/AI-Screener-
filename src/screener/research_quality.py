"""Measure saved research receipts without treating a successful call as coverage.

This module performs no searches. It preserves historical claims and reports
which actual receipts support the new version-two coverage policy.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import date
from urllib.parse import urlsplit

from .chatgpt_supplement import timestamp, NEWS_FIELDS
from .news_history import bucket_for_publication

STATUSES = {"success", "restricted", "quota", "authentication", "error", "no_data", "outside_window"}
COMPLETED = {"success", "no_data", "outside_window"}
ACTIONS = {"search", "open", "plugin"}
ROUTES = {"broad_web", "secondary_web", "issuer", "sec", "wire",
          "original_reporting", "plugin"}


def source_domain(url):
    """Return the observed URL's hostname, not its path or query string."""
    if not isinstance(url, str):
        return None
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return None
    if parts.scheme.lower() not in {"http", "https"} or not host or parts.username or parts.password:
        return None
    return host[4:] if host.startswith("www.") else host


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _covers_field(check, field):
    """One actual company search may explicitly cover several news periods."""
    return check.get("field") == field or field in check.get("fields", [])


def _candidate_for_field(finding, field, log):
    if finding.get("eligibility") != "in_window":
        return False
    if log.get("news_contract_version") != 2:
        return True
    if not log.get("cutoff"):
        # Missing scope cannot prove that a potentially relevant lead is outside
        # this field. Retain the pending lead conservatively.
        return True
    original = (finding.get("published_date") if finding.get("publication_precision") == "date"
                else finding.get("published_at"))
    return bucket_for_publication(original, log["cutoff"]) == field


def _findings(check, errors):
    findings = check.get("findings", [])
    if not isinstance(findings, list):
        errors.append("findings must be a list")
        return []
    result = []
    for finding in findings:
        if not isinstance(finding, dict):
            errors.append("finding must be an object")
            continue
        value = deepcopy(finding)
        precision = value.get("publication_precision", "unknown")
        eligibility = value.get("eligibility", "unresolved")
        try:
            if value.get("url") and not source_domain(value["url"]):
                raise ValueError("finding needs an HTTP(S) URL")
            if precision == "date":
                date.fromisoformat(value["published_date"])
            elif precision == "timestamp":
                timestamp(value["published_at"])
            elif precision != "unknown":
                raise ValueError("unknown publication precision")
            if eligibility not in {"in_window", "outside_window", "unresolved"}:
                raise ValueError("unknown publication eligibility")
            if eligibility != "unresolved" and precision == "unknown":
                raise ValueError("date eligibility needs a dated finding")
            if not _text(value.get("note")):
                raise ValueError("finding needs an observed explanation")
        except (ValueError, TypeError, KeyError) as exc:
            errors.append("invalid finding: " + str(exc))
            continue
        result.append(value)
    return result


def normalize_checks(log):
    """Keep invalid entries and actual errors visible; never repair missing proof."""
    raw = log.get("source_checks", [])
    if not isinstance(raw, list):
        return [], [{"index": None, "check": deepcopy(raw),
                     "validation_errors": ["source_checks must be a list"]}]
    ids = Counter(check.get("check_id") for check in raw
                  if isinstance(check, dict) and isinstance(check.get("check_id"), str))
    valid, invalid = [], []
    for index, check in enumerate(raw):
        errors = []
        if not isinstance(check, dict):
            invalid.append({"index": index, "check": deepcopy(check),
                            "validation_errors": ["check must be an object"]})
            continue
        original = deepcopy(check)
        check = deepcopy(check)
        for name in ("check_id", "tool_name", "receipt_ref"):
            if not _text(check.get(name)):
                errors.append(name + " is required")
        if not isinstance(check.get("check_id"), str) or ids.get(check["check_id"], 0) != 1:
            errors.append("check_id must be unique")
        if not isinstance(check.get("action"), str) or check["action"] not in ACTIONS:
            errors.append("unsupported action")
        if not isinstance(check.get("route"), str) or check["route"] not in ROUTES:
            errors.append("unsupported route")
        if not isinstance(check.get("status"), str) or check["status"] not in STATUSES:
            errors.append("unsupported status")
        try:
            if check.get("checked_at_utc") is not None:
                timestamp(check["checked_at_utc"])
            elif (check.get("observation_time_status") == "unknown_actual_call_time"
                  and check.get("clock_semantics") == "worker_review_time_not_fetch_time"):
                # A genuine saved receipt is useful even when its fetch clock was
                # not retained. Do not turn a later review clock into fetch time.
                timestamp(check.get("recorded_at_utc"))
            else:
                raise ValueError("missing actual time or explicit clock uncertainty")
        except (ValueError, TypeError):
            errors.append("actual timezone observation time or explicit uncertainty is required")
        if check.get("action") == "search" and not _text(check.get("query")):
            errors.append("search query is required")
        domain = source_domain(check.get("url"))
        if check.get("action") == "open" and not domain:
            errors.append("opened HTTP(S) URL is required")
        if check.get("url") and not domain:
            errors.append("invalid source URL")
        check["findings"] = _findings(check, errors)
        if "fields" in check:
            fields = check["fields"]
            if (not isinstance(fields, list) or not fields
                    or not all(isinstance(field, str) and field in NEWS_FIELDS for field in fields)
                    or len(set(fields)) != len(fields) or check.get("field") not in fields):
                errors.append("fields must explicitly list unique news periods including field")
        if errors:
            invalid.append({"index": index, "check": original,
                            "validation_errors": errors})
        else:
            check["domain"] = domain
            valid.append(check)
    return valid, invalid


def assess_research_quality(log, required_policy_version=None):
    """Return additional pending fields only for an explicit version-two policy."""
    policy = log.get("coverage_policy")
    if policy is not None and (not isinstance(policy, dict)
                               or type(policy.get("version")) is not int
                               or policy["version"] not in {1, 2}):
        raise ValueError("Unsupported research coverage policy")
    if required_policy_version is not None and (type(required_policy_version) is not int
                                                or required_policy_version not in {1, 2}):
        raise ValueError("Unsupported required research coverage policy")
    version = max(policy["version"] if policy else 1, required_policy_version or 1)
    strict = version == 2
    valid, invalid = normalize_checks(log)
    by_id = {check["check_id"]: check for check in valid}
    pending, warnings = [], []
    if not strict:
        warnings.append("Legacy outcomes are recorded claims; source receipts do not certify search depth.")
    elif required_policy_version == 2 and (not policy or policy["version"] != 2):
        warnings.append("Required version-two coverage enforced despite missing or legacy log policy.")
    if invalid:
        warnings.append(str(len(invalid)) + " source receipt(s) malformed; retained but excluded from measured coverage.")
    unknown_times = sum(check.get("observation_time_status") == "unknown_actual_call_time"
                        for check in valid)
    if unknown_times:
        warnings.append(str(unknown_times) + " genuine receipt(s) lack a retained fetch time; review times are not fetch times.")
    if strict:
        for attempt in log.get("attempts", []):
            field = attempt.get("field")
            if field not in NEWS_FIELDS:
                continue
            outcome = attempt.get("outcome")
            # Actual reviewed imports remain authoritative for verified values.
            if outcome == "verified":
                continue
            refs = attempt.get("source_check_ids", [])
            reasons = []
            if not isinstance(refs, list) or not all(_text(ref) for ref in refs):
                refs = []
                reasons.append("source_check_ids must reference actual receipts")
            checks = [by_id[ref] for ref in dict.fromkeys(refs) if ref in by_id
                      and by_id[ref].get("ticker") == attempt.get("ticker")
                      and _covers_field(by_id[ref], field)]
            if outcome in {"unsupported_definition", "not_applicable"}:
                reasons.append("financial applicability cannot replace news research")
            elif outcome == "source_error":
                if not (attempt.get("retry_after_repair_completed") is True
                        and any(check.get("phase") == "retry_after_repair" for check in checks)):
                    reasons.append("source failure needs a genuine bounded repair retry receipt")
            elif outcome == "checked_no_relevant_result":
                broad = [check for check in checks if check["action"] == "search"
                         and check["route"] == "broad_web"
                         and check.get("individual") is True and check["status"] in COMPLETED]
                secondary = [check for check in checks if check["route"] != "broad_web"
                             and check["status"] in COMPLETED
                             and (check["action"] != "search" or check.get("individual") is True)]
                opened = [check for check in checks if check["action"] == "open"
                          and check["status"] in COMPLETED and any(
                              finding.get("eligibility") in {"in_window", "outside_window"}
                              for finding in check["findings"])]
                if not broad:
                    reasons.append("individual broad discovery receipt missing")
                if not secondary:
                    reasons.append("second distinct source route missing")
                if not opened:
                    reasons.append("opened source with publication-date findings missing")
                if any(_candidate_for_field(finding, field, log)
                       and finding.get("relevance") != "irrelevant"
                       for check in checks for finding in check["findings"]):
                    reasons.append("in-window candidate still requires resolution")
            if reasons:
                pending.append({"ticker": attempt.get("ticker"), "field": field,
                                "reasons": reasons})
    return {"policy_version": version,
            "strict": strict, "pending_fields": pending,
            "warnings": warnings, "checks": valid, "invalid_checks": invalid}


def source_controls(checks):
    """Stop an exhausted/restricted source for this run, not all other sources."""
    result = {}
    blocked_urls = {}
    for check in checks:
        if check.get("http_status") == 403 and check.get("domain") and check.get("url"):
            blocked_urls.setdefault(check["domain"], set()).add(check["url"])
    for check in checks:
        code = check.get("http_status") if type(check.get("http_status")) is int else None
        if (check["status"] not in {"restricted", "quota", "authentication"}
                and code not in {401, 403, 429}):
            continue
        if check["action"] == "plugin" or not check.get("domain"):
            scope, source = "tool", check["tool_name"]
        elif (code == 429 or check["status"] in {"quota", "authentication"}
              or check.get("restriction_scope") == "provider"
              or len(blocked_urls.get(check["domain"], ())) >= 2):
            scope, source = "domain", check["domain"]
        else:
            # One forbidden document is not proof the issuer/SEC host is down.
            scope, source = "url", check["url"]
        item = result.setdefault((scope, source), {"scope": scope, "source": source,
                                                  "stop_for_run": True, "check_ids": [],
                                                  "reasons": [], "next_action":
                                                  "Use an eligible alternative source; retry only after a relevant repair or reset."})
        item["check_ids"].append(check["check_id"])
        reason = "HTTP " + str(code) if code else check["status"]
        if reason not in item["reasons"]:
            item["reasons"].append(reason)
    return [result[key] for key in sorted(result)]


def plugin_tested(log, quality=None):
    """A real restricted/error response tests a plugin; useful data is separate."""
    quality = quality if quality is not None else assess_research_quality(log)
    if quality["strict"]:
        return any(check["action"] == "plugin" for check in quality["checks"])
    return any(isinstance(check, dict) and type(check.get("calls")) is int
               and check["calls"] > 0 for check in log.get("plugin_checks", []))


def source_health(log, accepted=(), evidence_items=(), *, required_policy_version=None):
    """Measure calls and useful imports separately, retaining source restrictions."""
    quality = assess_research_quality(log, required_policy_version)
    checks = quality["checks"]
    accepted_by_pair = {(item.get("ticker"), item.get("field")): item for item in accepted}
    by_evidence = {item.get("evidence_id", item.get("url")): item
                   for item in evidence_items if isinstance(item, dict)
                   and isinstance(item.get("evidence_id", item.get("url")), str)}
    linked = {check["check_id"]: set() for check in checks}
    valid_by_id = {check["check_id"]: check for check in checks}
    by_domain = {}
    for pair, item in accepted_by_pair.items():
        domain = source_domain(item.get("source"))
        if domain:
            by_domain.setdefault(domain, {"checks": 0, "statuses": Counter(),
                                          "accepted_field_additions": 0})["accepted_field_additions"] += 1
        evidence = by_evidence.get(item.get("evidence_id"), {})
        refs = evidence.get("source_check_ids", [])
        refs = refs if isinstance(refs, list) else []
        for ref in refs:
            if not isinstance(ref, str):
                continue
            check = valid_by_id.get(ref)
            if (check and check["status"] in COMPLETED and check.get("ticker") == pair[0]
                    and _covers_field(check, pair[1])):
                linked[ref].add(pair)
    tools = {}
    for check in checks:
        name = check["tool_name"].strip()
        tool = tools.setdefault(name, {"checks": 0, "actions": Counter(),
                                      "statuses": Counter(), "transport_completed": 0,
                                      "linked_accepted_fields": set()})
        tool["checks"] += 1
        tool["actions"][check["action"]] += 1
        tool["statuses"][check["status"]] += 1
        tool["transport_completed"] += check["status"] in COMPLETED
        tool["linked_accepted_fields"].update(linked[check["check_id"]])
        if check["domain"]:
            domain = by_domain.setdefault(check["domain"], {"checks": 0, "statuses": Counter(),
                                                          "accepted_field_additions": 0})
            domain["checks"] += 1
            domain["statuses"][check["status"]] += 1
    legacy = deepcopy(log.get("plugin_checks", []))
    legacy = legacy if isinstance(legacy, list) else [legacy]
    return {"version": 1, "coverage_policy_version": quality["policy_version"],
            "measured_source_checks": len(checks), "malformed_source_checks": len(quality["invalid_checks"]),
            "actual_plugin_checks": sum(check["action"] == "plugin" for check in checks),
            "actions": dict(Counter(check["action"] for check in checks)),
            "statuses": dict(Counter(check["status"] for check in checks)),
            "accepted_field_additions": len(accepted_by_pair),
            "accepted_news_additions": sum(pair[1] in NEWS_FIELDS for pair in accepted_by_pair),
            "accepted_news_by_period": dict(Counter(pair[1] for pair in accepted_by_pair if pair[1] in NEWS_FIELDS)),
            "quality_pending_fields": quality["pending_fields"],
            "tools": {name: dict(value, actions=dict(value["actions"]), statuses=dict(value["statuses"]),
                                 linked_accepted_fields=len(value["linked_accepted_fields"]))
                      for name, value in sorted(tools.items())},
            "domains": {name: dict(value, statuses=dict(value["statuses"]))
                        for name, value in sorted(by_domain.items())},
            "source_checks": checks, "invalid_checks": quality["invalid_checks"],
            "source_controls": source_controls(checks),
            "legacy_plugin_claims": {"verified_from_receipts": False,
                                     "recorded_calls": sum(item.get("calls", 0) for item in legacy
                                                           if isinstance(item, dict) and type(item.get("calls")) is int
                                                           and item["calls"] >= 0),
                                     "checks": legacy},
            "warnings": quality["warnings"] + ([
                "Legacy plugin call totals are historical claims, excluded from measured source checks."
            ] if legacy else []),
            "measurement_note": "Transport completion does not imply useful news. Additions come only from the accepted importer report; tool attribution requires an explicit matching evidence receipt link. A receipt is a saved reference, not independent replay of the original tool call."}
