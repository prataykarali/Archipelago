"""Resilient HTTP client with per-provider rate limits, Retry-After, backoff, TTL cache, and circuit breaker."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
import hashlib
import inspect
import json
import random
import threading
import time
from typing import Any

import requests

DEFAULT_MIN_INTERVALS: dict[str, float] = {
    "openalex": 0.10,
    "crossref": 0.10,
    "semantic_scholar": 0.50,
    "arxiv": 1.00,
    "dblp": 0.50,
    "openaire": 0.20,
    "datacite": 0.15,
    "europe_pmc": 0.15,
    "pubmed": 0.35,
    "orcid": 0.25,
    "opencitations": 0.20,
    "google_research": 0.50,
    "doaj": 0.25,
    "core": 0.30,
    "scimago": 0.30,
    "scopus": 0.30,
    "clarivate": 0.50,
    "oai_pmh": 0.40,
    "answerthis": 0.50,
    "opac": 0.30,
    "iemcrp": 0.30,
}

DEFAULT_INTERVAL_SECONDS = 0.15
DEFAULT_TIMEOUT_SECONDS = 15
DEFAULT_TTL_SECONDS = 900.0
DEFAULT_MAX_RETRIES = 2
MAX_CACHE_ENTRIES = 2048
MAX_RETRY_AFTER_SECONDS = 5.0
MIN_RETRY_AFTER_SECONDS = 0.2
BACKOFF_BASE_SECONDS = 0.4
RETRY_BACKOFF_BASE_SECONDS = 0.5
BACKOFF_CAP_SECONDS = 4.0
BACKOFF_EXPONENT_BASE = 2
JITTER_MIN_SECONDS = 0.05
JITTER_MAX_SECONDS = 0.25
CIRCUIT_FAILURE_THRESHOLD = 3
CIRCUIT_COOLDOWN_SECONDS = 60.0
HTTP_OK_MIN = 200
HTTP_OK_MAX = 400
HTTP_TOO_MANY_REQUESTS = 429
HTTP_SERVER_ERROR_MIN = 500


@dataclass
class CacheEntry:
    """Bounded TTL cache record for an upstream HTTP response."""

    expires_at: float
    status_code: int
    content: bytes
    headers: dict[str, str]


@dataclass
class CircuitState:
    """Per-provider failure counter and cooldown deadline."""

    consecutive_failures: int = 0
    open_until: float = 0.0
    last_reason: str | None = None


def _session_accepts_kwarg(session: Any, name: str) -> bool:
    """Check whether a custom mock session's .get method accepts a keyword argument."""
    get_fn = getattr(session, "get", None)
    if get_fn is None:
        return False
    try:
        sig = inspect.signature(get_fn)
    except (TypeError, ValueError):
        return True
    for param in sig.parameters.values():
        if param.kind == inspect.Parameter.VAR_KEYWORD:
            return True
    return name in sig.parameters


