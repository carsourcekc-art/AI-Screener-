"""Offline acceptance of explicitly reviewed ChatGPT headline digests.

No model or source is called here. First build a template from the two staged
reviewed CSVs, then fill its ``digests`` entries with a concise factual digest
and bracketed evidence IDs, e.g. ``Contract announced [AAA-1].``. Set reviewed
true, reviewed_by to the actual reviewer and reviewed_at_utc to its real review
clock. Leave unsupported entries unreviewed or omit them. Keep every binding
and evidence field unchanged. Reviews attest headline support only; this route
never certifies that an article was retrieved or independently verified.

The factory returns the existing full_run.finalize three-argument callback.
All eligible missing digests are considered, including original source news;
its symbols argument is merely a compatibility hint, not an eligibility limit.
Only the primary recent headline slots are consumed. Historical buckets are
never silently included. Existing digests and all source fields are preserved.
"""
from __future__ import annotations

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from .chatgpt_supplement import timestamp
from .news_digest import _headline_records

FILES = ("extended_chatgpt_reviewed.csv", "screener_chatgpt_reviewed.csv")
DIGEST_FIELDS = ("Daily Digest", "Daily Digest AI Status", "Daily Digest Method",
                 "Daily Digest Provider", "News Evidence JSON")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def _blank(value):
    return value is None or not str(value).strip()


def news_signature(row: dict, cutoff: str) -> str:
    """Bind exact unnormalised source URLs, titles and publication precision.

    Equivalent to the original Gemini checkpoint signature for its existing
    fields, with per-slot date/precision also included for date-only evidence.
    The provider is deliberately not inferred from a checkpoint signature.
    """
    names = ["Ticker", "News Source Method", "News Publication Precision", "News Published Date"]
    for suffix in ("", " 2", " 3"):
        names.extend("News " + field + suffix for field in ("Title", "URL", "Published At"))
        if suffix:
            names.extend("News " + field + suffix for field in ("Published Date", "Publication Precision"))
    value = {"cutoff": cutoff, "evidence": {name: row.get(name, "") for name in names}}
    return _sha(json.dumps(value, sort_keys=True).encode())


def _rows(stage):
    parsed = {name: _read(Path(stage) / name) for name in FILES}
    symbols = [row.get("Ticker") for row in parsed[FILES[0]][1]]
    if not all(symbols) or len(set(symbols)) != len(symbols):
        raise ValueError("Source tickers must be unique and nonblank")
    if symbols != [row.get("Ticker") for row in parsed[FILES[1]][1]]:
        raise ValueError("Reviewed exports must have identical ticker order")
    return parsed


def _eligible(rows, cutoff, lookback_days):
    end = timestamp(cutoff)
    result = {}
    for row in rows:
        if (not _blank(row.get("Daily Digest"))
                and row.get("Daily Digest Method") != "headline_roundup_fallback"):
            continue
        evidence = _headline_records(row, row["Ticker"], end,
                                     lookback_days=lookback_days, strict_cutoff=True)
        if evidence:
            result[row["Ticker"]] = (row, evidence)
    return result


def _validate_hashes(hashes):
    if (not isinstance(hashes, dict) or set(hashes) != {"extended.csv", "screener.csv"}
            or any(not isinstance(v, str) or not re.fullmatch(r"[0-9a-f]{64}", v)
                   for v in hashes.values())):
        raise ValueError("Both exact baseline SHA256 hashes are required")


def build_reviewed_digest_template(stage, *, run_id, cutoff, baseline_hashes,
                                   lookback_days=7):
    """Return a reviewable artifact bound to exact pre-digest staged CSV bytes.

    Fill each entry's digest/reviewed/reviewed_by/reviewed_at_utc only. Evidence
    is headline_only even when upstream metadata asserts article verification.
    lookback_days defaults to the new seven-day recent-news contract; use four
    explicitly for an old saved four-day run. Never change a saved run's cutoff.
    """
    _validate_hashes(baseline_hashes)
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id is required")
    if type(lookback_days) is not int or lookback_days < 1:
        raise ValueError("lookback_days must be a positive integer")
    parsed = _rows(stage)
    candidates = _eligible(parsed[FILES[0]][1], cutoff, lookback_days)
    return {
        "version": 1, "provider": "chatgpt", "run_id": run_id, "cutoff": cutoff,
        "baseline_hashes": dict(baseline_hashes),
        "source_hashes": {name: _sha((Path(stage) / name).read_bytes()) for name in FILES},
        "lookback_days": lookback_days,
        "digests": [{"ticker": symbol, "signature": news_signature(row, cutoff),
                     "evidence_scope": "headline_only", "evidence": evidence,
                     "digest": "", "reviewed": False, "reviewed_by": "", "reviewed_at_utc": ""}
                    for symbol, (row, evidence) in candidates.items()],
    }


