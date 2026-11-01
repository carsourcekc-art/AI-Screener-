from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import json

import pytest

from collectors.news_api_budget import NewsApiBudget, retry_after_seconds


class Clock:
    def __init__(self, value):
        self.value = value

    def __call__(self):
        return self.value


def test_reservations_are_persistent_and_enforce_both_caps(tmp_path):
    clock = Clock(datetime(2026, 10, 28, 23, 59, tzinfo=timezone.utc))
    path = tmp_path / "budget.json"
    first = NewsApiBudget(path, clock)
    assert first.allowance("provider-a", day_limit=2, month_limit=3) == 2
    assert first.reserve("provider-a", day_limit=2, month_limit=3)
    assert NewsApiBudget(path, clock).reserve("provider-a", day_limit=2, month_limit=3)
    assert not first.reserve("provider-a", day_limit=2, month_limit=3)
    assert first.allowance("provider-a", day_limit=2, month_limit=3) == 0
    clock.value = datetime(2026, 10, 29, 0, 1, tzinfo=timezone.utc)
    assert first.allowance("provider-a", day_limit=2, month_limit=3) == 1
    assert first.reserve("provider-a", day_limit=2, month_limit=3)
    assert not first.reserve("provider-a", month_limit=3)
    clock.value = datetime(2026, 11, 1, tzinfo=timezone.utc)
    assert first.allowance("provider-a", day_limit=2, month_limit=3) == 2


def test_provider_budgets_share_state_without_cross_charging(tmp_path):
    budget = NewsApiBudget(tmp_path / "shared.json", Clock(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    assert budget.reserve("one", month_limit=1)
    assert budget.reserve("two", month_limit=1)
    state = json.loads((tmp_path / "shared.json").read_text())
    assert set(state["months"]["2026-01"]) == {"one", "two"}
    assert "key" not in (tmp_path / "shared.json").read_text().lower()


def test_allocation_spreads_remaining_monthly_quota_over_days_left(tmp_path):
    clock = Clock(datetime(2026, 2, 26, tzinfo=timezone.utc))
    budget = NewsApiBudget(tmp_path / "budget.json", clock)
    assert budget.allocation("p", 10) == 4  # 10 requests across Feb 26-28
    assert budget.reserve("p", month_limit=10)
    assert budget.allocation("p", 10) == 4  # Today's total cap remains stable.
    clock.value = datetime(2026, 2, 28, tzinfo=timezone.utc)
    assert budget.allocation("p", 10) == 9


def test_concurrent_reservations_never_exceed_limit(tmp_path):
    budget = NewsApiBudget(tmp_path / "budget.json", Clock(datetime(2026, 3, 4, tzinfo=timezone.utc)))
    def attempt(_):
        return budget.reserve("shared", day_limit=7, month_limit=20)
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(attempt, range(40)))
    assert sum(results) == 7
    assert budget.allowance("shared", day_limit=7, month_limit=20) == 0


def test_malformed_state_fails_closed(tmp_path):
    path = tmp_path / "budget.json"
    path.write_text('{"version": 1, "days": [], "months": {}}')
    budget = NewsApiBudget(path, Clock(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    with pytest.raises(ValueError):
        budget.reserve("provider", month_limit=5)


@pytest.mark.parametrize("bad", [-1, True, 1.5, "3"])
def test_caps_must_be_nonnegative_integers(tmp_path, bad):
    budget = NewsApiBudget(tmp_path / "budget.json", Clock(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    with pytest.raises(ValueError):
        budget.reserve("provider", day_limit=bad)


def test_naive_clock_is_rejected(tmp_path):
    budget = NewsApiBudget(tmp_path / "budget.json", Clock(datetime(2026, 1, 1)))
    with pytest.raises(ValueError):
        budget.allowance("provider", month_limit=2)


def test_retry_delay_uses_provider_reset_headers_and_retry_after_precedence():
    now = datetime(2026, 10, 30, 12, tzinfo=timezone.utc)
    reset = now.timestamp() + 45
    assert retry_after_seconds({"X-RateLimit-Reset": str(reset)}, now=now) == 45
    assert retry_after_seconds({"x-ratelimit-reset-ms": str(reset * 1000)}, now=now) == 45
    assert retry_after_seconds({"X-RateLimit-Reset": "30"}, now=now) == 30
    assert retry_after_seconds({"Retry-After": "15.5", "X-RateLimit-Reset": str(reset)}, now=now) == 15.5
    retry_date = format_datetime(now + timedelta(seconds=20), usegmt=True)
    assert retry_after_seconds({"Retry-After": retry_date}, now=now) == 20
    assert retry_after_seconds({"Retry-After": "not-a-date"}, now=now) is None
    assert retry_after_seconds({"X-RateLimit-Reset": str(reset)}, now=now,
                               include_rate_reset=False) is None
    assert retry_after_seconds({"Retry-After": "15", "X-RateLimit-Reset": str(reset)},
                               now=now, include_rate_reset=False) == 15


def test_provider_cooldown_and_two_retries_are_persisted_by_scope(tmp_path):
    clock = Clock(datetime(2026, 1, 1, tzinfo=timezone.utc))
    budget = NewsApiBudget(tmp_path / "budget.json", clock)
    for failure_count in (1, 2, 3):
        state = budget.record_provider_outcome("provider", "transient", cooldown_seconds=30,
                                               scope_id="run-a:news")
    assert state["scopes"]["run-a:news"]["retry_exhausted"] is True
    assert budget.provider_state("provider", scope_id="run-a:news")["cooldown_active"] is True
    assert budget.provider_state("provider", scope_id="run-b:news")["scope"]["retry_exhausted"] is False
    clock.value += timedelta(seconds=31)
    assert budget.provider_state("provider", scope_id="run-a:news")["cooldown_active"] is False


@pytest.mark.parametrize("outcome", ["invalid_key", "auth_error", "premium_endpoint"])
def test_terminal_provider_failures_are_persisted(tmp_path, outcome):
    budget = NewsApiBudget(tmp_path / "budget.json", Clock(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    budget.record_provider_outcome("provider", outcome, scope_id="run")
    assert budget.provider_state("provider", scope_id="run")["disabled"] is True


def test_daily_quota_cooldown_expires_at_recorded_window(tmp_path):
    clock = Clock(datetime(2026, 1, 1, tzinfo=timezone.utc))
    budget = NewsApiBudget(tmp_path / "budget.json", clock)
    budget.record_provider_outcome("provider", "daily_quota", cooldown_seconds=86400)
    assert budget.provider_state("provider")["cooldown_active"]
    clock.value += timedelta(days=1)
    assert not budget.provider_state("provider")["cooldown_active"]


def test_invalid_credential_disables_route_for_run_but_not_next_run(tmp_path):
    budget = NewsApiBudget(tmp_path / "budget.json", Clock(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    budget.record_provider_outcome("provider", "invalid_key", scope_id="run:route:query-a",
                                   run_scope_id="run")
    assert budget.provider_state("provider", scope_id="run:route:query-b",
                                 run_scope_id="run")["run_disabled"] is True
    assert budget.provider_state("provider", scope_id="next:route:query-b",
                                 run_scope_id="next")["disabled"] is False


def test_malformed_provider_state_fails_closed(tmp_path):
    path = tmp_path / "budget.json"
    path.write_text(json.dumps({"version": 2, "days": {}, "months": {},
                                "provider_state": {"provider": {"scopes": "bad"}}}))
    budget = NewsApiBudget(path, Clock(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    with pytest.raises(ValueError):
        budget.provider_state("provider")
