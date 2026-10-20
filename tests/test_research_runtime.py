import pytest

from screener.research_runtime import runtime_settings


def test_two_hour_collection_and_ninety_minute_news_budgets_are_valid():
    settings = runtime_settings({"research_runtime": {
        "collector_seconds": 7200,
        "news_seconds": 5400,
        "newsdata_request_cap": 100,
    }})
    assert settings["collector_seconds"] == 7200
    assert settings["news_seconds"] == 5400
    assert settings["newsdata_request_cap"] == 100


def test_news_time_budget_cannot_exceed_supported_ceiling():
    with pytest.raises(ValueError, match="news_seconds"):
        runtime_settings({"research_runtime": {"news_seconds": 5401}})
