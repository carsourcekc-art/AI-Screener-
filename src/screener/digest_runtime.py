"""Shared production digest state and the saved export field contract."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re

import pandas as pd

from .news_history import WEEKLY_DIGEST_COLUMNS, cutoff_datetime

STATE_DIRECTORY = ".cache/production_digest"
QUOTA_DIRECTORY = Path("state/production_digest_quotas")
QUOTA_MANIFEST = "ledger.json"
QUOTA_FILES = frozenset(f"{name}.json" for name in ("gemini", "groq", "openrouter", "summarize"))
CHECKPOINT = "chatgpt/production_digest_checkpoint.json"
RECEIPT = "production_digest_receipt.json"
LEGACY_FIELDS = ("Daily Digest", "Daily Digest Method", "Daily Digest Provider",
                 "Daily Digest AI Status", "News Evidence JSON")
PRIOR_FIELDS = tuple(f"Digest {week}w Prior JSON" for week in range(1, 5))
DIGEST_FIELDS = (*WEEKLY_DIGEST_COLUMNS, *PRIOR_FIELDS, *LEGACY_FIELDS)
METHODS = {
    "gemini": {"gemini_headline_digest"},
    "groq": {"evidence_model_digest"},
    "openrouter": {"evidence_model_digest"},
    "summarize": {"article_url_digest"},
    "github": {"article_extract_digest"},
    "sumy": {"local_sumy_digest"},
    "source": {"saved_source_digest"},
}
FALLBACK_LABELS = {
    "FALLBACK_ARTICLE_TEXT": "Article extract",
    "FALLBACK_SOURCE_SNIPPET": "Source snippet only",
    "FALLBACK_HEADLINE_ONLY": "Headline only",
    "FALLBACK_URL_SUMMARY_UNVERIFIED": "Unverified: URL summary",
    "UNVERIFIED_EVIDENCE_BINDING": "Unverified: evidence could not be matched",
}


def state_directory(root):
    return Path(os.getenv("SCREENER_DIGEST_STATE_DIR") or Path(root) / STATE_DIRECTORY)


def quota_owner(run_id, attempt):
    if any(not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", value)
           for value in (run_id, attempt)):
        raise ValueError("Digest quotas require an exact GitHub run ID and attempt")
    return {"run_id": run_id, "attempt": attempt}


def quota_manifest(directory):
    """Missing or corrupt durable state is never a first run."""
    try:
        path = directory / QUOTA_MANIFEST
        if directory.is_symlink() or path.is_symlink():
            raise ValueError("Symlinked quota state")
        value = json.loads(path.read_text())
        if type(value["version"]) is not int or value["version"] != 1:
            raise ValueError("Unsupported quota manifest version")
        files = value["files"]
        if (not isinstance(files, dict) or not files.keys() <= QUOTA_FILES
                or any(not isinstance(item, str) or not re.fullmatch(r"[a-f0-9]{64}", item)
                       for item in files.values())):
            raise ValueError("Invalid quota file inventory")
        owner = value["active_run"]
        if owner is not None and owner != quota_owner(owner["run_id"], owner["attempt"]):
            raise ValueError("Invalid active quota owner")
        return value
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError("Durable digest quota manifest is missing or invalid") from exc


def quota_snapshot(directory):
    """Read and hash only the allowed provider ledgers, never lock/cache files."""
    files = {}
    for name in sorted(QUOTA_FILES):
        path = directory / name
        if path.is_symlink():
            raise ValueError("Symlinked digest quota ledger: " + name)
        if not path.exists():
            continue
        raw = path.read_bytes()
        try:
            value = json.loads(raw)
            if (type(value["version"]) is not int or value["version"] != 2
                    or not isinstance(value["days"], dict) or not isinstance(value["history"], list)):
                raise ValueError("Invalid quota ledger")
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError("Invalid digest quota ledger: " + name) from exc
        files[name] = hashlib.sha256(raw).hexdigest()
    return files


def quota_directory(root):
    directory = Path(root) / QUOTA_DIRECTORY
    if os.getenv("GITHUB_ACTIONS", "").lower() != "true":
        return Path(os.getenv("SCREENER_DIGEST_QUOTA_DIR") or directory)
    owner = quota_owner(os.getenv("GITHUB_RUN_ID"), os.getenv("GITHUB_RUN_ATTEMPT"))
    manifest = quota_manifest(directory)
    if manifest["active_run"] != owner or manifest["files"] != quota_snapshot(directory):
        raise ValueError("This workflow does not own intact durable digest quotas")
    return directory


def field_value(value):
    return "" if value is None or pd.isna(value) else str(value).strip()


def digest_provenance(method, provider):
    method, provider = field_value(method), field_value(provider).lower()
    return method in METHODS.get(provider, set()) or (
        provider == "" and method == "gemini_headline_digest")


def bucket_fields(week):
    prefix = f"Digest {week}w"
    return tuple(field for field in (*WEEKLY_DIGEST_COLUMNS, *PRIOR_FIELDS)
                 if field == prefix or field.startswith(prefix + " "))


def bucket_signature(row, cutoff, week):
    """Bind a saved digest to the exact dated evidence its bucket can use."""
    from .news_digest import _ticker, _weekly_records

    cutoff = cutoff_datetime(cutoff)
    ticker = _ticker(row.get("Ticker"))
    try:
        evidence = _weekly_records(row, ticker, cutoff, week) if ticker else []
    except (TypeError, ValueError, AttributeError):
        return ""
    if not evidence:
        return ""
    return evidence_signature(evidence)


def evidence_signature(evidence):
    if isinstance(evidence, str):
        try:
            evidence = json.loads(evidence)
        except ValueError:
            return ""
    if not isinstance(evidence, list) or not evidence:
        return ""
    return hashlib.sha256(json.dumps(evidence, sort_keys=True, ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def overlay_digest_fields(frame, checkpoint, cutoff):
    """Copy digest outcomes from the extras checkpoint only for identical news."""
    if "Ticker" not in frame or "Ticker" not in checkpoint or checkpoint["Ticker"].duplicated().any():
        return frame
    output = frame.copy()
    by_ticker = checkpoint.set_index("Ticker", drop=False)
    for field in DIGEST_FIELDS:
        if field in checkpoint:
            output[field] = output[field].astype(object) if field in output else ""
    for index, row in frame.iterrows():
        ticker = row["Ticker"]
        if ticker not in by_ticker.index:
            continue
        other = by_ticker.loc[ticker]
        for week in range(1, 5):
            signature = bucket_signature(row, cutoff, week)
            if signature != bucket_signature(other, cutoff, week):
                continue
            prefix = f"Digest {week}w"
            fields = bucket_fields(week) + (LEGACY_FIELDS if week == 1 else ())
            if not signature and field_value(other.get(prefix)):
                # Do not move unbound text back into a dated bucket.
                fields = (prefix + " Prior JSON",)
            for field in fields:
                if field in other:
                    output.at[index, field] = other[field]
    return output
