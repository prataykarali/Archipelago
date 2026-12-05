"""Bounded TTL caches, resilient JSON fetching, provenance, and single-provider citations."""

from __future__ import annotations

from collections import OrderedDict
from datetime import UTC, datetime
import os
import threading
import time
from typing import Any

import requests

from archipelago.scholarly.discovery.canonical_merge import (
    evaluate_citation_conflicts,
    record_citation_observation,
)
from archipelago.scholarly.discovery.resilient_http import (
    DEFAULT_MAX_RETRIES,
    reliability_client,
)

DEFAULT_TIMEOUT_SECONDS = 8
MAX_RETRIES = DEFAULT_MAX_RETRIES
CACHE_MAX_ENTRIES = 2048
AUTHOR_CACHE_TTL_SECONDS = 3600.0
VENUE_CACHE_TTL_SECONDS = 3600.0
PAPER_CACHE_TTL_SECONDS = 900.0
HTTP_OK = 200
HTTP_TOO_MANY_REQUESTS = 429


class TTLCache:
    """Thread-safe bounded OrderedDict cache with TTL expiration and LRU eviction."""

    def __init__(
        self,
        max_entries: int = CACHE_MAX_ENTRIES,
        ttl_seconds: float = AUTHOR_CACHE_TTL_SECONDS,
    ) -> None:
        self._lock = threading.Lock()
        self._max_entries = max(1, max_entries)
        self._ttl_seconds = max(0.0, ttl_seconds)
        self._store: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()

    def get(self, key: str) -> dict[str, Any] | None:
        """Return cached entry copy if present and unexpired."""
        with self._lock:
            item = self._store.get(key)
            if item is None:
                return None
            expires_at, value = item
            if expires_at <= time.monotonic():
                self._store.pop(key, None)
                return None
            self._store.move_to_end(key)
            return dict(value)

    def set(self, key: str, value: dict[str, Any]) -> None:
        """Store entry with TTL and evict expired/oldest entries past max_entries."""
        now = time.monotonic()
        with self._lock:
            expired = [k for k, (exp, _) in self._store.items() if exp <= now]
            for k in expired:
                self._store.pop(k, None)
            if key in self._store:
                self._store.move_to_end(key)
            self._store[key] = (now + self._ttl_seconds, dict(value))
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)

    def clear(self) -> None:
        """Remove all cached entries."""
        with self._lock:
            self._store.clear()

    def __len__(self) -> int:
        with self._lock:
            now = time.monotonic()
            expired = [k for k, (exp, _) in self._store.items() if exp <= now]
            for k in expired:
                self._store.pop(k, None)
            return len(self._store)

    def __contains__(self, key: str) -> bool:
        return self.get(key) is not None


_AUTHOR_CACHE = TTLCache(max_entries=CACHE_MAX_ENTRIES, ttl_seconds=AUTHOR_CACHE_TTL_SECONDS)
_S2_AUTHOR_CACHE = TTLCache(max_entries=CACHE_MAX_ENTRIES, ttl_seconds=AUTHOR_CACHE_TTL_SECONDS)
_ORCID_CACHE = TTLCache(max_entries=CACHE_MAX_ENTRIES, ttl_seconds=AUTHOR_CACHE_TTL_SECONDS)
_VENUE_CACHE = TTLCache(max_entries=CACHE_MAX_ENTRIES, ttl_seconds=VENUE_CACHE_TTL_SECONDS)
_INSTITUTION_CACHE = TTLCache(max_entries=CACHE_MAX_ENTRIES, ttl_seconds=VENUE_CACHE_TTL_SECONDS)


def clear_enrichment_caches() -> None:
    """Clear all bounded enrichment TTL caches."""
    _AUTHOR_CACHE.clear()
    _S2_AUTHOR_CACHE.clear()
    _ORCID_CACHE.clear()
    _VENUE_CACHE.clear()
    _INSTITUTION_CACHE.clear()


def _get_json_with_retry(
    client: requests.Session,
    url: str,
    params: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    provider: str = "openalex",
) -> tuple[dict[str, Any] | None, str | None]:
    """Execute GET via ProviderReliabilityClient and parse JSON dict safely."""
    req_params = dict(params) if params else None
    if url.startswith("https://api.openalex.org/") and (
        api_key := os.getenv("OPENALEX_API_KEY", "").strip()
    ):
        req_params = {**(req_params or {}), "api_key": api_key}

    is_real_session = isinstance(client, requests.Session)
    ttl = PAPER_CACHE_TTL_SECONDS if is_real_session else 0.0
    retries = MAX_RETRIES if is_real_session else 0
    resp, err = reliability_client().get(
        client,
        provider,
        url,
        params=req_params,
        timeout=timeout,
        ttl_seconds=ttl,
        max_retries=retries,
        use_circuit_breaker=is_real_session,
    )
    if resp is None:
        if err and "429" in err:
            return None, "RATE_LIMITED"
        return None, "FETCH_FAILED"
    status_code = getattr(resp, "status_code", HTTP_OK)
    if status_code == HTTP_TOO_MANY_REQUESTS:
        return None, "RATE_LIMITED"
    if status_code >= 400:
        return None, "FETCH_FAILED"
    try:
        if hasattr(resp, "raise_for_status"):
            resp.raise_for_status()
        data = resp.json()
        return (data if isinstance(data, dict) else None), None
    except (requests.RequestException, ValueError):
        return None, "FETCH_FAILED"


def _safe_json(resp: Any) -> dict[str, Any]:
    """Parse JSON safely, returning an empty dict on truncated or non-JSON responses."""
    try:
        data = resp.json()
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


def _attach_provenance(
    paper: dict[str, Any],
    provider: str,
    record_id: str | None,
    source_url: str | None,
    fetched_at: str,
    contribution_type: str = "stage2_enrichment",
) -> None:
    """Attach a verified Stage-2 provider provenance entry without duplicating."""
    prov_list = list(paper.get("provenance") or [])
    if not any(p.get("source_type") == provider for p in prov_list):
        prov_list.append(
            {
                "source_type": provider,
                "source_record_id": record_id,
                "source_url": source_url,
                "fetched_at": fetched_at,
                "contribution_type": contribution_type,
            }
        )
    paper["provenance"] = prov_list
    contribs = list(paper.get("contributing_providers") or [])
    if provider not in contribs:
        contribs.append(provider)
    paper["contributing_providers"] = contribs
    prec = dict(paper.get("provider_records") or {})
    prec.setdefault(
        provider,
        {
            "source": provider,
            "source_record_id": record_id,
            "source_url": source_url,
            "fetched_at": fetched_at,
            "contribution_type": contribution_type,
        },
    )
    paper["provider_records"] = prec


def _record_citation_obs(
    paper: dict[str, Any],
    provider: str,
    count: int | None,
    source_url: str | None = None,
    retrieved_at: str | None = None,
) -> None:
    """Append per-provider citation count without blending across providers."""
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        return
    record_citation_observation(
        paper,
        provider,
        count,
        source_url=source_url,
        fetched_at=retrieved_at or datetime.now(UTC).isoformat(),
    )
    evaluate_citation_conflicts(paper)
    cit_count = paper.get("citation_count")
    year = paper.get("year")
    if isinstance(cit_count, int) and isinstance(year, int):
        current_yr = datetime.now(UTC).year
        paper["citations_per_year"] = round(cit_count / max(1, current_yr - year + 1), 2)
