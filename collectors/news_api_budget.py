"""Persistent, process-safe request budgets for free news APIs.

Reservations are recorded before callers start HTTP work. Failed and empty
responses therefore still consume a slot, which is intentionally conservative.
"""
from __future__ import annotations

from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import tempfile
from typing import Callable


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
                state = {"version": 1, "days": {}, "months": {}}
            else:
                try:
                    state = json.loads(self.path.read_text(encoding="utf-8"))
                except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                    raise ValueError("news API budget state is malformed") from exc
                if (not isinstance(state, dict) or state.get("version") != 1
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

    @staticmethod
    def _validate_provider(provider):
        if not isinstance(provider, str) or not provider.strip():
            raise ValueError("provider must be a nonempty string")
