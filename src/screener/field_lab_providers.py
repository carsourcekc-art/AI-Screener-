"""Bounded text-only adapters for the isolated digest comparison.

The provider ledger stores local request and worst-case token reservations. It
does not represent provider credits or account allowances.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from typing import Any, Iterator
from urllib.parse import urlsplit
import uuid

import requests


_PROVIDERS = {
    "nvidia": {
        "key_env": "NVIDIA_API_KEY",
        "host": "integrate.api.nvidia.com",
        "path": "/v1/chat/completions",
        "model": "openai/gpt-oss-20b",
        "endpoint": "https://integrate.api.nvidia.com/v1/chat/completions",
        "min_interval_seconds": 4.0,
    },
    "groq": {
        "key_env": "GROQ_API_KEY",
        "host": "api.groq.com",
        "path": "/openai/v1/chat/completions",
        "model": "openai/gpt-oss-20b",
        "endpoint": "https://api.groq.com/openai/v1/chat/completions",
        "min_interval_seconds": 10.0,
    },
    "gemini": {
        "key_env": "GEMINI_API_KEY",
        "host": "generativelanguage.googleapis.com",
        "model": "gemini-3.1-flash-lite",
        "min_interval_seconds": 15.0,
    },
    "cerebras": {
        "key_env": "CEREBRAS_API_KEY",
        "host": "api.cerebras.ai",
        "path": "/v1/chat/completions",
        "model": "qwen-3.8-27b",
        "endpoint": "https://api.cerebras.ai/v1/chat/completions",
        "min_interval_seconds": 4.0,
    },
    "mistral": {
        "key_env": "MISTRAL_API_KEY",
        "host": "api.mistral.ai",
        "path": "/v1/chat/completions",
        "model": "mistral-small-latest",
        "endpoint": "https://api.mistral.ai/v1/chat/completions",
        "min_interval_seconds": 4.0,
    },
    "openrouter": {
        "key_env": "OPENROUTER_API_KEY",
        "host": "openrouter.ai",
        "path": "/api/v1/chat/completions",
        "model": "openrouter/free",
        "endpoint": "https://openrouter.ai/api/v1/chat/completions",
        "min_interval_seconds": 4.0,
    },
}

_RATE_HEADER_PREFIXES = ("x-ratelimit-", "ratelimit-", "nvidia-ratelimit-")
_RATE_HEADER_NAMES = {"retry-after"}
_DAILY_QUOTA_RE = re.compile(
    r"(?:daily|per[\s_-]*day|tokens?[\s_-]*per[\s_-]*day|requests?[\s_-]*per[\s_-]*day|tpd|rpd)",
    re.IGNORECASE,
)
_MINUTE_QUOTA_RE = re.compile(
    r"(?:per[\s_-]*minute|tokens?[\s_-]*per[\s_-]*minute|requests?[\s_-]*per[\s_-]*minute|tpm|rpm|minute[\s_-]*(?:limit|quota))",
    re.IGNORECASE,
)
_SECRET_PATTERNS = (
    re.compile(r"(?i)\bBearer\s+[^\s,;]+"),
    re.compile(r"\b(?:nvapi-|gsk_|AIza)[A-Za-z0-9_-]{12,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}"),
)

_THREAD_LOCKS: dict[str, threading.RLock] = {}
_THREAD_LOCKS_GUARD = threading.Lock()


def _utc_iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def _safe_number(value: Any, default: float, minimum: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(result):
        return default
    return max(minimum, result)


def _safe_int(value: Any, default: int, minimum: int = 0) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return max(minimum, result)


def _redact(value: Any, secret: str | None = None, limit: int = 1000) -> str:
    text = str(value or "")
    if secret:
        text = text.replace(secret, "[REDACTED]")
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text[:limit]


def _duration_seconds(value: Any, now: float | None = None) -> float | None:
    """Parse Retry-After and common provider reset durations."""
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError, OverflowError):
        pass
    try:
        reset_at = parsedate_to_datetime(raw)
        if reset_at.tzinfo is None:
            reset_at = reset_at.replace(tzinfo=timezone.utc)
        reference = datetime.fromtimestamp(now, tz=timezone.utc) if now is not None else datetime.now(timezone.utc)
        return max(0.0, (reset_at - reference).total_seconds())
    except (TypeError, ValueError, OverflowError):
        pass

    matches = list(re.finditer(r"(\d+(?:\.\d+)?)\s*(ms|s|m|h|d)", raw.lower()))
    if not matches:
        return None
    consumed = "".join(match.group(0) for match in matches)
    if re.sub(r"[\s,]+", "", consumed) != re.sub(r"[\s,]+", "", raw.lower()):
        return None
    units = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0}
    return sum(float(match.group(1)) * units[match.group(2)] for match in matches)


def _header(headers: Any, name: str) -> str | None:
    try:
        for key, value in headers.items():
            if str(key).lower() == name.lower():
                return str(value)
    except (AttributeError, TypeError):
        return None
    return None


def _safe_rate_headers(headers: Any, secret: str | None = None) -> dict[str, str]:
    safe: dict[str, str] = {}
    try:
        items = headers.items()
    except AttributeError:
        return safe
    for key, value in items:
        name = str(key).lower()
        if name in _RATE_HEADER_NAMES or name.startswith(_RATE_HEADER_PREFIXES):
            safe[name] = _redact(value, secret=secret, limit=200)
    return safe


def _token_scope(error: str) -> str | None:
    if _DAILY_QUOTA_RE.search(error):
        return "DAILY"
    if _MINUTE_QUOTA_RE.search(error):
        return "MINUTE"
    return None


def _rate_reset_wait(headers: dict[str, str], now: float, scope: str) -> float | None:
    waits = []
    retry_after = _duration_seconds(_header(headers, "retry-after"), now=now)
    if retry_after is not None:
        waits.append(retry_after)
    for name, value in headers.items():
        if "reset" not in name.lower():
            continue
        duration = _duration_seconds(value, now=now)
        if duration is not None:
            waits.append(duration)
    if waits:
        return max(waits)
    return 60.0 if scope == "MINUTE" else None


def _classify_429(error: str, headers: dict[str, str], now: float) -> tuple[str, float | None]:
    scope = _token_scope(error)
    if scope == "DAILY":
        return "DAILY", _rate_reset_wait(headers, now, "DAILY")
    if scope == "MINUTE":
        return "MINUTE", _rate_reset_wait(headers, now, "MINUTE")

    # A provider reset header paired with an exhausted request/token bucket and
    # a short reset is enough to identify a minute window. Retry-After alone is
    # deliberately insufficient because it does not identify the quota scope.
    reset_names = [name for name in headers if "reset" in name.lower()]
    exhausted = any(
        "remaining" in name.lower() and str(value).strip() in {"0", "0.0"}
        for name, value in headers.items()
    )
    short_reset = any(
        (duration := _duration_seconds(headers[name], now=now)) is not None and duration <= 120
        for name in reset_names
    )
    if reset_names and exhausted and short_reset:
        return "MINUTE", _rate_reset_wait(headers, now, "MINUTE")
    return "UNKNOWN", None


def _usage_summary(raw: Any, provider: str) -> dict[str, int]:
    if not isinstance(raw, dict):
        return {}
    if provider == "gemini":
        allowed = (
            "promptTokenCount",
            "candidatesTokenCount",
            "totalTokenCount",
            "cachedContentTokenCount",
            "thoughtsTokenCount",
        )
    else:
        allowed = ("prompt_tokens", "completion_tokens", "total_tokens")
    output: dict[str, int] = {}
    for key in allowed:
        value = raw.get(key)
        if isinstance(value, (int, float)) and math.isfinite(value) and value >= 0:
            output[key] = int(value)
    if "total_tokens" not in output and "totalTokenCount" not in output:
        if "prompt_tokens" in output or "completion_tokens" in output:
            output["total_tokens"] = output.get("prompt_tokens", 0) + output.get("completion_tokens", 0)
        elif "promptTokenCount" in output or "candidatesTokenCount" in output:
            output["totalTokenCount"] = output.get("promptTokenCount", 0) + output.get("candidatesTokenCount", 0)
    return output


def _usage_total(usage: dict[str, int]) -> int:
    for key in ("total_tokens", "totalTokenCount"):
        if key in usage:
            return usage[key]
    return 0


def _text_content(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts).strip()
    return ""


def _request_specific_http_error(provider: str, result: dict[str, Any]) -> bool:
    """Keep an identified bad prompt from blocking unrelated tickers."""
    status = result.get("http_status")
    if status in {413, 422}:
        return True
    if status != 400:
        return False
    code = result.get("provider_error_code", "")
    return code.lower() not in {
        "api_key_invalid", "invalid_api_key", "model_not_found", "invalid_model",
        "model_decommissioned", "organization_restricted", "account_deactivated",
    }


class Provider:
    """A text-only NVIDIA, Groq, or Gemini digest adapter with durable caps."""

    def __init__(
        self,
        name: str,
        settings: dict,
        output_directory: Path,
        session: Any = None,
        sleep: Any = None,
        clock: Any = None,
        *, stop_on_http_error: bool = False, before_attempt=None, after_attempt=None,
        invocation_deadline=None,
    ) -> None:
        self.name = str(name).lower()
        if self.name not in _PROVIDERS:
            raise ValueError("Unsupported provider")
        if not isinstance(settings, dict):
            raise ValueError("Provider settings must be a dictionary")
        if any(str(key).lower() in {"key", "api_key", "token", "credential", "secret"} for key in settings):
            raise ValueError("Provider settings may include key_env, not credential values")

        self._defaults = _PROVIDERS[self.name]
        self.model = str(settings.get("model") or self._defaults["model"]).strip()
        self.key_env = str(settings.get("key_env") or self._defaults["key_env"]).strip()
        if self.key_env != self._defaults["key_env"]:
            raise ValueError("Provider key_env does not match the approved environment variable")
        self.endpoint = str(settings.get("endpoint") or self._default_endpoint()).strip()
        self._configuration_error = self._validate_endpoint()
        self._stop_on_http_error = stop_on_http_error
        self._before_attempt = before_attempt
        self._after_attempt = after_attempt
        self._invocation_deadline = invocation_deadline

        self._requested_limits = {
            "max_requests": _safe_int(settings.get("max_requests"), 12),
            "max_attempts_per_call": 1,
            "min_interval_seconds": _safe_number(
                settings.get("min_interval_seconds"), self._defaults["min_interval_seconds"]
            ),
            "max_input_chars": _safe_int(settings.get("max_input_chars"), 14000),
            "max_output_tokens": max(1, _safe_int(settings.get("max_output_tokens"), 2048, 1)),
            "max_total_tokens": _safe_int(settings.get("max_total_tokens"), 100000),
                "timeout_seconds": min(180.0, _safe_number(settings.get("timeout_seconds"), 60.0, 1.0)),
            "provider_deadline_seconds": min(
                1800.0, _safe_number(settings.get("provider_deadline_seconds"), 1800.0, 1.0)
            ),
        }
        self.output_directory = Path(output_directory)
        self.output_directory.mkdir(parents=True, exist_ok=True)
        self.ledger_path = self.output_directory / f"provider_usage_{self.name}.json"
        self._lock_path = self.output_directory / f"provider_usage_{self.name}.lock"
        self._session = session if session is not None else requests.Session()
        self._sleep = sleep if sleep is not None else time.sleep
        self._clock = clock if clock is not None else time.time
        self._invocation_started = self._now()

    def _default_endpoint(self) -> str:
        if self.name == "gemini":
            return (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{self.model}:generateContent"
            )
        return str(self._defaults["endpoint"])

    def _validate_endpoint(self) -> str:
        try:
            parts = urlsplit(self.endpoint)
        except ValueError:
            return "Configured endpoint is not an approved provider URL."
        if (
            parts.scheme != "https"
            or parts.hostname != self._defaults["host"]
            or parts.username is not None
            or parts.password is not None
            or parts.port not in (None, 443)
            or parts.query
            or parts.fragment
        ):
            return "Configured endpoint is not an approved provider URL."
        if self.name == "gemini":
            if not re.fullmatch(r"[A-Za-z0-9._-]+", self.model):
                return "Configured model name is invalid."
            expected = f"/v1beta/models/{self.model}:generateContent"
            if parts.path != expected:
                return "Gemini endpoint must match the configured model and approved generateContent path."
        elif parts.path != self._defaults["path"]:
            return "Configured endpoint path is not approved for this provider."
        if self.name != "gemini" and not re.fullmatch(r"[A-Za-z0-9._/:-]+", self.model):
            return "Configured model name is invalid."
        if self.name == "openrouter" and not (self.model == "openrouter/free" or self.model.endswith(":free")):
            return "OpenRouter is restricted to explicitly free models."
        return ""

    def _now(self) -> float:
        try:
            value = float(self._clock())
            return value if math.isfinite(value) else time.time()
        except (TypeError, ValueError, OverflowError):
            return time.time()

    def _new_ledger(self, now: float) -> dict[str, Any]:
        return {
            "version": 1,
            "provider": self.name,
            "created_utc": _utc_iso(now),
            "updated_utc": _utc_iso(now),
            "run_started_epoch": now,
            "deadline_epoch": now + self._requested_limits["provider_deadline_seconds"],
            "effective_local_caps": dict(self._requested_limits),
            "request_attempts": 0,
            "reserved_token_upper_bound": 0,
            "actual_usage_tokens": 0,
            "last_request_started_epoch": None,
            "next_allowed_epoch": 0.0,
            "cooldown_until_epoch": 0.0,
            "cooldown_kind": None,
            "blocked_status": None,
            "attempt_receipts": [],
            "calls": {},
        }

    def _read_ledger(self, now: float) -> dict[str, Any] | None:
        if not self.ledger_path.exists():
            return self._new_ledger(now)
        try:
            state = json.loads(self.ledger_path.read_text(encoding="utf-8"))
            if (
                not isinstance(state, dict)
                or state.get("version") != 1
                or state.get("provider") != self.name
                or not isinstance(state.get("effective_local_caps"), dict)
                or not isinstance(state.get("calls"), dict)
                or not isinstance(state.get("attempt_receipts"), list)
                or not isinstance(state.get("request_attempts"), int)
                or not isinstance(state.get("reserved_token_upper_bound"), int)
            ):
                return None
            # A resumed run may tighten a cap, but cannot raise one or extend its
            # original deadline by changing configuration.
            old = state["effective_local_caps"]
            if self._invocation_deadline is not None and state.get("blocked_status") in {
                "UNKNOWN_429_STOPPED", "RATE_LIMITED_MINUTE", "HTTP_500", "HTTP_502", "HTTP_503",
                "HTTP_504", "REQUEST_ERROR", "REQUEST_OUTCOME_UNKNOWN", "KEY_MISSING",
            } and _safe_number(state.get("blocked_epoch"), 0) < self._invocation_started:
                # Fresh authorized invocation; shared quota ledger retains any cooldown.
                state["blocked_status"] = None
            for key, requested in self._requested_limits.items():
                if key not in old:
                    old[key] = requested
                elif key == "min_interval_seconds":
                    old[key] = max(_safe_number(old[key], requested), requested)
                else:
                    bounded = min(_safe_number(old[key], requested), requested)
                    old[key] = int(bounded) if key in {
                        "max_requests", "max_attempts_per_call", "max_input_chars",
                        "max_output_tokens", "max_total_tokens",
                    } else bounded
            return state
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError):
            return None

    def _write_ledger(self, state: dict[str, Any], now: float) -> None:
        state["updated_utc"] = _utc_iso(now)
        fd, temp_name = tempfile.mkstemp(prefix=f".{self.ledger_path.name}.", suffix=".tmp", dir=self.output_directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(state, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.ledger_path)
            try:
                dir_fd = os.open(self.output_directory, os.O_DIRECTORY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except (AttributeError, OSError):
                pass
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass

    @contextmanager
    def _locked_ledger(self) -> Iterator[dict[str, Any] | None]:
        key = str(self.ledger_path.resolve())
        with _THREAD_LOCKS_GUARD:
            thread_lock = _THREAD_LOCKS.setdefault(key, threading.RLock())
        with thread_lock:
            self._lock_path.touch(exist_ok=True)
            with self._lock_path.open("r+") as lock_file:
                try:
                    import fcntl

                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
                except ImportError:
                    fcntl = None  # type: ignore[assignment]
                now = self._now()
                state = self._read_ledger(now)
                yield state
                if state is not None:
                    self._write_ledger(state, self._now())
                if fcntl is not None:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    @staticmethod
    def _fingerprint(label: str, prompt: str) -> str:
        return hashlib.sha256((label + "\0" + prompt).encode("utf-8")).hexdigest()

    @staticmethod
    def _clean_label(label: Any) -> str:
        return re.sub(r"[^A-Za-z0-9_.:-]+", "_", str(label or "call"))[:100] or "call"

    @staticmethod
    def _response(
        status: str,
        *,
        text: str = "",
        usage: dict[str, int] | None = None,
        seconds: float = 0.0,
        attempts: int = 0,
        rate_limits: dict[str, str] | None = None,
        error: str = "",
        **extra: Any,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "status": status,
            "text": text,
            "usage": usage or {},
            "seconds": round(max(0.0, seconds), 3),
            "attempts": attempts,
            "rate_limits": rate_limits or {},
        }
        if error:
            result["error"] = error
        result.update(extra)
        return result

    def _cached_result(self, response: dict[str, Any]) -> dict[str, Any]:
        result = dict(response)
        result["attempts"] = 0
        result["seconds"] = 0.0
        result["resumed"] = True
        return result

    def _payload(self, prompt: str, caps: dict[str, Any]) -> dict[str, Any]:
        if self.name == "gemini":
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "maxOutputTokens": caps["max_output_tokens"],
                    "temperature": 0.2,
                },
            }
            return payload
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
            "stream": False,
            "response_format": {"type": "json_object"},
        }
        if self.name == "groq":
            payload["max_completion_tokens"] = caps["max_output_tokens"]
        else:
            payload["max_tokens"] = caps["max_output_tokens"]
        if self.model in {"openai/gpt-oss-20b", "openai/gpt-oss-120b"}:
            payload["reasoning_effort"] = "low"
        return payload

    def _extract_success(self, raw: Any) -> tuple[str, dict[str, int], str, str]:
        if not isinstance(raw, dict):
            return "MALFORMED_RESPONSE", {}, "", "Provider returned an unexpected JSON structure."
        if self.name == "gemini":
            usage = _usage_summary(raw.get("usageMetadata"), self.name)
            feedback = raw.get("promptFeedback")
            if isinstance(feedback, dict) and feedback.get("blockReason"):
                return "CONTENT_FILTERED", usage, "", "Provider blocked the prompt."
            candidates = raw.get("candidates")
            if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
                return "MALFORMED_RESPONSE", usage, "", "Provider response did not include a candidate."
            candidate = candidates[0]
            finish_reason = str(candidate.get("finishReason") or "")
            content = candidate.get("content")
            parts = content.get("parts", []) if isinstance(content, dict) else []
            text = "\n".join(
                part.get("text", "")
                for part in parts
                if isinstance(part, dict) and isinstance(part.get("text"), str) and not part.get("thought")
            ).strip() if isinstance(parts, list) else ""
            if finish_reason.upper() in {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT"}:
                return "CONTENT_FILTERED", usage, "", "Provider blocked the generated response."
            if not text:
                return "EMPTY_RESPONSE", usage, "", "Provider returned no text."
            if finish_reason.upper() == "MAX_TOKENS":
                return "OUTPUT_TRUNCATED", usage, text, "Provider stopped at the output token limit."
            return "OK", usage, text, ""

        usage = _usage_summary(raw.get("usage"), self.name)
        choices = raw.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            return "MALFORMED_RESPONSE", usage, "", "Provider response did not include a choice."
        choice = choices[0]
        finish_reason = str(choice.get("finish_reason") or "")
        message = choice.get("message")
        if not isinstance(message, dict):
            return "MALFORMED_RESPONSE", usage, "", "Provider response did not include a message."
        if message.get("refusal"):
            return "CONTENT_FILTERED", usage, "", "Provider refused the prompt."
        text = _text_content(message.get("content"))
        if finish_reason.lower() in {"content_filter", "safety"}:
            return "CONTENT_FILTERED", usage, "", "Provider blocked the generated response."
        if not text:
            return "EMPTY_RESPONSE", usage, "", "Provider returned no text."
        if finish_reason.lower() in {"length", "max_tokens"}:
            return "OUTPUT_TRUNCATED", usage, text, "Provider stopped at the output token limit."
        return "OK", usage, text, ""

    def _http_attempt(self, prompt: str, caps: dict[str, Any], secret: str, timeout: float) -> dict[str, Any]:
        payload = self._payload(prompt, caps)
        if self.name == "gemini":
            headers = {"x-goog-api-key": secret, "Content-Type": "application/json"}
        else:
            headers = {"Authorization": "Bearer " + secret, "Content-Type": "application/json"}
        try:
            response = self._session.post(
                self.endpoint,
                headers=headers,
                json=payload,
                timeout=max(0.1, min(float(timeout), 180.0)),
                allow_redirects=False,
            )
        except requests.exceptions.Timeout as exc:
            return {
                "status": "REQUEST_OUTCOME_UNKNOWN",
                "usage": {},
                "text": "",
                "error": _redact(exc, secret),
                "rate_limits": {},
                "http_status": None,
                "retry_kind": "NONE",
                "retry_delay": None,
            }
        except requests.exceptions.RequestException as exc:
            return {
                "status": "REQUEST_ERROR",
                "usage": {},
                "text": "",
                "error": _redact(exc, secret),
                "rate_limits": {},
                "http_status": None,
                "retry_kind": "NONE",
                "retry_delay": None,
            }
        except Exception as exc:
            return {
                "status": "REQUEST_ERROR",
                "usage": {},
                "text": "",
                "error": _redact(exc, secret),
                "rate_limits": {},
                "http_status": None,
                "retry_kind": "NONE",
                "retry_delay": None,
            }

        now = self._now()
        status_code = getattr(response, "status_code", None)
        rate_limits = _safe_rate_headers(getattr(response, "headers", {}), secret)
        if not isinstance(status_code, int):
            return {
                "status": "MALFORMED_RESPONSE",
                "usage": {},
                "text": "",
                "error": "HTTP response did not include a valid status code.",
                "rate_limits": rate_limits,
                "http_status": None,
                "retry_kind": "NONE",
                "retry_delay": None,
            }

        if self.name == "nvidia" and status_code == 202:
            # Accept only a UUID from documented request ID locations. Never
            # accept a provider supplied polling URL.
            pending_id = _header(getattr(response, "headers", {}), "nvcf-reqid")
            if not pending_id:
                try:
                    body = response.json()
                    pending_id = (body.get("requestId") or body.get("reqId") or body.get("request_id")) if isinstance(body, dict) else None
                except (ValueError, TypeError):
                    pending_id = None
            try:
                pending_id = str(uuid.UUID(str(pending_id))) if pending_id else None
            except (ValueError, TypeError, AttributeError):
                pending_id = None
            return {
                "status": "NVIDIA_PENDING" if pending_id else "NVIDIA_PENDING_UNSUPPORTED",
                "usage": {},
                "text": "",
                "error": "NVIDIA returned a pending result." if pending_id else "NVIDIA returned a pending result without a valid request ID.",
                "rate_limits": rate_limits,
                "http_status": status_code,
                "retry_kind": "NONE",
                "retry_delay": None,
                "pending_id": pending_id,
            }

        if 200 <= status_code < 300:
            try:
                raw = response.json()
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                return {
                    "status": "MALFORMED_RESPONSE",
                    "usage": {},
                    "text": "",
                    "error": _redact(exc, secret) or "Provider response was not valid JSON.",
                    "rate_limits": rate_limits,
                    "http_status": status_code,
                    "retry_kind": "NONE",
                    "retry_delay": None,
                }
            status, usage, text, error = self._extract_success(raw)
            return {
                "status": status,
                "usage": usage,
                "text": _redact(text, secret, limit=100000),
                "error": _redact(error, secret),
                "rate_limits": rate_limits,
                "http_status": status_code,
                "finish_reason": self._finish_reason(raw),
                "retry_kind": "NONE",
                "retry_delay": None,
            }

        provider_error_code = ""
        try:
            body = response.json()
            error_obj = body.get("error", {}) if isinstance(body, dict) else {}
            raw_code = error_obj.get("code", "") if isinstance(error_obj, dict) else ""
            if isinstance(raw_code, str) and re.fullmatch(r"[a-zA-Z0-9_]{1,80}", raw_code):
                provider_error_code = raw_code
            details = error_obj.get("details", []) if isinstance(error_obj, dict) else []
            for detail in details if isinstance(details, list) else []:
                if isinstance(detail, dict) and detail.get("reason") == "API_KEY_INVALID":
                    provider_error_code = "API_KEY_INVALID"
            error_text = json.dumps(body, ensure_ascii=False)
        except Exception:
            try:
                error_text = str(response.text)
            except Exception:
                error_text = "Provider returned an HTTP error."
        error_text = _redact(error_text, secret)
        status = f"HTTP_{status_code}"
        retry_kind = "NONE"
        retry_delay = None
        quota_scope = None
        if status_code == 429:
            quota_scope, wait = _classify_429(error_text, rate_limits, now)
            if quota_scope == "DAILY":
                status = "DAILY_TOKEN_QUOTA_EXHAUSTED"
            elif quota_scope == "MINUTE":
                status = "RATE_LIMITED_MINUTE"
                retry_kind = "MINUTE"
                retry_delay = wait if wait is not None else 60.0
            else:
                status = "UNKNOWN_429_STOPPED"
        elif status_code in {500, 502, 503, 504}:
            status = f"HTTP_{status_code}"
            retry_kind = "TRANSIENT"
            retry_delay = _duration_seconds(_header(rate_limits, "retry-after"), now=now)
            if retry_delay is None:
                retry_delay = 8.0

        return {
            "status": status,
            "usage": {},
            "text": "",
            "error": error_text,
            "rate_limits": rate_limits,
            "http_status": status_code,
            "retry_kind": retry_kind,
            "retry_delay": retry_delay,
            "quota_scope": quota_scope,
            "provider_error_code": provider_error_code,
        }

    def _poll_nvidia(self, pending_id: str, secret: str, deadline: float) -> tuple[dict[str, Any], int]:
        """Poll a known NVIDIA invocation with every GET reserved durably.

        The original POST remains in flight until this returns, so a crash or
        unknown outcome cannot silently cause that POST to be repeated.
        """
        try:
            pending_id = str(uuid.UUID(str(pending_id)))
        except (ValueError, TypeError, AttributeError):
            return {"status": "NVIDIA_PENDING_UNSUPPORTED", "error": "Invalid NVIDIA request ID.", "retry_kind": "NONE", "http_status": 202}, 0
        url = f"https://integrate.api.nvidia.com/v1/status/{pending_id}"
        polls = 0
        last_headers = {}
        for _ in range(3):
            while True:
                now = self._now()
                with self._locked_ledger() as state:
                    if state is None:
                        return {"status": "USAGE_LEDGER_INVALID", "error": "Cannot reserve a poll.", "retry_kind": "NONE", "rate_limits": last_headers}, polls
                    caps = state["effective_local_caps"]
                    deadline = min(deadline, _safe_number(state.get("deadline_epoch"), deadline))
                    if now >= deadline:
                        return {"status": "NVIDIA_PENDING_TIMEOUT", "error": "Polling deadline reached.", "retry_kind": "NONE", "rate_limits": last_headers}, polls
                    if state["request_attempts"] >= caps["max_requests"]:
                        return {"status": "REQUEST_BUDGET_EXHAUSTED", "error": "No request budget remains for NVIDIA polling.", "retry_kind": "NONE", "rate_limits": last_headers}, polls
                    wait = max(0.0, _safe_number(state.get("next_allowed_epoch"), 0.0) - now,
                               _safe_number(state.get("cooldown_until_epoch"), 0.0) - now)
                    if wait <= 0:
                        poll_id = uuid.uuid4().hex
                        state["request_attempts"] += 1
                        state["last_request_started_epoch"] = now
                        state["next_allowed_epoch"] = now + max(1.0, caps["min_interval_seconds"])
                        state["attempt_receipts"].append({"attempt_id": poll_id, "method": "GET", "label": "nvidia_pending_poll", "started_utc": _utc_iso(now), "started_epoch": now, "status": "IN_FLIGHT", "reserved_tokens": 0, "rate_limits": {}, "usage": {}})
                        break
                if wait >= max(0.0, deadline - self._now()):
                    return {"status": "NVIDIA_PENDING_TIMEOUT", "error": "Polling wait exceeds the deadline.", "retry_kind": "NONE", "rate_limits": last_headers}, polls
                self._sleep(wait)
            polls += 1
            try:
                response = self._session.get(url, headers={"Authorization": "Bearer " + secret, "Content-Type": "application/json"}, timeout=max(0.1, min(30.0, deadline - self._now())), allow_redirects=False)
                code = getattr(response, "status_code", None)
                last_headers = _safe_rate_headers(getattr(response, "headers", {}), secret)
                if code == 200:
                    raw = response.json()
                    status, usage, text, error = self._extract_success(raw)
                    result = {"status": status, "usage": usage, "text": _redact(text, secret, limit=100000), "error": _redact(error, secret), "http_status": code, "finish_reason": self._finish_reason(raw), "rate_limits": last_headers, "retry_kind": "NONE"}
                elif code == 202:
                    result = {"status": "NVIDIA_PENDING", "usage": {}, "text": "", "error": "NVIDIA result remains pending.", "http_status": code, "rate_limits": last_headers, "retry_kind": "NONE"}
                else:
                    result = {"status": "UNKNOWN_429_STOPPED" if code == 429 else f"NVIDIA_POLL_HTTP_{code}", "usage": {}, "text": "", "error": "NVIDIA poll did not return a completed result.", "http_status": code, "rate_limits": last_headers, "retry_kind": "NONE"}
            except Exception as exc:
                result = {"status": "NVIDIA_POLL_OUTCOME_UNKNOWN", "usage": {}, "text": "", "error": _redact(exc, secret), "http_status": None, "rate_limits": last_headers, "retry_kind": "NONE"}
            with self._locked_ledger() as state:
                if state is None:
                    return {"status": "USAGE_LEDGER_INVALID", "error": "Poll result could not be recorded.", "retry_kind": "NONE", "rate_limits": last_headers}, polls
                receipt = next((row for row in reversed(state["attempt_receipts"]) if row.get("attempt_id") == poll_id), None)
                if receipt is None:
                    return {"status": "USAGE_LEDGER_INVALID", "error": "Poll reservation is missing.", "retry_kind": "NONE", "rate_limits": last_headers}, polls
                receipt.update(status=result["status"], http_status=result.get("http_status"), rate_limits=last_headers, seconds=round(max(0.0, self._now() - receipt["started_epoch"]), 3))
            if result["status"] != "NVIDIA_PENDING":
                return result, polls
        return {"status": "NVIDIA_PENDING_POLL_LIMIT", "usage": {}, "text": "", "error": "NVIDIA remained pending after three polls.", "http_status": 202, "rate_limits": last_headers, "retry_kind": "NONE"}, polls

    def _finish_reason(self, raw: dict[str, Any]) -> str:
        if self.name == "gemini":
            candidates = raw.get("candidates")
            if isinstance(candidates, list) and candidates and isinstance(candidates[0], dict):
                return str(candidates[0].get("finishReason") or "")[:80]
            return ""
        choices = raw.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            return str(choices[0].get("finish_reason") or "")[:80]
        return ""

    def _store_attempt_result(
        self,
        fingerprint: str,
        attempt_id: str,
        attempt_result: dict[str, Any],
        call_attempt_count: int,
    ) -> tuple[dict[str, Any] | None, bool]:
        """Save the response. Return (cached final response, may_retry)."""
        now = self._now()
        with self._locked_ledger() as state:
            if state is None:
                return None, False
            receipt = next(
                (item for item in reversed(state["attempt_receipts"]) if item.get("attempt_id") == attempt_id),
                None,
            )
            if receipt is None:
                return None, False
            receipt.update(
                status=attempt_result["status"],
                http_status=attempt_result.get("http_status"),
                seconds=round(max(0.0, now - receipt.get("started_epoch", now)), 3),
                usage=attempt_result.get("usage", {}),
                rate_limits=attempt_result.get("rate_limits", {}),
                error=attempt_result.get("error", ""),
                finish_reason=attempt_result.get("finish_reason", ""),
                reserved_tokens=receipt.get("reserved_tokens", 0),
            )
            state["actual_usage_tokens"] += _usage_total(attempt_result.get("usage", {}))
            call = state["calls"].get(fingerprint)
            if not isinstance(call, dict):
                return None, False
            call["last_status"] = attempt_result["status"]
            call["state"] = "retryable" if attempt_result.get("retry_kind") in {"MINUTE", "TRANSIENT"} else "finished"
            call["last_result"] = {
                "status": attempt_result["status"],
                "text": attempt_result.get("text", ""),
                "usage": attempt_result.get("usage", {}),
                "rate_limits": attempt_result.get("rate_limits", {}),
                "error": attempt_result.get("error", ""),
                "http_status": attempt_result.get("http_status"),
                "finish_reason": attempt_result.get("finish_reason", ""),
            }
            retry_kind = attempt_result.get("retry_kind")
            retry_delay = attempt_result.get("retry_delay")
            retryable = retry_kind in {"MINUTE", "TRANSIENT"}
            if retry_kind in {"MINUTE", "TRANSIENT"} and retry_delay is not None:
                state["cooldown_until_epoch"] = max(
                    _safe_number(state.get("cooldown_until_epoch"), 0.0), now + float(retry_delay)
                )
                state["cooldown_kind"] = retry_kind
            if attempt_result["status"] == "DAILY_TOKEN_QUOTA_EXHAUSTED":
                state["blocked_status"] = "DAILY_TOKEN_QUOTA_EXHAUSTED"
                state["blocked_at_utc"] = _utc_iso(now)
                call["state"] = "finished"
                retryable = False
            elif attempt_result["status"] == "UNKNOWN_429_STOPPED":
                state["blocked_status"] = "UNKNOWN_429_STOPPED"
                state["blocked_at_utc"] = _utc_iso(now)
                call["state"] = "finished"
                retryable = False
            elif attempt_result.get("http_status") in {401, 402, 403} or (
                self._stop_on_http_error and (attempt_result.get("http_status") or 0) >= 300
                and not _request_specific_http_error(self.name, attempt_result)
            ) or (
                self._stop_on_http_error and attempt_result["status"] in {
                    "REQUEST_ERROR", "REQUEST_OUTCOME_UNKNOWN",
                }
            ):
                state["blocked_status"] = attempt_result["status"]
                state["blocked_at_utc"] = _utc_iso(now)
                call["state"] = "finished"
                retryable = False
            if not retryable or call_attempt_count >= state["effective_local_caps"]["max_attempts_per_call"]:
                if state.get("blocked_status"):
                    state["blocked_epoch"] = now
                call["state"] = "finished"
                call["response"] = {
                    "status": attempt_result["status"],
                    "text": attempt_result.get("text", ""),
                    "usage": attempt_result.get("usage", {}),
                    "rate_limits": attempt_result.get("rate_limits", {}),
                    "error": attempt_result.get("error", ""),
                    "http_status": attempt_result.get("http_status"),
                    "finish_reason": attempt_result.get("finish_reason", ""),
                    "provider_paused": bool(state.get("blocked_status")),
                }
                retryable = False
            return call.get("response") if not retryable else None, retryable

    def call(self, prompt: str, label: str, *, output_tokens: int | None = None) -> dict:
        """Fail closed on local bookkeeping errors instead of breaking a run."""
        try:
            return self._call(prompt, label, output_tokens=output_tokens)
        except Exception as exc:
            return self._response(
                "ADAPTER_ERROR",
                error=_redact(f"{type(exc).__name__}: {exc}"),
            )

    def _call(self, prompt: str, label: str, *, output_tokens: int | None = None) -> dict:
        """Call one provider with text-only input and durable local limits."""
        started = self._now()
        if self._configuration_error:
            return self._response("CONFIGURATION_ERROR", error=self._configuration_error)
        if not isinstance(prompt, str):
            return self._response("INVALID_INPUT", error="Prompt must be text.")
        clean_label = self._clean_label(label)
        prompt_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        fingerprint = self._fingerprint(clean_label, prompt)
        max_input_chars = self._requested_limits["max_input_chars"]
        if len(prompt) > max_input_chars:
            return self._response(
                "INPUT_TOO_LARGE",
                error=f"Prompt exceeds the local {max_input_chars} character limit.",
            )
        input_reservation = len(prompt.encode("utf-8"))
        requested_output = min(self._requested_limits["max_output_tokens"],
                               _safe_int(output_tokens, self._requested_limits["max_output_tokens"], 1))
        attempt_reservation = input_reservation + requested_output
        if attempt_reservation > self._requested_limits["max_total_tokens"]:
            return self._response("TOKEN_BUDGET_EXHAUSTED", error="Worst-case request reservation exceeds the local token cap.")

        attempts_this_call = 0
        latest_rate_limits: dict[str, str] = {}
        latest_error = ""
        latest_status = ""
        retry_after_seconds: float | None = None
        while True:
            now = self._now()
            wait_seconds = 0.0
            reserve_info: dict[str, Any] | None = None
            with self._locked_ledger() as state:
                if state is None:
                    return self._response(
                        "USAGE_LEDGER_INVALID",
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        error="Provider usage ledger is unreadable; calls are blocked to preserve the budget.",
                    )
                caps = state["effective_local_caps"]
                caps = {**caps, "max_output_tokens": min(requested_output, caps["max_output_tokens"])}
                attempt_reservation = input_reservation + caps["max_output_tokens"]
                call = state["calls"].get(fingerprint)
                if isinstance(call, dict):
                    saved_response = call.get("response")
                    if isinstance(saved_response, dict):
                        return self._cached_result(saved_response)
                    if call.get("state") == "in_flight" and attempts_this_call == 0:
                        return self._response(
                            "INTERRUPTED_REQUEST_OUTCOME_UNKNOWN",
                            seconds=self._now() - started,
                            error="A prior HTTP attempt has no saved response; it will not be repeated.",
                        )
                blocked = state.get("blocked_status")
                if blocked:
                    error = (
                        "Provider daily quota was exhausted; no more calls are allowed in this run."
                        if blocked == "DAILY_TOKEN_QUOTA_EXHAUSTED"
                        else "The provider stopped after an HTTP error response."
                    )
                    return self._response(
                        str(blocked),
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        rate_limits=latest_rate_limits,
                        error=error,
                        provider_paused=True,
                    )

                deadline = self._deadline(state, now)
                remaining = deadline - now
                if remaining <= 0:
                    return self._response(
                        "PROVIDER_TIME_BUDGET_EXHAUSTED",
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        rate_limits=latest_rate_limits,
                        error="The persisted provider time budget has expired.",
                    )
                if state["request_attempts"] >= caps["max_requests"]:
                    return self._response(
                        "REQUEST_BUDGET_EXHAUSTED",
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        rate_limits=latest_rate_limits,
                        error="The local provider HTTP attempt cap has been reached.",
                    )
                if state["reserved_token_upper_bound"] + attempt_reservation > caps["max_total_tokens"]:
                    return self._response(
                        "TOKEN_BUDGET_EXHAUSTED",
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        rate_limits=latest_rate_limits,
                        error="The local worst-case token reservation cap has been reached.",
                    )

                call = state["calls"].setdefault(
                    fingerprint,
                    {
                        "label": clean_label,
                        "prompt_sha256": prompt_hash,
                        "attempt_count": 0,
                        "state": "ready",
                    },
                )
                if call.get("attempt_count", 0) >= caps["max_attempts_per_call"]:
                    last_result = call.get("last_result", {})
                    return self._response(
                        str(last_result.get("status") or "ATTEMPT_LIMIT_REACHED"),
                        text=str(last_result.get("text") or ""),
                        usage=last_result.get("usage", {}),
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        rate_limits=last_result.get("rate_limits", latest_rate_limits),
                        error=str(last_result.get("error") or "Per-call attempt limit reached."),
                        http_status=last_result.get("http_status"),
                    )

                cooldown_until = _safe_number(state.get("cooldown_until_epoch"), 0.0)
                next_allowed = _safe_number(state.get("next_allowed_epoch"), 0.0)
                wait_seconds = max(0.0, cooldown_until - now, next_allowed - now)
                if wait_seconds <= 0:
                    secret = os.environ.get(self.key_env, "")
                    if not secret:
                        return self._response(
                            "KEY_MISSING", seconds=self._now() - started,
                            attempts=attempts_this_call,
                            error=f"Environment variable {self.key_env} is not configured.",
                        )
                    reservation = None
                    if self._before_attempt is not None:
                        denied, reservation = self._before_attempt(attempt_reservation, deadline)
                        if denied:
                            return self._response(
                                denied, seconds=self._now() - started,
                                attempts=attempts_this_call, provider_paused=True,
                            )
                    now = self._now()
                    call["attempt_count"] = int(call.get("attempt_count", 0)) + 1
                    call["state"] = "in_flight"
                    call["last_attempt_epoch"] = now
                    state["request_attempts"] += 1
                    state["reserved_token_upper_bound"] += attempt_reservation
                    state["last_request_started_epoch"] = now
                    state["next_allowed_epoch"] = now + caps["min_interval_seconds"]
                    attempt_id = uuid.uuid4().hex
                    state["attempt_receipts"].append(
                        {
                            "attempt_id": attempt_id,
                            "label": clean_label,
                            "attempt": call["attempt_count"],
                            "started_utc": _utc_iso(now),
                            "started_epoch": now,
                            "status": "IN_FLIGHT",
                            "reserved_tokens": attempt_reservation,
                            "rate_limits": {},
                            "usage": {},
                        }
                    )
                    reserve_info = {
                        "attempt_id": attempt_id,
                        "call_attempt": call["attempt_count"],
                        "caps": dict(caps),
                        "deadline": deadline,
                        "reservation": reservation,
                    }
                else:
                    retry_after_seconds = wait_seconds

            if reserve_info is None:
                now = self._now()
                remaining = reserve_info["deadline"] - now if reserve_info else self._remaining_deadline()
                if wait_seconds > max(0.0, remaining - 0.1):
                    status = "RATE_LIMITED_MINUTE" if self._last_cooldown_kind() == "MINUTE" else "PACING_WAIT_EXCEEDS_BUDGET"
                    return self._response(
                        status,
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        rate_limits=latest_rate_limits,
                        error="Required provider wait exceeds the remaining bounded time budget.",
                        retry_after_seconds=round(wait_seconds, 3),
                    )
                try:
                    self._sleep(wait_seconds)
                except Exception as exc:
                    return self._response(
                        "WAIT_ERROR",
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        error=_redact(exc),
                    )
                continue

            timeout = min(
                reserve_info["caps"]["timeout_seconds"],
                max(0.1, reserve_info["deadline"] - self._now()),
            )
            attempt_result = self._http_attempt(prompt, reserve_info["caps"], secret, timeout)
            attempts_this_call += 1
            if self.name == "nvidia" and attempt_result.get("status") == "NVIDIA_PENDING":
                attempt_result, poll_count = self._poll_nvidia(attempt_result["pending_id"], secret, reserve_info["deadline"])
                attempts_this_call += poll_count
            latest_rate_limits = attempt_result.get("rate_limits", {})
            latest_error = attempt_result.get("error", "")
            latest_status = attempt_result.get("status", "UNKNOWN")
            stored, may_retry = self._store_attempt_result(
                fingerprint,
                reserve_info["attempt_id"],
                attempt_result,
                reserve_info["call_attempt"],
            )
            if self._after_attempt is not None:
                self._after_attempt(reserve_info["reservation"], attempt_result)
            if stored is None and self.ledger_path.exists() is False:
                return self._response(
                    "USAGE_LEDGER_INVALID",
                    seconds=self._now() - started,
                    attempts=attempts_this_call,
                    rate_limits=latest_rate_limits,
                    error="Provider response could not be saved to its usage ledger.",
                )
            if not may_retry:
                if stored is None:
                    return self._response(
                        "USAGE_LEDGER_INVALID",
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        rate_limits=latest_rate_limits,
                        error="Provider response could not be saved to its usage ledger.",
                    )
                response = dict(stored)
                response["seconds"] = self._now() - started
                response["attempts"] = attempts_this_call
                return response

            retry_after_seconds = attempt_result.get("retry_delay")
            now = self._now()
            with self._locked_ledger() as state:
                if state is None:
                    return self._response(
                        "USAGE_LEDGER_INVALID",
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        rate_limits=latest_rate_limits,
                        error="Provider usage ledger is unreadable; retry is blocked.",
                    )
                call = state["calls"].get(fingerprint, {})
                call_attempt_count = int(call.get("attempt_count", 0)) if isinstance(call, dict) else 0
                remaining = _safe_number(state.get("deadline_epoch"), now) - now
                if call_attempt_count >= state["effective_local_caps"]["max_attempts_per_call"]:
                    call["state"] = "finished"
                    call["response"] = {
                        "status": latest_status,
                        "text": attempt_result.get("text", ""),
                        "usage": attempt_result.get("usage", {}),
                        "rate_limits": latest_rate_limits,
                        "error": latest_error,
                        "http_status": attempt_result.get("http_status"),
                    }
                    return self._response(
                        latest_status,
                        text=attempt_result.get("text", ""),
                        usage=attempt_result.get("usage", {}),
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        rate_limits=latest_rate_limits,
                        error=latest_error,
                        http_status=attempt_result.get("http_status"),
                    )
                if retry_after_seconds is None:
                    retry_after_seconds = 8.0
                if retry_after_seconds > max(0.0, remaining - 0.1):
                    return self._response(
                        latest_status,
                        text=attempt_result.get("text", ""),
                        usage=attempt_result.get("usage", {}),
                        seconds=self._now() - started,
                        attempts=attempts_this_call,
                        rate_limits=latest_rate_limits,
                        error=latest_error or "Retry wait exceeds the remaining provider time budget.",
                        http_status=attempt_result.get("http_status"),
                        retry_after_seconds=round(retry_after_seconds, 3),
                    )
            try:
                self._sleep(retry_after_seconds)
            except Exception as exc:
                return self._response(
                    "WAIT_ERROR",
                    seconds=self._now() - started,
                    attempts=attempts_this_call,
                    rate_limits=latest_rate_limits,
                    error=_redact(exc),
                )

    def _remaining_deadline(self) -> float:
        with self._locked_ledger() as state:
            if state is None:
                return 0.0
            return max(0.0, self._deadline(state, self._now()) - self._now())

    def _deadline(self, state, now):
        return (_safe_number(state.get("deadline_epoch"), now) if self._invocation_deadline is None
                else self._invocation_deadline)

    def _last_cooldown_kind(self) -> str | None:
        with self._locked_ledger() as state:
            if state is None:
                return None
            return state.get("cooldown_kind")

    def _undo_unstarted_attempt(self, fingerprint: str, attempt_id: str, reservation: int) -> None:
        with self._locked_ledger() as state:
            if state is None:
                return
            receipt = next(
                (item for item in reversed(state["attempt_receipts"]) if item.get("attempt_id") == attempt_id),
                None,
            )
            if receipt is None or receipt.get("status") != "IN_FLIGHT":
                return
            state["request_attempts"] = max(0, state["request_attempts"] - 1)
            state["reserved_token_upper_bound"] = max(
                0, state["reserved_token_upper_bound"] - reservation
            )
            state["attempt_receipts"].remove(receipt)
            call = state["calls"].get(fingerprint)
            if isinstance(call, dict):
                call["attempt_count"] = max(0, int(call.get("attempt_count", 0)) - 1)
                call["state"] = "ready"
                call.pop("last_attempt_epoch", None)
