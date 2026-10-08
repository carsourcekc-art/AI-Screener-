"""Report bounded news-feed observations without confusing failures with zero news.

Counts describe qualifying headlines seen in the queried feeds, never total market
coverage. No provider calls or extra retries are performed here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


UNAVAILABLE_NEWS_STATUSES = frozenset({
    "NEWS_SOURCE_FAILED", "NEWS_SOURCE_PARTIAL_NO_MATCH",
    "NEWS_SOURCE_UNVERIFIED", "NEWS_DISABLED",
})


@dataclass
class NewsAttempts:
    enabled: bool = True
    successes: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    def success(self, method: str, items: Any) -> list:
        """Validate the provider's collection before counting it as a success."""
        if not isinstance(items, (list, tuple)):
            raise ValueError("News response is not a collection")
        if any(not isinstance(item, dict) for item in items):
            raise ValueError("News response contains malformed items")
        self.successes.append(method)
        return list(items)

    def failure(self, method: str) -> None:
        # Method labels only: never persist credentials or provider error payloads.
        self.failures.append(method)

    def search_success(self, method: str, search: Any) -> list:
        # Current yfinance can swallow malformed JSON into response={} even
        # with raise_errors=True. Inspect its public raw-response property when
        # available; a legitimate empty search contains an explicit news list.
        if hasattr(search, "response"):
            response = search.response
            if not isinstance(response, dict) or not isinstance(response.get("news"), list):
                raise ValueError("Yahoo Search response has no valid news collection")
        return self.success(method, search.news)

    def fields(self, lookback_count: int = 0, count_24h: int = 0) -> dict:
        if count_24h < 0 or lookback_count < count_24h:
            raise ValueError("Invalid observed headline counts")
        if not self.enabled:
            status = "NEWS_DISABLED"
        elif lookback_count:
            status = "EXISTING_SOURCE_PARTIAL" if self.failures else "EXISTING_SOURCE"
        elif not self.successes:
            status = "NEWS_SOURCE_FAILED" if self.failures else "NEWS_SOURCE_UNVERIFIED"
        elif self.failures:
            status = "NEWS_SOURCE_PARTIAL_NO_MATCH"
        else:
            status = "NO_QUALIFYING_NEWS"

        unavailable = status in UNAVAILABLE_NEWS_STATUSES
        methods = list(dict.fromkeys(self.successes))
        methods.extend(f"FAILED:{method}" for method in dict.fromkeys(self.failures))
        return {
            "News Status": status,
            "News Source Method": ", ".join(methods) or "None",
            "News Count Lookback": None if unavailable else lookback_count,
            "News Count 24H": None if unavailable else count_24h,
        }


def no_evidence_ai_status(news_status: Any) -> str:
    """Preserve an unavailable upstream feed instead of labeling it no-news."""
    status = str(news_status or "").strip()
    return status if status in UNAVAILABLE_NEWS_STATUSES else "NO_QUALIFYING_NEWS"
