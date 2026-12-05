"""Tier A/B official scholarly providers: DBLP, OpenAIRE (+ DataCite & OpenCitations re-exports)."""

from __future__ import annotations

import hashlib
from typing import Any

import requests

from archipelago.scholarly.contracts.okf_models import (
    PaperAuthor,
    PaperIdentifiers,
    PaperRecord,
)
from archipelago.scholarly.discovery.datacite_source import (
    DATACITE_URL,
    _error_page_result,
    _prov,
    search_datacite,
)
from archipelago.scholarly.discovery.opencitations_source import (
    OPENCITATIONS_CITING_URL,
    OPENCITATIONS_COUNT_URL,
    fetch_opencitations_edges,
    fetch_opencitations_for_dois,
)
from archipelago.scholarly.discovery.resilient_http import (
    DEFAULT_MAX_RETRIES,
    reliability_client,
)
from archipelago.scholarly.discovery.source_parsers import (
    clean_openaire_author,
    clean_openaire_title,
    parse_openaire_item,
)

TIMEOUT_SECONDS = 15
CACHE_TTL_SECONDS = 900.0
MAX_SOURCE_RESULTS = 500
DBLP_PAGE_SIZE = 100
OPENAIRE_PAGE_SIZE = 50
MAX_PAGES_PER_PROVIDER = 10
HTTP_ACCEPTED_BOT_GATE = 202
HTTP_TOO_MANY_REQUESTS = 429

DBLP_URL = "https://dblp.org/search/publ/api"
OPENAIRE_URL = "https://api.openaire.eu/graph/v1/researchProducts"


def _dblp_authors(raw: Any) -> tuple[list[PaperAuthor], list[str]]:
    items = raw if isinstance(raw, list) else ([raw] if isinstance(raw, (dict, str)) else [])
    authors: list[PaperAuthor] = []
    pids: list[str] = []
    for item in items:
        if isinstance(item, dict):
            name = str(item.get("text") or "").strip()
            pid = str(item.get("@pid") or "").strip()
        else:
            name, pid = str(item).strip(), ""
        if name:
            authors.append(PaperAuthor(name=name))
        if pid:
            pids.append(pid)
    return authors, pids


def search_dblp(session: requests.Session, query: str, limit: int) -> dict[str, Any]:
    """Query DBLP publication search API with f-offset pagination and resilience."""
    target = max(1, min(limit, MAX_SOURCE_RESULTS))
    is_real_session = isinstance(session, requests.Session)
    ttl = CACHE_TTL_SECONDS if is_real_session else 0.0
    retries = DEFAULT_MAX_RETRIES if is_real_session else 0
    client = reliability_client()

    records: list[dict[str, Any]] = []
    pages_fetched = 0
    last_sha: str | None = None
    last_body: bytes | None = None
    last_status: int | None = None

    while len(records) < target:
        offset = len(records)
        cur_size = min(target - offset, DBLP_PAGE_SIZE)
        resp, err = client.get(
            session,
            "dblp",
            DBLP_URL,
            params={"q": query, "format": "json", "h": cur_size, "f": offset},
            headers={"Accept": "application/json"},
            timeout=TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=retries,
            use_circuit_breaker=is_real_session,
        )
        if resp is None:
            if pages_fetched == 0:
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
            if pages_fetched == 0:
                return _error_page_result(
                    "rate_limited",
                    HTTP_TOO_MANY_REQUESTS,
                    "http_429",
                    rate_limited=True,
                    sha=last_sha,
                    body=last_body,
                )
            break
        if (
            resp.status_code == HTTP_ACCEPTED_BOT_GATE
            or "text/html" in (resp.headers.get("content-type") or "").lower()
            or "not a bot" in resp.text.lower()
        ):
            if pages_fetched == 0:
                return _error_page_result(
                    "blocked_bot_challenge",
                    resp.status_code,
                    "dblp_bot_protection_gate",
                    sha=last_sha,
                    body=last_body,
                )
            break
        resp.raise_for_status()
        hits = ((resp.json().get("result") or {}).get("hits") or {}).get("hit") or []
        pages_fetched += 1
        if not hits:
            break
        for hit in hits:
            info = hit.get("info") or {}
            title = str(info.get("title") or "").strip().rstrip(".")
            if not title:
                continue
            authors, pids = _dblp_authors((info.get("authors") or {}).get("author"))
            doi = str(info.get("doi") or "").strip() or None
            key = str(info.get("key") or "").strip() or None
            ee = info.get("ee")
            ee_url = ee[0] if isinstance(ee, list) and ee else (ee if isinstance(ee, str) else None)
            url = ee_url or str(info.get("url") or "").strip() or None
            year = str(info.get("year") or "").strip() or None
            ptype = str(info.get("type") or "").strip().lower() or "proceedings-article"
            paper = PaperRecord(
                title=title,
                identifiers=PaperIdentifiers(doi=doi, dblp_key=key),
                authors=authors,
                venue=str(info.get("venue") or "").strip() or None,
                publication_date=year,
                publication_type=ptype,
            )
            records.append(
                {
                    "source": "dblp",
                    "paper": paper,
                    "provenance": _prov("dblp", key or doi, url, last_sha),
                    "citation_count": None,
                    "source_metadata": {
                        "dblp_key": key,
                        "dblp_author_pids": pids,
                        "dblp_type": info.get("type"),
                        "volume": str(info.get("volume") or "").strip() or None,
                        "issue": str(info.get("number") or "").strip() or None,
                        "pages": str(info.get("pages") or "").strip() or None,
                        "landing_page_url": url,
                    },
                }
            )
        if len(hits) < cur_size:
            break
    return {
        "status": "live" if records else "live_empty",
        "http_status": last_status,
        "raw_sha256": last_sha,
        "raw_body": last_body,
        "pages_fetched": pages_fetched,
        "records": records[:target],
    }


def search_openaire(session: requests.Session, query: str, limit: int) -> dict[str, Any]:
    """Query OpenAIRE Graph API v1 researchProducts with pagination and validation."""
    target = max(1, min(limit, MAX_SOURCE_RESULTS))
    page_size = min(target, OPENAIRE_PAGE_SIZE)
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
            "openaire",
            OPENAIRE_URL,
            params={"search": query, "pageSize": cur_size, "page": page},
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
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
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
        items = payload["results"]
        pages_fetched += 1
        for item in items:
            if (
                isinstance(item, dict)
                and last_sha
                and (parsed := parse_openaire_item(item, last_sha, _prov))
            ):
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


__all__ = [
    "DATACITE_URL",
    "DBLP_URL",
    "OPENAIRE_URL",
    "OPENCITATIONS_CITING_URL",
    "OPENCITATIONS_COUNT_URL",
    "clean_openaire_author",
    "clean_openaire_title",
    "fetch_opencitations_edges",
    "fetch_opencitations_for_dois",
    "search_datacite",
    "search_dblp",
    "search_openaire",
]
