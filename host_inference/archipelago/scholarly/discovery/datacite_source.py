"""DataCite REST API client for datasets, software, and research outputs."""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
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

DATACITE_URL = "https://api.datacite.org/dois"
TIMEOUT_SECONDS = 15
CACHE_TTL_SECONDS = 900.0
MAX_SOURCE_RESULTS = 500
DATACITE_PAGE_SIZE = 50
MAX_PAGES_PER_PROVIDER = 10
MAX_RELATED_IDENTIFIERS = 15
HTTP_TOO_MANY_REQUESTS = 429


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _prov(source: str, rec_id: str | None, url: str | None, sha: str) -> ProvenancePointer:
    return ProvenancePointer(
        source_type=source,
        artifact_sha256=sha,
        source_record_id=rec_id,
        source_url=url,
        fetched_at=_now_iso(),
    )


def _error_page_result(
    status: str,
    http_status: int | None,
    error: str,
    *,
    rate_limited: bool = False,
    sha: str | None = None,
    body: bytes | None = None,
    pages_fetched: int = 0,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "status": status,
        "http_status": http_status,
        "error": error,
        "rate_limited": rate_limited,
        "pages_fetched": pages_fetched,
        "records": [],
    }
    if sha is not None:
        out["raw_sha256"] = sha
    if body is not None:
        out["raw_body"] = body
    return out


def search_datacite(session: requests.Session, query: str, limit: int) -> dict[str, Any]:
    """Query DataCite REST API with pagination and validation."""
    target = max(1, min(limit, MAX_SOURCE_RESULTS))
    page_size = min(target, DATACITE_PAGE_SIZE)
    is_real_session = isinstance(session, requests.Session)
    ttl = CACHE_TTL_SECONDS if is_real_session else 0.0
    retries = DEFAULT_MAX_RETRIES if is_real_session else 0
    records: list[dict[str, Any]] = []
    pages_fetched = 0
    last_sha: str | None = None
    last_body: bytes | None = None
    last_status: int | None = None
    client = reliability_client()

    for page in range(1, MAX_PAGES_PER_PROVIDER + 1):
        remaining = target - len(records)
        if remaining <= 0:
            break
        cur_size = min(remaining, page_size)
        resp, err = client.get(
            session,
            "datacite",
            DATACITE_URL,
            params={"query": query, "page[size]": cur_size, "page[number]": page},
            headers={"Accept": "application/json"},
            timeout=TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=retries,
            use_circuit_breaker=is_real_session,
        )
        if resp is None:
            if page == 1:
                is_rl = bool(err and "429" in err)
                return _error_page_result(
                    "rate_limited" if is_rl else "request_failed",
                    None,
                    err or "request_failed",
                    rate_limited=is_rl,
                )
            break
        last_status, last_body = resp.status_code, resp.content
        last_sha = hashlib.sha256(resp.content).hexdigest()
        if resp.status_code == HTTP_TOO_MANY_REQUESTS:
            if page == 1:
                return _error_page_result(
                    "rate_limited",
                    HTTP_TOO_MANY_REQUESTS,
                    "http_429",
                    rate_limited=True,
                    sha=last_sha,
                    body=last_body,
                    pages_fetched=pages_fetched,
                )
            break
        if not resp.ok:
            if page == 1:
                return _error_page_result(
                    "http_error",
                    resp.status_code,
                    f"HTTP {resp.status_code}",
                    sha=last_sha,
                    body=last_body,
                    pages_fetched=pages_fetched,
                )
            break
        ctype = (resp.headers.get("content-type") or "").lower()
        if ctype and "json" not in ctype and "javascript" not in ctype:
            if page == 1:
                return _error_page_result(
                    "parse_failed",
                    resp.status_code,
                    "unexpected_content_type",
                    sha=last_sha,
                    body=last_body,
                    pages_fetched=pages_fetched,
                )
            break
        payload = resp.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            if page == 1:
                return _error_page_result(
                    "parse_failed",
                    resp.status_code,
                    "invalid_json_structure",
                    sha=last_sha,
                    body=last_body,
                    pages_fetched=pages_fetched,
                )
            break
        items = payload["data"]
        pages_fetched += 1
        for item in items:
            if not isinstance(item, dict):
                continue
            attrs = item.get("attributes") or {}
            titles = attrs.get("titles") or []
            title = (
                str((titles[0] or {}).get("title") or "").strip()
                if titles and isinstance(titles[0], dict)
                else ""
            )
            if not title:
                continue
            doi = str(attrs.get("doi") or item.get("id") or "").strip() or None
            rtype = (
                str((attrs.get("types") or {}).get("resourceTypeGeneral") or "dataset")
                .strip()
                .lower()
            )
            creators = [
                PaperAuthor(name=str(c.get("name")).strip())
                for c in (attrs.get("creators") or [])
                if isinstance(c, dict) and c.get("name")
            ]
            descs = attrs.get("descriptions") or []
            abstract = (
                str((descs[0] or {}).get("description") or "").strip()
                if descs and isinstance(descs[0], dict)
                else None
            )
            url = str(attrs.get("url") or (f"https://doi.org/{doi}" if doi else "")).strip() or None
            grants = [
                {
                    "funder": f.get("funderName"),
                    "award_id": f.get("awardNumber"),
                    "title": f.get("awardTitle"),
                }
                for f in (attrs.get("fundingReferences") or [])
                if isinstance(f, dict)
            ]
            related = attrs.get("relatedIdentifiers") or []
            year = str(attrs.get("publicationYear") or "").strip() or None
            container = attrs.get("container") or {}
            venue_name = str(container.get("title") or "").strip() or None
            paper = PaperRecord(
                title=title,
                identifiers=PaperIdentifiers(doi=doi, datacite_doi=doi),
                abstract=abstract,
                authors=creators,
                venue=venue_name,
                publication_date=year,
                publication_type=rtype,
                is_open_access=True,
                oa_url=url,
            )
            records.append(
                {
                    "source": "datacite",
                    "paper": paper,
                    "provenance": _prov("datacite", doi, url, last_sha),
                    "citation_count": attrs.get("citationCount"),
                    "source_metadata": {
                        "datacite_doi": doi,
                        "dataset_doi": doi if rtype == "dataset" else None,
                        "resource_type_general": rtype,
                        "publisher": attrs.get("publisher"),
                        "related_identifiers": related[:MAX_RELATED_IDENTIFIERS],
                        "grants": grants,
                        "landing_page_url": url,
                    },
                }
            )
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