def _save_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def reviewed_digest_followup(artifact_path, *, run_id, baseline_hashes, lookback_days=7):
    """Return an offline finalize callback; rejects never discard valid peers.

    Global binding failures reject the whole artifact. Row failures reject that
    ticker only; *all* occurrences of a duplicate ticker are rejected. Accepted
    rows get explicit ChatGPT/headline_only metadata in both CSVs and a saved
    artifact and report sidecar. It never reads a Gemini checkpoint or calls an
    API. Review time may follow cutoff: publication time may not.
    """
    _validate_hashes(baseline_hashes)
    if type(lookback_days) is not int or lookback_days < 1:
        raise ValueError("lookback_days must be a positive integer")
    expected_hashes = dict(baseline_hashes)
    path = Path(artifact_path)

    def followup(stage, cutoff, symbols):
        stage = Path(stage)
        report: dict[str, Any] = {
            "provider": "chatgpt", "evidence_scope": "headline_only",
            "article_verification_certified": False, "run_id": run_id,
            "cutoff": cutoff, "baseline_hashes": expected_hashes,
            "lookback_days": lookback_days, "new_digests": 0,
            "updated_tickers": [], "accepted": [], "rejected": [],
            "status": "REVIEWED_DIGEST_REJECTED",
        }
        try:
            raw = path.read_bytes()
            report["artifact_sha256"] = _sha(raw)
            # Preserve the actual submitted review even if its JSON is invalid.
            (stage / "reviewed_digest_artifact.json").write_bytes(raw)
            artifact = json.loads(raw)
            if not isinstance(artifact, dict):
                raise ValueError("Artifact must be an object")
            expected = build_reviewed_digest_template(
                stage, run_id=run_id, cutoff=cutoff, baseline_hashes=expected_hashes,
                lookback_days=lookback_days)
            for field in ("version", "provider", "run_id", "cutoff", "baseline_hashes",
                          "source_hashes", "lookback_days"):
                if type(artifact.get(field)) is not type(expected[field]) or artifact.get(field) != expected[field]:
                    raise ValueError("Artifact binding mismatch: " + field)
            if not isinstance(artifact.get("digests"), list):
                raise ValueError("Artifact digests must be an array")
        except (OSError, ValueError, TypeError) as exc:
            report["rejected"].append({"ticker": None, "reason": str(exc)})
            _save_json(stage / "reviewed_digest_report.json", report)
            return report

        parsed = _rows(stage)
        all_rows = {row["Ticker"]: row for row in parsed[FILES[0]][1]}
        short_rows = {row["Ticker"]: row for row in parsed[FILES[1]][1]}
        eligible = {entry["ticker"]: entry for entry in expected["digests"]}
        report["eligible"] = len(eligible)
        duplicate_counts = Counter(entry.get("ticker") for entry in artifact["digests"]
                                   if isinstance(entry, dict) and isinstance(entry.get("ticker"), str))
        updates = {}
        for position, entry in enumerate(artifact["digests"]):
            symbol = entry.get("ticker") if isinstance(entry, dict) else None
            try:
                if not isinstance(symbol, str) or symbol not in all_rows:
                    raise ValueError("Unknown ticker")
                if duplicate_counts[symbol] != 1:
                    raise ValueError("Duplicate ticker")
                full_digest = all_rows[symbol].get("Daily Digest")
                short_digest = short_rows[symbol].get("Daily Digest")
                replaceable_fallback = (all_rows[symbol].get("Daily Digest Method") == "headline_roundup_fallback"
                                        and (_blank(short_digest) or short_digest == full_digest))
                if (not _blank(full_digest) or not _blank(short_digest)) and not replaceable_fallback:
                    raise ValueError("Existing digest preserved")
                if symbol not in eligible:
                    raise ValueError("No eligible primary recent-news evidence")
                candidate = eligible[symbol]
                for field in ("signature", "evidence_scope", "evidence"):
                    if entry.get(field) != candidate[field]:
                        raise ValueError("Row binding mismatch: " + field)
                # Finviz compatibility exports intentionally omit source URL and
                # publication metadata. Both complete file bytes are already
                # bound above; extended is authoritative for headline evidence.
                short_row, full_row = short_rows[symbol], all_rows[symbol]
                if short_row.get("News Title") != full_row.get("News Title"):
                    raise ValueError("Compatibility export primary headline differs")
                shared_news = {"News Time", "News Date", "News Source Method"}
                for suffix in ("", " 2", " 3"):
                    shared_news.update("News " + name + suffix for name in
                                       ("Title", "URL", "Published At", "Published Date", "Publication Precision"))
                for field in shared_news.intersection(short_row).intersection(full_row):
                    if short_row[field] != full_row[field]:
                        raise ValueError("Compatibility export news evidence differs: " + field)
                if entry.get("reviewed") is not True or not isinstance(entry.get("reviewed_by"), str) or not entry["reviewed_by"].strip():
                    raise ValueError("Actual explicit review is required")
                reviewed_at = timestamp(entry.get("reviewed_at_utc"))
                digest = entry.get("digest")
                if not isinstance(digest, str) or not digest.strip() or len(digest) > 800:
                    raise ValueError("Digest must contain 1..800 characters")
                citations = re.findall(r"\[([^\[\]]*)\]", digest)
                valid_ids = {item["evidence_id"] for item in candidate["evidence"]}
                if not citations or not set(citations).issubset(valid_ids):
                    raise ValueError("Missing or cross-ticker/unknown citation")
                # The method label remains explicit in each export and sidecar.
                updates[symbol] = {
                    "Daily Digest": digest.strip(), "Daily Digest AI Status": "CHATGPT_REVIEWED_HEADLINE_ONLY",
                    "Daily Digest Method": "headline_only", "Daily Digest Provider": "chatgpt",
                    "News Evidence JSON": json.dumps(candidate["evidence"], ensure_ascii=False),
                }
                report["accepted"].append({"ticker": symbol, "signature": candidate["signature"],
                    "provider": "chatgpt", "evidence_scope": "headline_only",
                    "reviewed_by": entry["reviewed_by"], "reviewed_at_utc": reviewed_at.isoformat(),
                    "citations": citations, "article_verification_certified": False})
            except (ValueError, TypeError, KeyError) as exc:
                report["rejected"].append({"ticker": symbol if isinstance(symbol, str) else None,
                                           "position": position, "reason": str(exc)})

        # Prepare both serialized exports before replacing either file.
        import io
        serialized = {}
        for name, (fields, rows) in parsed.items():
            fields = fields + [field for field in DIGEST_FIELDS if field not in fields]
            for row in rows:
                if row["Ticker"] in updates:
                    row.update(updates[row["Ticker"]])
                    if "Populated Field Count" in fields:
                        row["Populated Field Count"] = str(sum(not _blank(value) for field, value in row.items()
                                                               if field != "Populated Field Count"))
            buffer = io.StringIO(newline="")
            writer = csv.DictWriter(buffer, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
            serialized[name] = buffer.getvalue()
        if updates:
            for name, data in serialized.items():
                (stage / name).write_text(data, encoding="utf-8", newline="")
        report.update(new_digests=len(updates), updated_tickers=list(updates),
                      remaining_digests=len(eligible) - len(updates),
                      status="CHATGPT_REVIEWED_PARTIAL" if report["rejected"] or len(updates) < len(eligible)
                      else "CHATGPT_REVIEWED_OK")
        _save_json(stage / "reviewed_digest_report.json", report)
        return report

    return followup
