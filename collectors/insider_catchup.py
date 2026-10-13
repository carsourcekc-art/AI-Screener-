"""Resumable, fair SEC XML warm-up; never emits partial transaction totals.

One visit plans one issuer and warms at most one uncached document. A persistent
cursor gives the following run a different first issuer. All HTTP, including
continuation pages, shares one cap and absolute deadline. Validated XML is saved
before its manifest checkpoint. The caller separately reconciles amendments and
calculates aggregates only after the entire eligible history is available.
"""
from datetime import timedelta
import hashlib
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo
import tempfile
import time

from .insider_access import InsiderDocumentCache, InsiderDocumentError
from .insider_history import acceptance_timestamp, form4_history_candidates


MAX_MANIFEST_BYTES = 16 * 1024 * 1024


def _directory(cache_dir):
    return Path(cache_dir) / "insider_catchup_manifests"


def _path(cache_dir, cik):
    return _directory(cache_dir) / f"{int(cik):010d}.json"


def _read(path):
    try:
        if path.stat().st_size > MAX_MANIFEST_BYTES:
            return {}
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) and obj.get("schema_version") == 1 else {}
    except (OSError, ValueError):
        return {}


def _write(path, record):
    """Fail visibly on checkpoint loss: no silently promised durable progress."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(record, allow_nan=False, sort_keys=True)
    if len(payload.encode()) > MAX_MANIFEST_BYTES:
        raise ValueError("SEC catch-up manifest exceeds size limit")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8",
                                         delete=False, prefix=".checkpoint-") as stream:
            temporary = Path(stream.name)
            stream.write(payload)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def get_cached_submission(cache_dir, cik, snapshot_cutoff):
    """Same-snapshot index only; a new daily cutoff forces a fresh SEC index."""
    cutoff = acceptance_timestamp(snapshot_cutoff).isoformat()
    record = _read(_path(cache_dir, cik))
    if record.get("cik") != int(cik) or record.get("snapshot_cutoff") != cutoff:
        return None
    filings = record.get("filings")
    return {"filings": filings} if isinstance(filings, dict) else None


def get_cached_submission_page(cache_dir, cik, snapshot_cutoff, name):
    record = _read(_path(cache_dir, cik))
    if (record.get("cik") != int(cik)
            or record.get("snapshot_cutoff") != acceptance_timestamp(snapshot_cutoff).isoformat()):
        return None
    payload = record.get("pages", {}).get(name)
    return payload if isinstance(payload, dict) else None


class _BudgetHttp:
    def __init__(self, http, deadline, limit, monotonic):
        self.http, self.deadline, self.limit = http, deadline, limit
        self.monotonic, self.requests = monotonic, 0

    def get(self, url, *, timeout, **kwargs):
        if self.monotonic() >= self.deadline:
            raise TimeoutError("SEC catch-up time budget")
        if self.requests >= self.limit:
            raise TimeoutError("SEC catch-up request cap")
        self.requests += 1
        return self.http.get(url, timeout=min(timeout, self.deadline - self.monotonic()), **kwargs)


def run_insider_catchup(symbols, ticker_map, *, http, headers, snapshot_cutoff,
                       cache_dir, deadline, max_requests=100, lookback_days=180,
                       max_pages=2, max_filings=150, monotonic=time.monotonic,
                       progress=None):
    """Return progress evidence, warming the same raw cache used by the collector.

    ``symbols`` are the current final candidate symbols; ticker_map uses existing
    SEC CIK records. ``deadline`` is an absolute monotonic time. Pass the existing
    shared SecRequestClient with a bounded real transport; this wrapper supplies
    an additional per-stage request cap, never independent background workers.
    ``progress(record)`` optionally receives each durable issuer checkpoint.
    Completion here means verified raw documents, not resolved amendments or an
    independently verified ownership-percentage denominator.
    """
    cutoff = acceptance_timestamp(snapshot_cutoff)
    if isinstance(deadline, bool) or not isinstance(deadline, (int, float)) or not math.isfinite(deadline):
        raise ValueError("SEC catch-up deadline must be a finite monotonic time")
    if type(max_requests) is not int or max_requests < 0:
        raise ValueError("SEC catch-up request cap must be a nonnegative integer")
    if type(lookback_days) is not int or not 0 < lookback_days <= 210:
        raise ValueError("SEC catch-up lookback must be between one and 210 days")
    if monotonic() >= deadline:
        return {"requests": 0, "documents_saved": 0, "issuers": {}, "stop_reason": "time budget"}
    network = http.with_deadline(deadline, retain_late_response=True) if hasattr(http, "with_deadline") else http
    budget = _BudgetHttp(network, deadline, max_requests, monotonic)
    documents = InsiderDocumentCache(cache_dir, monotonic=monotonic)
    state_path = _directory(cache_dir) / "rotation.json"
    state = _read(state_path)
    issuers = []
    unavailable = {}
    seen = set()
    for symbol in dict.fromkeys(str(s).upper() for s in symbols):
        item = ticker_map.get(symbol) or ticker_map.get(symbol.replace("-", "."))
        try:
            cik = int(item["SEC CIK"])
            if not 0 < cik < 10**10:
                raise ValueError()
        except (KeyError, TypeError, ValueError):
            unavailable[symbol] = {"reason": "SEC ticker mapping unavailable", "complete": False}
            continue
        if cik not in seen:
            issuers.append((symbol, cik))
            seen.add(cik)
    if not issuers:
        return {"requests": 0, "documents_saved": 0, "issuers": unavailable, "stop_reason": "no mapped issuers"}
    try:
        cursor = int(state.get("cursor", 0)) % len(issuers)
    except (ValueError, TypeError):
        cursor = 0
    queue = issuers[cursor:] + issuers[:cursor]
    results = dict(unavailable)
    visited = 0
    stop = "completed available documents"
    # A document cap bounds rounds even if a mock transport does not consume time.
    while queue and monotonic() < deadline:
        next_queue = []
        for symbol, cik in queue:
            if monotonic() >= deadline or budget.requests >= max_requests:
                stop = "time budget" if monotonic() >= deadline else "request cap"
                break
            visited += 1
            original_position = issuers.index((symbol, cik))
            _write(state_path, {"schema_version": 1, "cursor": (original_position + 1) % len(issuers)})
            path = _path(cache_dir, cik)
            record = _read(path)
            if record.get("cik") != cik or record.get("snapshot_cutoff") != cutoff.isoformat():
                record = {"schema_version": 1, "symbol": symbol, "cik": cik,
                          "snapshot_cutoff": cutoff.isoformat(), "pages": {}, "documents": {}}
            try:
                if "filings" not in record:
                    response = budget.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json",
                                          headers=headers, timeout=8.0)
                    if not response.ok:
                        raise InsiderDocumentError("SEC submission index request failed")
                    payload = response.json()
                    if not isinstance(payload, dict) or not isinstance(payload.get("filings"), dict):
                        raise InsiderDocumentError("incomplete SEC submission index")
                    record["filings"] = payload["filings"]
                    _write(path, record)
                def load_page(name):
                    if name in record["pages"]:
                        return record["pages"][name]
                    response = budget.get(f"https://data.sec.gov/submissions/{name}",
                                          headers=headers, timeout=8.0)
                    if not response.ok:
                        raise InsiderDocumentError("SEC continuation index request failed")
                    payload = response.json()
                    record["pages"][name] = payload
                    _write(path, record)
                    return payload
                end = cutoff.astimezone(ZoneInfo("America/New_York")).date()
                plan = form4_history_candidates(record["filings"], end - timedelta(days=lookback_days),
                    end, cik, load_page, max_pages=max_pages, max_filings=max_filings,
                    allow_amendments=True, snapshot_cutoff=cutoff)
                record["index_reason"] = plan.reason
                record["candidates"] = [[filed.isoformat(), acc, doc, form]
                                         for filed, acc, doc, form in plan.candidates]
                record["index_complete"] = not bool(plan.reason)
                _write(path, record)
                if plan.reason:
                    raise InsiderDocumentError(plan.reason)
                pending = []
                available = 0
                for _, accession, doc, form in plan.candidates:
                    cached = documents.cached(cik, accession, doc, expected_form=form)
                    if cached is not None:
                        available += 1
                        record["documents"][accession] = {"verified": True, "sha256": hashlib.sha256(cached.text.encode()).hexdigest()}
                    else:
                        pending.append((accession, doc, form))
                        record["documents"][accession] = {"verified": False}
                if pending:
                    accession, doc, form = pending.pop(0)
                    fetched = documents.fetch(cik, accession, doc, http=budget, headers=headers,
                                              deadline=deadline, request_timeout=8.0, expected_form=form)
                    if documents.cached(cik, accession, doc, expected_form=form) is None:
                        raise InsiderDocumentError("SEC XML durable checkpoint unavailable")
                    available += 1
                    record["documents"][accession] = {"verified": True, "sha256": hashlib.sha256(fetched.text.encode()).hexdigest()}
                record["pending_accessions"] = [row[0] for row in pending]
                record["documents_complete"] = not pending
                record["reason"] = "" if not pending else "pending SEC ownership XML"
                _write(path, record)
                results[symbol] = {"required": len(plan.candidates), "available": available,
                    "complete": not pending, "reason": record["reason"],
                    "has_amendments": any(row[3] == "4/A" for row in plan.candidates)}
                if progress:
                    progress({"symbol": symbol, **results[symbol], "requests": budget.requests})
                if pending:
                    next_queue.append((symbol, cik))
            except Exception as exc:
                # Requests transport/JSON errors are issuer failures, not reasons
                # to abort every later issuer or silently emit checked zeros.
                record["documents_complete"] = False
                record["reason"] = str(exc) or type(exc).__name__
                try:
                    _write(path, record)
                except (OSError, ValueError):
                    record["reason"] = "SEC progress checkpoint failed"
                results[symbol] = {"complete": False, "reason": record["reason"]}
                if monotonic() >= deadline or budget.requests >= max_requests:
                    stop = "time budget" if monotonic() >= deadline else "request cap"
                    break
                # A failure does not become an immediate retry loop in this run.
        else:
            queue = next_queue
            continue
        break
    if monotonic() >= deadline:
        stop = "time budget"
    for symbol, _ in issuers:
        results.setdefault(symbol, {"complete": False, "reason": "not reached within SEC catch-up stage budget"})
    return {"requests": budget.requests, "documents_saved": documents.documents_saved,
            "cache_hits": documents.cache_hits, "checkpoint_write_errors": documents.write_errors,
            "issuer_visits": visited, "issuers": results, "stop_reason": stop}
