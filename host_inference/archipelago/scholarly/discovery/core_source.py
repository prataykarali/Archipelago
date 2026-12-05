"""Permitted CORE API v3 works discovery connector."""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import os
from typing import Any

import requests

from archipelago.scholarly.contracts.okf_models import (
    PaperAuthor,
    PaperIdentifiers,
    PaperRecord,
    ProvenancePointer,
)
from archipelago.scholarly.discovery.resilient_http import (
    DEFAULT_MAX_RETRIES,
    reliability_client,
)

CORE_WORKS_URL = "https://api.core.ac.uk/v3/search/works"
TIMEOUT_SECONDS = 15
CACHE_TTL_SECONDS = 900.0
CORE_PAGE_SIZE = 50
MAX_CORE_RESULTS = 500
HTTP_OK = 200
HTTP_TOO_MANY_REQUESTS = 429


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _parse_core_work(item: dict[str, Any], raw_sha256: str) -> dict[str, Any] | None:
    title = str(item.get("title") or "").strip()
    if not title:
        return None
    doi = str(item.get("doi") or "").strip() or None
    core_id = str(item.get("id") or "").strip() or None
    authors = [
        PaperAuthor(name=str(a.get("name") if isinstance(a, dict) else a).strip())
        for a in (item.get("authors") or [])
        if (a.get("name") if isinstance(a, dict) else a)
    ]
    year = item.get("yearPublished")
    pub_date = str(item.get("publishedDate") or (f"{year}-01-01" if year else "")).strip() or None
    download_url = str(item.get("downloadUrl") or "").strip() or None
    fulltext_urls = [str(u).strip() for u in (item.get("sourceFulltextUrls") or []) if u]
    oa_url = download_url or (fulltext_urls[0] if fulltext_urls else None)
    journals = item.get("journals") or []
    venue = (
        str((journals[0] or {}).get("title") or "").strip()
        if journals and isinstance(journals[0], dict)
        else None
    )
    url = oa_url or (f"https://core.ac.uk/works/{core_id}" if core_id else None)
    paper = PaperRecord(
        title=title,
        identifiers=PaperIdentifiers(doi=doi),
        abstract=str(item.get("abstract") or "").strip() or None,
        authors=authors,
        venue=venue or None,
        publication_date=pub_date,
        publication_type=str(item.get("documentType") or "journal-article").lower(),
        is_open_access=True if oa_url else None,
        oa_url=oa_url,
    )
    return {
        "source": "core",
        "paper": paper,
        "provenance": ProvenancePointer(
            source_type="core",
            artifact_sha256=raw_sha256,
            source_record_id=core_id or doi,
            source_url=url,
            fetched_at=_now_iso(),
        ),
        "citation_count": (
            item.get("citationCount") if isinstance(item.get("citationCount"), int) else None
        ),
        "pdf_url": download_url,
        "source_metadata": {
            "core_id": core_id,
            "publisher": str(item.get("publisher") or "").strip() or None,
            "has_fulltext": bool(oa_url or item.get("fullText")),
            "landing_page_url": url,
        },
    }


def search_core_works(session: requests.Session, query: str, limit: int) -> dict[str, Any]:
    """Search CORE API v3 works with pagination and optional CORE_API_KEY."""
    target = max(1, min(limit, MAX_CORE_RESULTS))
    is_real_session = isinstance(session, requests.Session)
    ttl = CACHE_TTL_SECONDS if is_real_session else 0.0
    retries = DEFAULT_MAX_RETRIES if is_real_session else 0
    headers: dict[str, str] = {"Accept": "application/json"}
    if api_key := os.getenv("CORE_API_KEY", "").strip():
        headers["Authorization"] = f"Bearer {api_key}"
    client = reliability_client()

    records: list[dict[str, Any]] = []
    pages_fetched = 0
    last_sha: str | None = None
    last_body: bytes | None = None
    last_status: int | None = None

    while len(records) < target:
        offset = len(records)
        cur_size = min(target - offset, CORE_PAGE_SIZE)
        resp, err = client.get(
            session,
            "core",
            CORE_WORKS_URL,
            params={"q": query, "limit": cur_size, "offset": offset},
            headers=headers,
            timeout=TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=retries,
            use_circuit_breaker=is_real_session,
        )
        if resp is None:
            if pages_fetched == 0:
                is_rl = bool(err and "429" in err)
                return {
                    "status": "rate_limited" if is_rl else "request_failed",
                    "http_status": None,
                    "error": err or "request_failed",
                    "rate_limited": is_rl,
                    "pages_fetched": 0,
                    "records": [],
                }
            break
        last_status = getattr(resp, "status_code", HTTP_OK)
        last_body = getattr(resp, "content", b"")
        last_sha = hashlib.sha256(last_body).hexdigest()
        if last_status == HTTP_TOO_MANY_REQUESTS:
            if pages_fetched == 0:
                return {
                    "status": "rate_limited",
                    "http_status": HTTP_TOO_MANY_REQUESTS,
                    "error": "http_429",
                    "rate_limited": True,
                    "raw_sha256": last_sha,
                    "raw_body": last_body,
                    "pages_fetched": 0,
                    "records": [],
                }
            break
        if last_status != HTTP_OK:
            if pages_fetched == 0:
                return {
                    "status": "http_error",
                    "http_status": last_status,
                    "error": f"HTTP {last_status}",
                    "rate_limited": False,
                    "raw_sha256": last_sha,
                    "raw_body": last_body,
                    "pages_fetched": 0,
                    "records": [],
                }
            break
        payload = resp.json()
        items = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            break
        pages_fetched += 1
        if not items:
            break
        for item in items:
            if isinstance(item, dict) and (parsed := _parse_core_work(item, last_sha)):
                records.append(parsed)
        if len(items) < cur_size:
            break
    return {
        "status": "live" if records else "live_empty",
        "http_status": last_status,
        "raw_sha256": last_sha,
        "raw_body": last_body,
        "pages_fetched": pages_fetched,
        "records": records[:target],
    }