class ProviderReliabilityClient:
    """Thread-safe per-provider rate limiter, bounded TTL cache, retries, and circuit breaker."""

    def __init__(self, max_cache_entries: int = MAX_CACHE_ENTRIES) -> None:
        self._lock = threading.Lock()
        self._last_request_at: dict[str, float] = {}
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._max_cache_entries = max(1, max_cache_entries)
        self._circuits: dict[str, CircuitState] = {}

    def clear_cache(self) -> None:
        """Clear all cached responses and circuit-breaker states."""
        with self._lock:
            self._cache.clear()
            self._circuits.clear()

    def cache_size(self) -> int:
        """Return current cached response count."""
        with self._lock:
            return len(self._cache)

    def _cache_key(self, provider: str, url: str, params: dict[str, Any] | None) -> str:
        payload = json.dumps(
            {"p": provider, "u": url, "q": params or {}}, sort_keys=True, default=str
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _store_cache(self, key: str, entry: CacheEntry) -> None:
        with self._lock:
            now = time.monotonic()
            expired_keys = [k for k, v in self._cache.items() if v.expires_at <= now]
            for k in expired_keys:
                self._cache.pop(k, None)
            if key in self._cache:
                self._cache.move_to_end(key)
            self._cache[key] = entry
            while len(self._cache) > self._max_cache_entries:
                self._cache.popitem(last=False)

    def _wait_for_slot(self, provider: str) -> None:
        interval = DEFAULT_MIN_INTERVALS.get(provider, DEFAULT_INTERVAL_SECONDS)
        with self._lock:
            now = time.monotonic()
            last = self._last_request_at.get(provider, 0.0)
            wait = interval - (now - last)
            self._last_request_at[provider] = now + max(0.0, wait)
        if wait > 0:
            time.sleep(wait)

    def _is_circuit_open(self, provider: str) -> tuple[bool, str | None]:
        with self._lock:
            state = self._circuits.get(provider)
            if state and state.open_until > time.monotonic():
                return True, state.last_reason
            return False, None

    def _record_success(self, provider: str) -> None:
        with self._lock:
            state = self._circuits.get(provider)
            if state:
                state.consecutive_failures = 0
                state.open_until = 0.0
                state.last_reason = None

    def _record_failure(self, provider: str, reason: str) -> None:
        with self._lock:
            state = self._circuits.setdefault(provider, CircuitState())
            state.consecutive_failures += 1
            state.last_reason = reason
            if state.consecutive_failures >= CIRCUIT_FAILURE_THRESHOLD:
                state.open_until = time.monotonic() + CIRCUIT_COOLDOWN_SECONDS

    @staticmethod
    def parse_retry_after(header_value: str | None) -> float | None:
        """Parse integer or HTTP-date Retry-After header bounded to MAX_RETRY_AFTER_SECONDS."""
        if not header_value:
            return None
        text = header_value.strip()
        if text.isdigit():
            return min(MAX_RETRY_AFTER_SECONDS, max(MIN_RETRY_AFTER_SECONDS, float(text)))
        try:
            dt = parsedate_to_datetime(text)
            delta = dt.timestamp() - time.time()
            if delta > 0:
                return min(MAX_RETRY_AFTER_SECONDS, delta)
        except (TypeError, ValueError):
            return None
        return None

    @staticmethod
    def _invoke_session_get(
        session: Any,
        url: str,
        *,
        params: dict[str, Any] | None,
        headers: dict[str, str] | None,
        timeout: int,
    ) -> Any:
        if isinstance(session, requests.Session):
            return session.get(url, params=params, headers=headers, timeout=timeout)
        kwargs: dict[str, Any] = {}
        if _session_accepts_kwarg(session, "timeout"):
            kwargs["timeout"] = timeout
        if params is not None and _session_accepts_kwarg(session, "params"):
            kwargs["params"] = params
        if headers is not None and _session_accepts_kwarg(session, "headers"):
            kwargs["headers"] = headers
        return session.get(url, **kwargs)

    def get(
        self,
        session: Any,
        provider: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        use_circuit_breaker: bool = True,
    ) -> tuple[Any | None, str | None]:
        """Execute GET with bounded TTL cache, circuit breaker, rate limit, and Retry-After backoff."""
        key = self._cache_key(provider, url, params)
        if ttl_seconds > 0:
            with self._lock:
                entry = self._cache.get(key)
                if entry and entry.expires_at > time.monotonic():
                    self._cache.move_to_end(key)
                    resp = requests.Response()
                    resp.status_code = entry.status_code
                    resp._content = entry.content
                    resp.headers.update(entry.headers)
                    resp.url = url
                    return resp, None
                if entry:
                    self._cache.pop(key, None)

        if use_circuit_breaker:
            is_open, open_reason = self._is_circuit_open(provider)
            if is_open:
                return None, f"circuit_open:{open_reason or 'rate_limited'}"

        last_error: str | None = None
        for attempt in range(max_retries + 1):
            self._wait_for_slot(provider)
            try:
                resp = self._invoke_session_get(
                    session, url, params=params, headers=headers, timeout=timeout
                )
            except requests.RequestException as exc:
                last_error = type(exc).__name__
                if attempt < max_retries:
                    delay = BACKOFF_BASE_SECONDS * (BACKOFF_EXPONENT_BASE**attempt)
                    jitter = random.uniform(JITTER_MIN_SECONDS, JITTER_MAX_SECONDS)
                    time.sleep(min(BACKOFF_CAP_SECONDS, delay + jitter))
                    continue
                if use_circuit_breaker:
                    self._record_failure(provider, last_error)
                return None, last_error

            raw_status = getattr(resp, "status_code", HTTP_OK_MIN)
            status_code = raw_status if isinstance(raw_status, int) else HTTP_OK_MIN
            resp_headers = getattr(resp, "headers", None) or {}
            if status_code == HTTP_TOO_MANY_REQUESTS or status_code >= HTTP_SERVER_ERROR_MIN:
                last_error = (
                    "http_429" if status_code == HTTP_TOO_MANY_REQUESTS else f"http_{status_code}"
                )
                if attempt < max_retries:
                    retry_after = self.parse_retry_after(resp_headers.get("Retry-After"))
                    backoff = RETRY_BACKOFF_BASE_SECONDS * (
                        BACKOFF_EXPONENT_BASE**attempt
                    ) + random.uniform(JITTER_MIN_SECONDS, JITTER_MAX_SECONDS)
                    delay = retry_after if retry_after is not None else backoff
                    time.sleep(min(MAX_RETRY_AFTER_SECONDS, delay))
                    continue
                if use_circuit_breaker:
                    self._record_failure(provider, last_error)
                return resp, last_error

            if use_circuit_breaker:
                self._record_success(provider)
            raw_ok = getattr(resp, "ok", None)
            is_ok = (
                raw_ok if isinstance(raw_ok, bool) else (HTTP_OK_MIN <= status_code < HTTP_OK_MAX)
            )
            if is_ok and ttl_seconds > 0:
                content = getattr(resp, "content", b"")
                self._store_cache(
                    key,
                    CacheEntry(
                        expires_at=time.monotonic() + ttl_seconds,
                        status_code=status_code,
                        content=content if isinstance(content, bytes) else b"",
                        headers=dict(resp_headers),
                    ),
                )
            return resp, None

        return None, last_error or "retry_exhausted"


_DEFAULT_CLIENT = ProviderReliabilityClient()


def reliability_client() -> ProviderReliabilityClient:
    """Return the shared process-wide provider reliability client."""
    return _DEFAULT_CLIENT
