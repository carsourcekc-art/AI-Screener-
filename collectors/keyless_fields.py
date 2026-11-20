"""Daily keyless news enrichment without changing the frozen selection rules."""
from datetime import datetime, timedelta, timezone
import os
import json
from pathlib import Path
import tempfile
import time
from urllib.parse import urlparse

from .news_ledger import RollingNewsSources
from screener.source_runtime import BoundedHttpClient
from screener.news_history import (NEWS_BUCKETS, bucket_fields, calendar_age,
                                   eligible_stories, ensure_news_columns, publication_value,
                                   publication_eligible, unresolved_candidates)


def checkpoint(path, record):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8",
                                         delete=False, prefix=".progress-") as stream:
            temporary = Path(stream.name)
            json.dump(record, stream, allow_nan=False, indent=2)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _text(value):
    if value is None or str(value).strip().lower() in {"", "nan", "none", "<na>"}:
        return ""
    return str(value).strip()


def merge_verified_news_fields(existing, observed, cutoff, keyword_groups):
    """Merge original-date-verified public stories with already collected headlines.

    Existing flags may describe more than three observed headlines; retain true
    alerts rather than silently clear them when limiting visible story slots.
    Neither a limited feed nor a failed issuer lookup proves absence of news.
    """
    cutoff = cutoff.astimezone(timezone.utc)
    stories = []
    slots = [("News Title" + suffix, "News URL" + suffix, "News Published At" + suffix,
              "News Summary" + suffix, "News Source" + suffix, "News Provenance" + suffix)
             for suffix in ("", " 2", " 3")]
    slots += [(bucket["title"], bucket["url"], bucket["published"], bucket["summary"],
               bucket["source"], bucket["provenance"]) for bucket in NEWS_BUCKETS[1:]]
    had_valid_existing = False
    for title_column, url_column, stamp_column, summary_column, source_column, provenance_column in slots:
        stamp = existing.get(stamp_column)
        title, url = _text(existing.get(title_column)), _text(existing.get(url_column))
        age = calendar_age(stamp, cutoff)
        if title:
            source_status = existing.get(next((bucket["status"] for bucket in NEWS_BUCKETS if bucket["title"] == title_column), ""))
            stories.append({"publication_verified": source_status == "VERIFIED_OBSERVED_HEADLINE",
                            "title": title, "url": url, "published_at": stamp,
                            "summary": existing.get(summary_column), "source": existing.get(source_column),
                            "provenance": existing.get(provenance_column)})
            had_valid_existing |= bool(publication_eligible(stamp, cutoff) and age <= 7
                                       and urlparse(url).scheme in {"https", "http"} and urlparse(url).hostname)
    stories.extend(item for item in observed.items if item.get("publication_verified") is True or
                   item.get("provenance") in {"api_supplied_publisher_not_checked", "source_supplied_not_publisher_checked"})
    from .news_sources import direct_issuer_title
    company = existing.get("Company")
    if isinstance(company, str) and company.strip() and company.lower() != "nan":
        ticker = str(existing.get("Ticker") or existing.get("Yahoo Ticker") or "")
        stories = [item for item in stories if direct_issuer_title(
            (item.get("content") or item).get("title", ""), ticker, company)]
    history = eligible_stories(stories, cutoff, require_verified=False)
    current = [row for row in history if row["age"] <= 7]
    distinct = [(publication_value(row["published_at"]), row["title"], row["url"]) for row in current]
    output = {"News Keyless Status": observed.status,
              "News Coverage Scope": getattr(observed, "coverage_scope", "observed_sources_only"),
              "News Keyless Pending": observed.pending,
              "News Publication Cutoff UTC": cutoff.isoformat(),
              "News Enriched At UTC": datetime.now(timezone.utc).isoformat()}
    unresolved = unresolved_candidates(stories, cutoff, existing.get("News Unresolved Candidates"))
    unresolved_pending = sum(item.get("reason") in {"unknown_publication", "date_only_after_cutoff"}
                             for item in unresolved)
    if unresolved:
        output["News Unresolved Candidates"] = json.dumps(unresolved, ensure_ascii=False)
    if unresolved_pending:
        output["News Keyless Pending"] = observed.pending + unresolved_pending
        output["News Keyless Status"] = "partial"
    output.update(bucket_fields(stories, cutoff,
                  empty_status="OBSERVED_SOURCES_NO_MATCH" if observed.successes and not unresolved_pending
                               else "NEWS_SOURCE_UNVERIFIED", require_verified=False))
    for slot in range(1, 4):
        suffix = "" if slot == 1 else f" {slot}"
        story = current[slot-1] if len(current) >= slot else None
        output["News Title"+suffix] = story["title"] if story else None
        output["News URL"+suffix] = story["url"] if story else None
        output["News Published At"+suffix] = story["published_at"] if story else None
        output["News Summary"+suffix] = story.get("summary", "") if story else None
        output["News Source"+suffix] = story.get("source", "") if story else None
        output["News Provenance"+suffix] = story.get("provenance", "") if story else None
    methods = [_text(existing.get("News Source Method"))]
    methods += list(observed.successes) + ["FAILED:"+m for m in observed.failures]
    output["News Source Method"] = ", ".join(dict.fromkeys(m for m in methods if m and m != "None")) or "None"
    if distinct:
        output["News Status"] = "EXISTING_SOURCE_PARTIAL" if observed.failures or observed.status != "checked" else "EXISTING_SOURCE"
        def retained_count(column, minimum):
            try:
                old = float(existing.get(column))
                import math
                if had_valid_existing and math.isfinite(old) and old >= minimum:
                    return int(old)
            except (TypeError, ValueError):
                pass
            return minimum
        output["News Count Lookback"] = retained_count("News Count Lookback", len(distinct))
        output["News Count 24H"] = retained_count("News Count 24H", sum(isinstance(stamp, datetime) and stamp >= cutoff-timedelta(hours=24) for stamp, _, _ in distinct))
        output["News Count Basis"] = "Minimum distinct observed articles; retained larger existing-source count"
        from zoneinfo import ZoneInfo
        output["News Time"] = (distinct[0][0].astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d %I:%M %p ET")
                               if isinstance(distinct[0][0], datetime) else distinct[0][0].isoformat())
    else:
        # Do not turn an observed-window check into a universe-wide checked zero.
        output["News Status"] = ("NEWS_SOURCE_UNVERIFIED" if unresolved_pending else
                                 "NEWS_SOURCE_PARTIAL_NO_MATCH" if observed.successes else
                                 "NEWS_SOURCE_FAILED" if observed.failures else "NEWS_SOURCE_UNVERIFIED")
        output["News Count Lookback"] = None
        output["News Count 24H"] = None
        output["News Time"] = None
        output["News Count Basis"] = "Unavailable; observed-source window is not complete news coverage"
    combined = " | ".join(title for _, title, _ in distinct).lower()
    labels = []
    for column, (words, label) in keyword_groups.items():
        old = existing.get(column)
        previous_true = had_valid_existing and (old is True or str(old).lower() == "true")
        active = previous_true or any(word.lower() in combined for word in words)
        output[column] = active
        if active:
            labels.append(label)
    output["Catalyst Flags"] = ", ".join(labels)
    return output


