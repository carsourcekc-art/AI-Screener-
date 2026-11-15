"""Run budgets explicitly separate local limits from provider account quotas."""
import math

DEFAULTS = {
    "collector_seconds": 6600, "extras_seconds": 900, "news_seconds": 2700,
    "news_request_limit": 3000, "news_min_interval_seconds": .5,
    "newsdata_request_cap": 200, "alpaca_news_request_cap": 180,
    "web_max_tickers": 5, "web_model": "gpt-6-luna", "web_reasoning": "low",
    "gpt_research_enabled": True, "gemini_enabled": True,
    "gemini_request_budget": 16,
    "financial_seconds": 600,
}


def fundamental_stage_limits(detail_rows):
    """Allow paced company lookups to finish before the stage watchdog fires.

    Yahoo starts at most one request per second. The 480 second legacy stage
    limit can kill a fresh 500 row run before its queued lookups finish.
    The soft gate stops new requests early enough for in flight work to drain.
    """
    if type(detail_rows) is not int or detail_rows < 0:
        raise ValueError("Invalid fundamental detail row count")
    if detail_rows <= 100:
        return 480, 420
    if detail_rows <= 200:
        return 720, 600
    return 900, 720


def runtime_settings(raw):
    values = dict(DEFAULTS, **raw.get("research_runtime", {}))
    for key, ceiling in (("collector_seconds", 7200), ("extras_seconds", 1200),
                         ("news_seconds", 5400), ("news_request_limit", 5000),
                         ("newsdata_request_cap", 200), ("alpaca_news_request_cap", 180),
                         ("web_max_tickers", 20), ("gemini_request_budget", 32),
                         ("financial_seconds", 900)):
        value = values[key]
        if type(value) is not int or not 0 < value <= ceiling:
            raise ValueError(f"Invalid local research budget: {key}")
    for key in ("gpt_research_enabled", "gemini_enabled"):
        if type(values[key]) is not bool:
            raise ValueError(f"Invalid research switch: {key}")
    interval = values["news_min_interval_seconds"]
    if isinstance(interval, bool) or not isinstance(interval, (float, int)) or not math.isfinite(interval) or interval < .2:
        raise ValueError("News spacing must be at least 0.2 seconds")
    if values["news_seconds"] + 60 >= values["collector_seconds"]:
        raise ValueError("Leave room for other collection stages")
    if values["web_reasoning"] != "low":
        raise ValueError("This bounded web pilot uses low reasoning")
    return values

