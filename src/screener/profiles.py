"""Effective collection settings and reusable stock-selection rules.

The archive has no numeric selection cuts. Daily views use the same rules here;
unknown required values fail a cut, while the legacy float policy allows missing.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pandas as pd

FILTER_VERSION = 1
NUMERIC_KEYS = {
    "min_market_cap", "max_market_cap", "min_price", "min_average_volume",
    "min_float", "max_float", "min_relative_volume",
    "min_week_performance_pct", "min_month_performance_pct",
}
SUPPORTED_EXCHANGES = {"NASDAQ", "NYSE"}
EXCHANGE_ALIASES = {
    "NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ", "NAS": "NASDAQ",
    "NASDAQGS": "NASDAQ", "NASDAQGM": "NASDAQ", "NASDAQCM": "NASDAQ",
    "NASDAQ GLOBAL SELECT": "NASDAQ", "NASDAQ GLOBAL MARKET": "NASDAQ",
    "NASDAQ CAPITAL MARKET": "NASDAQ", "NASDAQ GLOBAL SELECT MARKET": "NASDAQ",
    "NYQ": "NYSE", "NYQ MARKET": "NYSE", "NEW YORK STOCK EXCHANGE": "NYSE",
}


def fingerprint(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def validate_profile(profile: dict) -> dict:
    allowed = NUMERIC_KEYS | {"exchanges", "country", "allow_missing_float"}
    if set(profile) - allowed:
        raise ValueError(f"Unknown filter setting: {sorted(set(profile) - allowed)}")
    result = {key: profile.get(key) for key in NUMERIC_KEYS}
    for key, value in result.items():
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
            raise ValueError(f"{key} must be a finite number or null")
        if value is not None and key not in {"min_week_performance_pct", "min_month_performance_pct"} and value < 0:
            raise ValueError(f"{key} cannot be negative")
    for minimum, maximum in [("min_market_cap", "max_market_cap"), ("min_float", "max_float")]:
        if result[minimum] is not None and result[maximum] is not None and result[minimum] > result[maximum]:
            raise ValueError(f"{minimum} exceeds {maximum}")
    exchanges = profile.get("exchanges", ["NASDAQ", "NYSE"])
    if not isinstance(exchanges, list) or not exchanges or not set(exchanges) <= SUPPORTED_EXCHANGES:
        raise ValueError("Supported exchanges are NASDAQ and NYSE")
    country = profile.get("country", "USA")
    if country != "USA":
        raise ValueError("This collector currently supports the USA issuer policy only")
    missing = profile.get("allow_missing_float", True)
    if not isinstance(missing, bool):
        raise ValueError("allow_missing_float must be true or false")
    result.update(exchanges=sorted(set(exchanges)), country=country, allow_missing_float=missing)
    return result


def load_settings(path: str | Path) -> dict:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    collection = raw.get("collection", {})
    if collection.get("schema_version") != 1:
        raise ValueError("collection.schema_version must be 1")
    provider = collection.get("discovery_provider", "yahoo")
    if provider not in {"yahoo", "tradingview"}:
        raise ValueError("collection.discovery_provider must be yahoo or tradingview")
    current = validate_profile(raw["universe"])
    expanded = validate_profile(collection["expanded_daily"])
    archive = validate_profile({"exchanges": collection.get("exchanges", ["NASDAQ", "NYSE"]), "country": "USA"})
    for name, profile in [("current", current), ("expanded", expanded)]:
        if not set(profile["exchanges"]) <= set(archive["exchanges"]):
            raise ValueError(f"{name} requests exchanges outside archive coverage")
    from .collection_policy import validate_collection_policy
    policy = validate_collection_policy(collection.get("request_policy"))
    return {"schema_version": 1, "filter_version": FILTER_VERSION,
            "request_policy": policy, "discovery_provider": provider,
            "profiles": {"archive": archive, "current": current, "expanded": expanded}}


def truth_values(series: pd.Series) -> pd.Series:
    return series.astype(str).str.lower().isin(["true", "1", "1.0"])


def float_mask(frame: pd.DataFrame, profile: dict) -> pd.Series:
    values = pd.to_numeric(frame.get("Shares Float", pd.Series(float("nan"), index=frame.index)), errors="coerce")
    ok = pd.Series(True, index=frame.index)
    if profile["min_float"] is not None:
        ok &= values.ge(profile["min_float"])
    if profile["max_float"] is not None:
        ok &= values.le(profile["max_float"])
    if profile["min_float"] is not None or profile["max_float"] is not None or not profile["allow_missing_float"]:
        ok &= values.notna()
    if profile["allow_missing_float"]:
        ok |= values.isna()
    return ok


def evaluate_filters(frame: pd.DataFrame, profile: dict, stage: str = "all") -> tuple[pd.Series, pd.Series]:
    if stage not in {"all", "price", "identity"}:
        raise ValueError("Invalid filter stage")
    checks: list[tuple[str, pd.Series]] = []
    if stage in {"all", "price"}:
        for key, column, inclusive in [
            ("min_price", "Price", False), ("min_average_volume", "Average Volume", False),
            ("min_relative_volume", "Relative Volume", True),
            ("min_week_performance_pct", "Performance (Week)", False),
            ("min_month_performance_pct", "Performance (Month)", False),
        ]:
            cutoff = profile[key]
            if cutoff is not None:
                values = pd.to_numeric(frame.get(column, pd.Series(float("nan"), index=frame.index)), errors="coerce")
                checks.append((key, values.ge(cutoff) if inclusive else values.gt(cutoff)))
    if stage in {"all", "identity"}:
        values = pd.to_numeric(frame.get("Market Cap", pd.Series(float("nan"), index=frame.index)), errors="coerce")
        for key, lower in [("min_market_cap", True), ("max_market_cap", False)]:
            if profile[key] is not None:
                checks.append((key, values.ge(profile[key]) if lower else values.le(profile[key])))
        checks.append(("float", float_mask(frame, profile)))
        # Prefer the listing authority to possibly different provider labels.
        exchange = frame.get("Listing Exchange", frame.get("Prefilter Exchange", frame.get("Exchange", pd.Series("", index=frame.index))))
        exchange = exchange.fillna("").astype(str).str.upper().str.strip().replace(EXCHANGE_ALIASES)
        checks.append(("exchange", exchange.isin(profile["exchanges"])))
        if "Foreign Issuer Flag" in frame:
            foreign = truth_values(frame["Foreign Issuer Flag"])
        else:
            country = frame.get("Country", pd.Series("", index=frame.index)).fillna("").astype(str).str.strip().str.lower()
            foreign = country.ne("") & ~country.isin(["usa", "us", "united states"])
        checks.append(("foreign_issuer", ~foreign))
    mask = pd.Series(True, index=frame.index)
    reasons = pd.Series("", index=frame.index, dtype=object)
    for label, check in checks:
        check = check.fillna(False)
        mask &= check
        failed = ~check
        reasons.loc[failed] = reasons.loc[failed].map(lambda old: old + (";" if old else "") + label)
    return mask, reasons


def cache_identity(settings: dict, use_yahoo_prefilter: bool) -> str:
    effective = dict(settings)
    if effective.get("discovery_provider") == "yahoo":
        effective.pop("discovery_provider")
    return fingerprint({"settings": effective, "use_yahoo_prefilter": use_yahoo_prefilter,
                        "universe_source_version": 2})


def profile_view(frame: pd.DataFrame, settings: dict, name: str) -> pd.DataFrame:
    if name not in {"current", "expanded"}:
        raise ValueError("Daily profile must be current or expanded")
    profile = settings["profiles"][name]
    prefix = name.title()
    digest = fingerprint(profile)
    saved_hash = f"{prefix} Filter Profile SHA256"
    saved_mask = f"{prefix} Filter Match"
    if saved_hash in frame and saved_mask in frame and frame[saved_hash].eq(digest).all():
        mask = truth_values(frame[saved_mask])
    else:
        mask, _ = evaluate_filters(frame, profile)
        if "Archive Data Status" in frame:
            mask &= frame["Archive Data Status"].eq("TECHNICAL_AND_ENRICHMENT_ATTEMPTED")
    view = frame.loc[mask].copy()
    order = [key for key in ["Performance (Week)", "Relative Volume", "Dollar Volume"] if key in view]
    if order:
        view = view.sort_values(order, ascending=[key == "Performance (Week)" for key in order], na_position="last").reset_index(drop=True)
    view["Filter Profile"] = name
    view["Filter Profile SHA256"] = digest
    view = view.drop(columns=["No."], errors="ignore")
    view.insert(0, "No.", range(1, len(view) + 1))
    return view

