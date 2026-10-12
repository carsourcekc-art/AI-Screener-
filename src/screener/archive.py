"""Immutable broad daily capture and final archive publishing."""
from __future__ import annotations

from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import uuid

import pandas as pd

from .profiles import fingerprint, profile_view, truth_values


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_once(path: Path, content: bytes) -> None:
    """Publish atomically without replacing an existing immutable file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() == content:
            return
        raise FileExistsError(f"Immutable archive already exists: {path}")
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".capture-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != content:
                raise
    finally:
        Path(temporary).unlink(missing_ok=True)


def write_frame(path: Path, frame: pd.DataFrame) -> None:
    content = frame.to_csv(index=False).encode("utf-8")
    if path.name.endswith(".gz"):
        content = gzip.compress(content, mtime=0)
    write_once(path, content)


def write_json(path: Path, data: dict) -> None:
    write_once(path, (json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n").encode())


def file_record(path: Path, base: Path) -> dict:
    return {"path": str(path.relative_to(base)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "bytes": path.stat().st_size}


def daily_bars(histories: dict, universe: pd.DataFrame, session: str, sources: dict) -> pd.DataFrame:
    columns = ["Yahoo Ticker", "Ticker", "Date", "Open", "High", "Low", "Close", "Adj Close", "Volume", "Price Source", "Price Adjustment Basis"]
    tickers = universe.set_index("Yahoo Ticker")["Ticker"].to_dict()
    rows = []
    for symbol, frame in histories.items():
        if symbol not in tickers or frame is None or frame.empty:
            continue
        dates = pd.to_datetime(frame.index)
        if dates.tz is not None:
            dates = dates.tz_convert("America/New_York").tz_localize(None)
        selected = frame.loc[dates.normalize() == pd.Timestamp(session)]
        if selected.empty:
            continue
        bar = selected.iloc[-1]
        row = {key: bar.get(key, float("nan")) for key in ["Open", "High", "Low", "Close", "Adj Close", "Volume"]}
        row.update({"Yahoo Ticker": symbol, "Ticker": tickers[symbol], "Date": session,
                    "Price Source": sources.get(symbol, "Unknown"),
                    "Price Adjustment Basis": "Yahoo auto_adjust=False; Stooq vendor basis where labeled; corporate actions not separately captured"})
        rows.append(row)
    return pd.DataFrame(rows, columns=columns)


def begin_capture(root: str | Path, session: str, settings: dict, universe: pd.DataFrame,
                  technical: pd.DataFrame, histories: dict, sources: dict, universe_source: str) -> dict:
    root = Path(root)
    collection_id = uuid.uuid4().hex[:16]
    directory = root / session / "captures" / collection_id
    context = {"schema_version": 1, "collection_id": collection_id, "session_date": session,
               "capture_started_at_utc": _now(), "settings_sha256": fingerprint(settings),
               "settings": settings, "universe_source": universe_source,
               "listing_rows": len(universe), "technical_rows": len(technical),
               "capture_directory": str(directory.resolve())}
    write_json(directory / "settings.json", context)
    write_frame(directory / "universe.csv.gz", universe)
    write_frame(directory / "daily_bars.csv.gz", daily_bars(histories, universe, session, sources))
    write_frame(directory / "technical.csv.gz", technical)
    return context


def complete_capture(context: dict, enriched: pd.DataFrame, universe: pd.DataFrame) -> dict:
    """Retain every listed candidate, including failed/short-history downloads."""
    if enriched["Yahoo Ticker"].duplicated().any() or universe["Yahoo Ticker"].duplicated().any():
        raise ValueError("Duplicate capture security")
    frame = enriched.copy()
    frame["Archive Data Status"] = "TECHNICAL_AND_ENRICHMENT_ATTEMPTED"
    # Detail sampling must not drop broad daily price/volume history. Restore
    # deferred technical rows from this capture, never a different day's file.
    directory = Path(context["capture_directory"])
    technical = pd.read_csv(directory / "technical.csv.gz", dtype={"Yahoo Ticker": str})
    deferred = technical.loc[~technical["Yahoo Ticker"].isin(frame["Yahoo Ticker"])].copy()
    if not deferred.empty:
        if "Current Price Filter Match" in deferred and truth_values(deferred["Current Price Filter Match"]).any():
            raise ValueError("Daily candidate omitted from detailed collection")
        listing = universe.set_index("Yahoo Ticker")
        deferred["Company"] = deferred["Yahoo Ticker"].map(
            listing.get("Security Name", listing.get("Ticker")))
        deferred["Listing Exchange"] = deferred["Yahoo Ticker"].map(listing.get("Prefilter Exchange"))
        deferred["Detail Collection Tier"] = "PRICE_ONLY_ARCHIVE"
        deferred["Detail Collection Status"] = "NOT_REQUESTED_RESEARCH_LIMIT"
        deferred["Archive Data Status"] = "PRICE_VOLUME_ONLY_DETAILS_DEFERRED"
        for name in ("Current", "Expanded"):
            deferred[f"{name} Filter Match"] = False
            deferred[f"{name} Filter Exclusion Reasons"] = "details_not_collected"
        frame = pd.concat([frame, deferred], ignore_index=True, sort=False)
    missing = universe.loc[~universe["Yahoo Ticker"].isin(frame["Yahoo Ticker"])].copy()
    missing["Archive Data Status"] = "TECHNICAL_UNAVAILABLE_OR_SHORT_HISTORY"
    missing["Company"] = missing.get("Security Name", missing.get("Prefilter Company", pd.Series(index=missing.index, dtype=object)))
    # Listing fields remain available even if a vendor supplied no price row.
    missing["Listing Exchange"] = missing.get("Prefilter Exchange")
    frame = pd.concat([frame, missing], ignore_index=True, sort=False)
    frame["Data Date"] = context["session_date"]
    frame["Collection ID"] = context["collection_id"]
    frame["Collection Capture Started At UTC"] = context["capture_started_at_utc"]
    frame["Collection Completed At UTC"] = _now()
    frame["Collection Settings SHA256"] = context["settings_sha256"]
    for name in ["current", "expanded"]:
        frame[f"{name.title()} Filter Profile SHA256"] = fingerprint(context["settings"]["profiles"][name])
        key = f"{name.title()} Filter Match"
        if key not in frame:
            raise ValueError(f"Collector omitted {key}")
        frame[key] = truth_values(frame[key])
    write_frame(directory / "collector_full.csv.gz", frame)
    context = {**context, "collector_completed_at_utc": _now(), "collector_rows": len(frame),
               "collector_file": str((directory / "collector_full.csv.gz").resolve()),
               "status": "COLLECTOR_COMPLETE"}
    write_json(directory / "collector_manifest.json", context)
    return context


def publish_archive(root: str | Path, context: dict, frame: pd.DataFrame) -> dict:
    """Publish one completed session and separately return current/expanded views."""
    root = Path(root)
    session_dir = root / context["session_date"]
    directory = Path(context["capture_directory"])
    expected = pd.read_csv(directory / "universe.csv.gz", dtype={"Yahoo Ticker": str})
    if frame["Yahoo Ticker"].duplicated().any() or set(frame["Yahoo Ticker"]) != set(expected["Yahoo Ticker"]):
        raise ValueError("Archive must preserve the complete captured security list")
    if not frame["Data Date"].eq(context["session_date"]).all():
        raise ValueError("Archive session mismatch")
    views = {name: profile_view(frame, context["settings"], name) for name in ["current", "expanded"]}
    archive_path = directory / "archive_full.csv.gz"
    write_frame(archive_path, frame)
    files = {name: file_record(directory / name, session_dir)
             for name in ["settings.json", "universe.csv.gz", "daily_bars.csv.gz", "technical.csv.gz", "collector_full.csv.gz", "archive_full.csv.gz"]}
    manifest = {**context, "status": "COMPLETE", "published_at_utc": _now(),
                "archive_rows": len(frame), "current_rows": len(views["current"]),
                "expanded_rows": len(views["expanded"]), "files": files,
                "field_coverage": {key: int(frame[key].notna().sum()) for key in frame.columns},
                "limits": ["Listing candidates may include unknown or foreign issuers; daily USA policy excludes known foreign issuers.",
                           "Provider-limited fields remain missing; enrichment attempted does not imply all fields valid.",
                           "Cached fundamentals are recorded as captured, with cache dates; effective vendor dates can be unknown.",
                           "Broad daily prices retained; research details are sampled. Expanded views include only rows with sufficient collected evidence, not the complete expanded universe.",
                           "Daily bars retained; splits/dividends and historical delisting outcomes are not separately implemented here.",
                           "This is an evening archive; current morning production still overlays the current evening view."]}
    # This dated pointer is the commit marker; failed attempts leave captures but no COMPLETE marker.
    write_json(session_dir / "manifest.json", manifest)
    return views


def read_archive(manifest_path: str | Path) -> tuple[pd.DataFrame, dict]:
    path = Path(manifest_path)
    manifest = json.loads(path.read_text())
    if manifest.get("status") != "COMPLETE":
        raise ValueError("Archive is not complete")
    record = manifest["files"]["archive_full.csv.gz"]
    archive = (path.parent / record["path"]).resolve()
    if not archive.is_relative_to(path.parent.resolve()):
        raise ValueError("Archive path leaves manifest directory")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != record["sha256"]:
        raise ValueError("Archive checksum mismatch")
    return pd.read_csv(archive, low_memory=False), manifest

