"""Pure company matching shared by installed screener and collector code."""
import re


def _alias(company_name):
    name = str(company_name or "").strip()
    name = re.sub(r"\s*\(the\)\s*$", "", name, flags=re.I)
    name = re.sub(r"^the\s+", "", name, flags=re.I)
    name = re.sub(r",\s*(?:i|in|inc|incorporated|corporation|corp|limited|ltd|plc)\.?\s*$", "", name, flags=re.I)
    name = re.sub(r"\b(?:incorporated|inc|corporation|corp|limited|ltd|plc)\.?\b", "", name, flags=re.I)
    name = re.sub(r",?\s+(?:company|co)\.?\s*$", "", name, flags=re.I)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", name.lower())).strip()


def direct_issuer_title(title, symbol, company_name):
    """Do not trust provider related-ticker tags or naked ticker words."""
    alias = _alias(company_name)
    normalized = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", str(title).lower())).strip()
    # Common single-word names need an explicit ticker, not a keyword hit.
    ambiguous = {"allot", "banner", "connect", "gap", "open", "global", "target",
                 "digital", "united", "capital", "national", "general", "first", "quantum"}
    name_match = alias not in ambiguous and len(alias) >= 5 and re.search(r"\b" + re.escape(alias) + r"\b", normalized)
    if alias in ambiguous:
        name_match = re.search(r"\b" + re.escape(alias) + r"\s+(?:corporation|corp|incorporated|inc|limited|ltd|plc)\b", normalized)
    ticker_match = bool(symbol) and re.search(
        r"(?:\(|\b(?:NASDAQ|NYSE|NYSEAMERICAN)\s*:\s*)" + re.escape(str(symbol)) + r"(?:\)|\b)",
        str(title), re.I,
    )
    return bool(name_match or ticker_match)
