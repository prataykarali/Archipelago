"""Thread-safe per-thread pooled HTTP sessions and chunked Supabase cache upserts."""

from __future__ import annotations

import threading
from typing import Any

import requests
from requests.adapters import HTTPAdapter

POOL_CONNECTIONS = 16
POOL_MAXSIZE = 32
DEFAULT_BULK_TIMEOUT_SECONDS = 15
MAX_BULK_UPSERT_ROWS = 100
UPSERT_PREFER_HEADER = "resolution=merge-duplicates,return=minimal"

_THREAD_LOCAL = threading.local()


def pooled_session() -> requests.Session:
    """Return a thread-local session with pooled HTTP adapters."""
    session = getattr(_THREAD_LOCAL, "session", None)
    if session is None:
        session = requests.Session()
        adapter = HTTPAdapter(
            pool_connections=POOL_CONNECTIONS,
            pool_maxsize=POOL_MAXSIZE,
        )
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        _THREAD_LOCAL.session = session
    return session


def bulk_upsert_cache(
    url: str,
    headers: dict[str, str],
    table: str,
    rows: list[dict[str, Any]],
    session: requests.Session | None = None,
) -> None:
    """Upsert cache rows into PostgREST in bounded chunks."""
    if not rows:
        return
    client = session or pooled_session()
    base = url.rstrip("/")
    upsert_headers = {**headers, "Prefer": UPSERT_PREFER_HEADER}
    endpoint = f"{base}/rest/v1/{table}"
    for start in range(0, len(rows), MAX_BULK_UPSERT_ROWS):
        chunk = rows[start : start + MAX_BULK_UPSERT_ROWS]
        response = client.post(
            endpoint,
            headers=upsert_headers,
            params={"on_conflict": "cache_key"},
            json=chunk,
            timeout=DEFAULT_BULK_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