def enrich_keyless_news(frame, *, cache_dir, cutoff, keyword_groups,
                        stage_seconds=480, max_elapsed_seconds=420,
                        request_limit=1200, source=None, client=None, progress=print,
                        min_interval_seconds=.2, provider_request_caps=None,
                        include_all_rows=False, on_checkpoint=None):
    """Visit a bounded candidate slice; save a fair cursor for the next run."""
    result = ensure_news_columns(frame)
    started = time.monotonic()
    mask = result["Current Filter Match"].fillna(False).astype(bool) if "Current Filter Match" in result and not include_all_rows else result.index.to_series().map(lambda _: True)
    indices = result.index[mask].tolist()
    cache_dir = Path(cache_dir)
    cursor_path = cache_dir / "news_candidate_cursor.json"
    try:
        cursor = int(json.loads(cursor_path.read_text()).get("cursor", 0)) % max(1, len(indices))
    except (OSError, ValueError, TypeError):
        cursor = 0
    indices = indices[cursor:] + indices[:cursor]
    # Keep each HTTP layer inside the soft news budget. The stage alarm remains
    # a last resort; this reserve lets the collector checkpoint and return first.
    soft_budget = min(float(stage_seconds), float(max_elapsed_seconds))
    remaining_budget = max(0.0, soft_budget - (time.monotonic() - started))
    client = client or BoundedHttpClient(request_limit=request_limit, deadline_seconds=remaining_budget,
                                        min_interval_seconds=min_interval_seconds, max_body_bytes=2_000_000)
    discovery = None
    provider = None
    if source is None and os.environ.get('SCREENER_KEYED_NEWS', '0') == '1':
        from .news_provider_discovery import KeyedNewsDiscovery
        candidates = [{'Ticker': _text(result.loc[i].get('Yahoo Ticker')) or _text(result.loc[i].get('Ticker')),
                       'Company': _text(result.loc[i].get('Company'))} for i in indices]
        def save_discovery(report, partial):
            checkpoint(cache_dir / 'keyed_news_discovery_report.json', report)
            checkpoint(cache_dir / 'keyed_news_discovery_partial.json', partial)
        provider = KeyedNewsDiscovery(candidates, cutoff, client,
                                      progress=progress, checkpoint=save_discovery,
                                      request_caps=provider_request_caps,
                                      budget_path=os.environ.get('SCREENER_PROVIDER_USAGE_PATH',
                                                                 'state/news_api_usage.json'))
        def discovery():
            discovered = provider.load()
            checkpoint(cache_dir / 'keyed_news_discovery_report.json', provider.report)
            return discovered
    source = source or RollingNewsSources(cache_dir=cache_dir, cutoff=cutoff,
                    getter=lambda url, **kw: client.get(url, allow_redirects=True, **kw),
                    request_budget=request_limit,
                    deadline=max(0.0, soft_budget - (time.monotonic() - started)),
                    discovery=discovery)
    total, checked, with_news, limited = len(indices), 0, 0, 0
    last_log = 0.
    for position, index in enumerate(indices):
        if time.monotonic() - started >= max_elapsed_seconds:
            pending_indices = indices[position:]
            for pending_index in pending_indices:
                for column, value in (("News Keyless Status", "pending_next_pass"),
                                      ("News Coverage Scope", "not_checked_this_pass"),
                                      ("News Keyless Pending", True)):
                    if column not in result:
                        result[column] = None
                    if result[column].dtype.kind not in {"O", "U", "S"}:
                        result[column] = result[column].astype(object)
                    result.at[pending_index, column] = value
            record = {"stage": "keyless_news", "status": "PARTIAL",
                      "visited": checked, "total": total, "pending": len(pending_indices),
                      "companies_with_headlines": with_news, "limited_or_failed": limited,
                      "snapshot_cutoff": cutoff.isoformat(), "http": client.report()}
            checkpoint(cache_dir / "news_stage_progress.json", record)
            if progress:
                progress(f"News: {checked}/{total} visited; {with_news} with headlines; "
                         f"{limited} limited/failed; {len(pending_indices)} pending next pass", flush=True)
            if on_checkpoint:
                on_checkpoint(result)
            break
        row = result.loc[index].to_dict()
        symbol, company = _text(row.get("Yahoo Ticker") or row.get("Ticker")), _text(row.get("Company"))
        website = _text(row.get("Company Website")) or _text(row.get("Company Website Enriched"))
        before = client.report()["requests"]
        try:
            observed = source.items_for(symbol, company, website)
        except Exception:
            from .news_ledger import RollingFeedResult
            observed = RollingFeedResult(failures=("Keyless source processing",), status="failed", pending=1)
        fields = merge_verified_news_fields(row, observed, cutoff, keyword_groups)
        if provider is not None and isinstance(source, RollingNewsSources):
            # Cheap feeds/IR and previously verified cached stories get first use.
            # Each fallback query covers all missing weekly buckets for one issuer.
            for route in ('parallel', 'tavily', 'linkup'):
                if all(_text(fields.get(b['title'])) for b in NEWS_BUCKETS):
                    break
                if time.monotonic() - started + 20 >= max_elapsed_seconds:
                    break
                candidates = provider.search(route, {'Ticker': symbol, 'Company': company})
                if candidates:
                    source.add_candidates(candidates, symbol, company,
                                          api_records=provider.partial['api_records'])
                    observed = source.items_for(symbol, company)
                    fields = merge_verified_news_fields(row, observed, cutoff, keyword_groups)
        for column, value in fields.items():
            if column not in result:
                result[column] = None
            if isinstance(value, str) and result[column].dtype.kind not in {"O", "U", "S"}:
                result[column] = result[column].astype(object)
            result.at[index, column] = value
        checked += 1
        if on_checkpoint and checked % 10 == 0:
            on_checkpoint(result)
        with_news += bool(fields.get("News Title"))
        limited += observed.status in {"partial", "not_checked", "failed", "error"}
        # Only actual work advances the next-run start; exhausted tail visits
        # must not reset the cursor and starve the same later issuers tomorrow.
        if client.report()["requests"] > before and total:
            original_order = frame.index[mask].tolist()
            checkpoint(cursor_path, {"cursor": (original_order.index(index)+1) % total})
        record = {"stage": "keyless_news", "visited": checked, "total": total,
                  "companies_with_headlines": with_news, "limited_or_failed": limited,
                  "snapshot_cutoff": cutoff.isoformat(), "http": client.report()}
        checkpoint(cache_dir / "news_stage_progress.json", record)
        # Machine heartbeat preserves watchdog health; coordinators must not
        # reread these logs or relay every heartbeat to the user.
        if checked == total or time.monotonic()-last_log >= 30:
            if progress:
                progress(f"News: {checked}/{total} visited; {with_news} with headlines; {limited} limited/failed", flush=True)
            last_log = time.monotonic()
    if on_checkpoint:
        on_checkpoint(result)
    pending = total - checked
    report = {"status": "PARTIAL" if pending else "COMPLETE",
                    "visited": checked, "total": total, "pending": pending,
                    "companies_with_headlines": with_news,
                    "limited_or_failed": limited, "http": client.report(),
                    "http_scope": "shared news APIs, feeds and publisher pages"}
    checkpoint(cache_dir / 'keyless_news_report.json', report)
    return result, report

