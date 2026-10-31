"""Small Finviz backup for missing snapshot fields only.

This uses the community ``finvizfinance`` page scraper, not an official API.
It deliberately does not turn individual Form 4 rows into the screener's
percentage-change transaction fields.
"""
from __future__ import annotations

import math
import re


_SYMBOL = re.compile(r"^[A-Z0-9][A-Z0-9.-]{0,11}$")
_MULTIPLIER = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000, "T": 1_000_000_000_000}


def parse_number(value, *, shares=False):
    """Parse Finviz values such as ``12.3M`` and ``4.5%`` safely."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        result = float(value)
    else:
        text = str(value).strip().replace(",", "")
        if text.lower() in {"", "-", "n/a", "na", "none"}:
            return None
        percent = text.endswith("%")
        if percent:
            text = text[:-1].strip()
        suffix = text[-1:].upper()
        scale = _MULTIPLIER.get(suffix, 1)
        if scale != 1:
            text = text[:-1]
        try:
            result = float(text) * scale
        except (TypeError, ValueError):
            return None
        if percent and shares:
            return None
    if not math.isfinite(result) or result < 0:
        return None
    return result


def map_fundamentals(payload):
    """Map only fields with compatible units and meaning."""
    if not isinstance(payload, dict):
        return {}
    result = {}
    mapping = {
        "Float": ("Shares Float", True),
        "Insider Own": ("Insider Ownership", False),
        "Inst Own": ("Institutional Ownership", False),
        "Short Float": ("Short Float", False),
        "Short Ratio": ("Short Ratio", False),
    }
    for source, (target, shares) in mapping.items():
        parsed = parse_number(payload.get(source), shares=shares)
        if parsed is not None:
            result[target] = parsed
    return result


def fetch_finviz_fields(ticker, *, quote_factory=None):
    """Fetch one ticker snapshot. Import the optional scraper only when used."""
    symbol = str(ticker or "").strip().upper().replace("/", "")
    if not _SYMBOL.fullmatch(symbol):
        return {}, "INVALID_TICKER"
    try:
        if quote_factory is None:
            from finvizfinance.quote import finvizfinance as quote_factory
        fundamentals = quote_factory(symbol).ticker_fundament(raw=True, output_format="dict")
        return map_fundamentals(fundamentals), "OK" if isinstance(fundamentals, dict) else "EMPTY_RESPONSE"
    except Exception as exc:  # page changes, blocks and transport errors are expected
        return {}, "SOURCE_FAILED_" + type(exc).__name__
