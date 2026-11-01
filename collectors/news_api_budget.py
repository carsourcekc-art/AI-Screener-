"""Persistent, process-safe request budgets for free news APIs.

Reservations are recorded before callers start HTTP work. Failed and empty
responses therefore still consume a slot, which is intentionally conservative.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import fcntl
import json
import math
import os
from pathlib import Path
import tempfile
from typing import Callable


def retry_after_seconds(headers, *, now: datetime | None = None,
                        include_rate_reset: bool = True) -> float | None:
    """Read a provider's retry delay or rate-window reset from response headers.

    ``Retry-After`` takes precedence over reset timestamps. Providers commonly
    expose resets as Unix seconds; relative numeric reset values are treated as
    seconds. Daily quota callers can exclude rate-window resets because a
    minute reset must not shorten a daily quota block. Return ``None`` when no
    usable header exists and zero when its stated reset has already passed.
    """
    if not isinstance(headers, Mapping):
        return None
    normalized = {str(key).strip().lower(): value for key, value in headers.items()}
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    current = current.astimezone(timezone.utc)

    def parse_delay(value):
        if value is None:
            return None
        try:
            delay = float(value)
        except (TypeError, ValueError):
            try:
                when = parsedate_to_datetime(str(value))
                if when.tzinfo is None or when.utcoffset() is None:
                    when = when.replace(tzinfo=timezone.utc)
                delay = (when.astimezone(timezone.utc) - current).total_seconds()
            except (TypeError, ValueError, OverflowError):
                return None
        if not math.isfinite(delay):
            return None
        return max(0.0, delay)

    retry = parse_delay(normalized.get("retry-after"))
    if retry is not None:
        return retry
    if not include_rate_reset:
        return None

    reset_values = []
    for name in ("x-ratelimit-reset", "x-rate-limit-reset", "ratelimit-reset",
                 "rate-limit-reset", "x-ratelimit-reset-ms"):
        value = normalized.get(name)
        if value is None:
            continue
        try:
            reset = float(value)
        except (TypeError, ValueError):
            delay = parse_delay(value)
        else:
            if not math.isfinite(reset):
                continue
            if name.endswith("-ms") or reset >= 1_000_000_000_000:
                delay = reset / 1000.0 - current.timestamp()
            elif reset >= 1_000_000_000:
                delay = reset - current.timestamp()
            else:
                delay = reset
        if delay is not None and math.isfinite(delay):
            reset_values.append(max(0.0, delay))
    return max(reset_values) if reset_values else None


class NewsApiBudget:
    def __init__(self, path, clock: Callable[[], datetime] | None = None):
        self.path = Path(path)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.lock_path = self.path.with_name(self.path.name + ".lock")

    @staticmethod
    def _cap(value, name):
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a nonnegative integer or None")
        return value

    def _now(self):
        now = self.clock()
        if not isinstance(now, datetime):
            raise ValueError("clock must return a datetime")
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("clock datetime must be timezone-aware")
        return now.astimezone(timezone.utc)

    def _locked_state(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = open(self.lock_path, "a+b")
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            if not self.path.exists():
                state = {"version": 2, "days": {}, "months": {}, "provider_state": {}}
            else:
                try:
                    state = json.loads(self.path.read_text(encoding="utf-8"))
                except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                    raise ValueError("news API budget state is malformed") from exc
                if not isinstance(state, dict) or state.get("version") not in (1, 2):
                    raise ValueError("news API budget state is malformed")
                # Upgrade existing durable request counts without resetting them.
                state.setdefault("provider_state", {})
                state["version"] = 2
                if (not isinstance(state.get("provider_state"), dict)
                        or not isinstance(state.get("days"), dict)
                        or not isinstance(state.get("months"), dict)):
                    raise ValueError("news API budget state is malformed")
                for bucket in (state["days"], state["months"]):
                    for key, providers in bucket.items():
                        if (not isinstance(key, str) or not isinstance(providers, dict)
                                or any(not isinstance(k, str) or not k
                                       or isinstance(v, bool) or not isinstance(v, int) or v < 0
                                       for k, v in providers.items())):
                            raise ValueError("news API budget state is malformed")
                for provider, record in state["provider_state"].items():
                    if not isinstance(provider, str) or not provider or not isinstance(record, dict):
                        raise ValueError("news API provider state is malformed")
                    if "attempts" in record and (type(record["attempts"]) is not int or record["attempts"] < 0):
                        raise ValueError("news API provider state is malformed")
                    if "cooldown_until" in record:
                        try:
                            until = datetime.fromisoformat(record["cooldown_until"])
                            if until.tzinfo is None or until.utcoffset() is None:
                                raise ValueError
                        except (TypeError, ValueError):
                            raise ValueError("news API provider state is malformed") from None
                    scopes = record.get("scopes", {})
                    if not isinstance(scopes, dict):
                        raise ValueError("news API provider state is malformed")
                    for scope, value in scopes.items():
                        if not isinstance(scope, str) or not scope or not isinstance(value, dict):
                            raise ValueError("news API provider state is malformed")
                        for counter in ("transient_failures", "transient_retries_used"):
                            count = value.get(counter, 0)
                            if type(count) is not int or count < 0:
                                raise ValueError("news API provider state is malformed")
            return state, lock
        except BaseException:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            lock.close()
            raise

    def _save_release(self, state, lock):
        fd, temp_name = tempfile.mkstemp(prefix=self.path.name + ".", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(state, stream, sort_keys=True, separators=(",", ":"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, self.path)
            directory_fd = os.open(self.path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            lock.close()

    @staticmethod
    def _usage(state, provider, day, month):
        return (state["days"].get(day, {}).get(provider, 0),
                state["months"].get(month, {}).get(provider, 0))

    def allowance(self, provider, *, day_limit=None, month_limit=None) -> int:
        self._validate_provider(provider)
        day_limit = self._cap(day_limit, "day_limit")
        month_limit = self._cap(month_limit, "month_limit")
        now = self._now()
        state, lock = self._locked_state()
        try:
            used_day, used_month = self._usage(state, provider, now.date().isoformat(), now.strftime("%Y-%m"))
            caps = []
            if day_limit is not None:
                caps.append(max(0, day_limit - used_day))
            if month_limit is not None:
                caps.append(max(0, month_limit - used_month))
            return min(caps) if caps else 2**63 - 1
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            lock.close()

    def reserve(self, provider, *, day_limit=None, month_limit=None) -> bool:
        self._validate_provider(provider)
        day_limit = self._cap(day_limit, "day_limit")
        month_limit = self._cap(month_limit, "month_limit")
        now = self._now()
        day, month = now.date().isoformat(), now.strftime("%Y-%m")
        state, lock = self._locked_state()
        used_day, used_month = self._usage(state, provider, day, month)
        if ((day_limit is not None and used_day >= day_limit)
                or (month_limit is not None and used_month >= month_limit)):
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            lock.close()
            return False
        state["days"].setdefault(day, {})[provider] = used_day + 1
        state["months"].setdefault(month, {})[provider] = used_month + 1
        self._save_release(state, lock)
        return True

    def allocation(self, provider, monthly_limit: int) -> int:
        """Return a daily pacing target, spreading remaining quota through month end."""
        self._validate_provider(provider)
        monthly_limit = self._cap(monthly_limit, "monthly_limit")
        if monthly_limit is None:
            raise ValueError("monthly_limit is required")
        now = self._now()
        remaining = self.allowance(provider, month_limit=monthly_limit)
        # Compute actual calendar month length without relying on timezone math.
        if now.month == 12:
            next_month = now.replace(year=now.year + 1, month=1, day=1)
        else:
            next_month = now.replace(month=now.month + 1, day=1)
        days_including_today = (next_month.date() - now.date()).days
        # Return a total daily cap, stable as today's reservations accumulate.
        # Otherwise recalculating a shrinking target on every request spends
        # only a fraction of the intended day's allocation.
        state, lock = self._locked_state()
        try:
            used_today = self._usage(state, provider, now.date().isoformat(),
                                     now.strftime('%Y-%m'))[0]
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            lock.close()
        return (remaining + used_today + days_including_today - 1) // days_including_today

    def claim_interval(self, provider, *, min_interval_seconds):
        """Reserve one shared request slot across news and financial callers."""
        self._validate_provider(provider)
        if (isinstance(min_interval_seconds, bool)
                or not isinstance(min_interval_seconds, (int, float))
                or not math.isfinite(min_interval_seconds) or min_interval_seconds <= 0):
            raise ValueError("Provider spacing must be a positive finite duration")
        now = self._now()
        state, lock = self._locked_state()
        try:
            current = state["provider_state"].setdefault(provider, {
                "attempts": 0, "scopes": {}, "status": "ready"})
            stamp = current.get("next_request_at")
            previous = datetime.fromisoformat(stamp) if stamp else now
            if previous.tzinfo is None:
                raise ValueError("Provider request slot must have a timezone")
            slot = max(now, previous)
            wait = (slot - now).total_seconds()
            current["next_request_at"] = (slot + timedelta(seconds=min_interval_seconds)).isoformat()
        except BaseException:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            lock.close()
            raise
        self._save_release(state, lock)
        return wait

    def provider_state(self, provider, *, scope_id="default", run_scope_id=None) -> dict:
        """Return persisted retry/cooldown state for coordination across workers.

        Cooldowns are provider-wide. Retry exhaustion and credential/premium
        stops are scoped to the approved run/route passed as scope_id.
        """
        self._validate_provider(provider)
        self._validate_provider(scope_id)
        if run_scope_id is not None:
            self._validate_provider(run_scope_id)
        now = self._now()
        state, lock = self._locked_state()
        try:
            result = dict(state["provider_state"].get(provider, {}))
            until = result.get("cooldown_until")
            result["cooldown_active"] = bool(until and datetime.fromisoformat(until) > now)
            scopes = result.get("scopes", {})
            result["scope"] = dict(scopes.get(scope_id, {"transient_retries_used": 0,
                                                         "retry_exhausted": False,
                                                         "disabled": False}))
            run_state = scopes.get("run:" + run_scope_id, {}) if run_scope_id is not None else {}
            result["run_disabled"] = bool(run_state.get("disabled", False))
            result["disabled"] = result["scope"].get("disabled", False) or result["run_disabled"]
            return result
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            lock.close()

    def record_provider_outcome(self, provider, outcome, *, cooldown_seconds=0,
                                scope_id="default", run_scope_id=None) -> dict:
        """Persist provider health and bounded retry allowance atomically.

        transient failures permit the initial try plus two retries. 429 and
        daily quota block calls until their recorded cooldown/window expires;
        credential and premium failures are terminal for that scope/run.
        """
        self._validate_provider(provider)
        self._validate_provider(scope_id)
        if run_scope_id is not None:
            self._validate_provider(run_scope_id)
        allowed = {"transient", "rate_limited", "daily_quota", "invalid_key",
                   "auth_error", "premium_endpoint", "success"}
        if outcome not in allowed:
            raise ValueError("unsupported provider outcome")
        seconds = float(cooldown_seconds)
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("cooldown_seconds must be finite and nonnegative")
        now = self._now()
        state, lock = self._locked_state()
        current = state["provider_state"].setdefault(provider, {
            "attempts": 0, "scopes": {}, "status": "ready"})
        current["attempts"] += 1
        current["status"] = outcome
        scopes = current.setdefault("scopes", {})
        scoped = scopes.setdefault(scope_id, {"transient_failures": 0,
                                               "transient_retries_used": 0,
                                               "retry_exhausted": False,
                                               "disabled": False})
        scoped["status"] = outcome
        if outcome == "transient":
            scoped["transient_failures"] += 1
            scoped["transient_retries_used"] = min(2, max(0, scoped["transient_failures"] - 1))
            scoped["retry_exhausted"] = scoped["transient_failures"] >= 3
            scoped["updated_at"] = now.isoformat()
            current["cooldown_until"] = (now + timedelta(seconds=seconds)).isoformat()
        elif outcome in {"rate_limited", "daily_quota"}:
            # A missing provider Retry-After defaults to caller-supplied policy.
            current["cooldown_until"] = (now + timedelta(seconds=seconds)).isoformat()
        elif outcome in {"invalid_key", "auth_error", "premium_endpoint"}:
            if run_scope_id is None:
                scoped["disabled"] = True
            else:
                run_scoped = scopes.setdefault("run:" + run_scope_id, {})
                run_scoped["disabled"] = True
                run_scoped["status"] = outcome
                run_scoped["updated_at"] = now.isoformat()
            current.pop("cooldown_until", None)
        elif outcome == "success":
            scoped["disabled"] = False
            scoped["transient_retries_used"] = 0
            scoped["retry_exhausted"] = False
            scoped["updated_at"] = now.isoformat()
            current.pop("cooldown_until", None)
        current["updated_at"] = now.isoformat()
        saved = dict(current)
        self._save_release(state, lock)
        return saved

    @staticmethod
    def _validate_provider(provider):
        if not isinstance(provider, str) or not provider.strip():
            raise ValueError("provider must be a nonempty string")
