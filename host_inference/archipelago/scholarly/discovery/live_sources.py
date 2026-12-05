"""Live scholarly source requests with inspectable response evidence."""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import os
import re
from typing import Any
import xml.etree.ElementTree as ET

import requests

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.discovery.anything_api_bridge import (
    AnythingApiBridge,
    fallback_enabled,
)
from archipelago.scholarly.discovery.arxiv_adapter import ArXivAdapter
from archipelago.scholarly.discovery.crossref_adapter import CrossrefAdapter
from archipelago.scholarly.discovery.openalex_adapter import OpenAlexAdapter
from archipelago.scholarly.discovery.source_parsers import (
    PAPER_TYPES,
    SourceResponse,
    map_source_field_status,
    parse_provider_page,
    parse_semantic_scholar_item,
)

SOURCE_TIMEOUT_SECONDS = 8
ARXIV_TIMEOUT_SECONDS = 12
CACHE_TTL_SECONDS = 900.0
MAX_SOURCE_RESULTS = 500
MAX_PAGE_SIZE = 100
MAX_ARXIV_PAGE_SIZE = 50
MAX_PAGES_PER_PROVIDER = 12
HTTP_OK = 200
HTTP_TOO_MANY_REQUESTS = 429

S2_FIELDS = (
    "title,authors.name,authors.authorId,year,venue,journal,externalIds,abstract,citationCount,"
    "referenceCount,influentialCitationCount,publicationDate,publicationTypes,fieldsOfStudy,"
    "openAccessPdf,isOpenAccess,url"
)
SOURCE_URLS = {
    "openalex": "https://api.openalex.org/works",
    "crossref": "https://api.crossref.org/works",
    "arxiv": "https://export.arxiv.org/api/query",
    "semantic_scholar": "https://api.semanticscholar.org/graph/v1/paper/search",
}
EXTENDED_SOURCES = frozenset(
    {"dblp", "openaire", "datacite", "europe_pmc", "pubmed", "doaj", "core", "oai_pmh"}
)
FALLBACK_TRIGGER_STATUSES = frozenset(
    {"blocked_bot_challenge", "rate_limited", "request_failed", "http_error"}
)


class LiveResearchSources:
    """Fetch from official machine-readable research APIs only (with opt-in fallback)."""

    def __init__(self, session: requests.Session | None = None) -> None:
        self.session = session or requests.Session()
        email = os.getenv("ARCHIPELAGO_CONTACT_EMAIL", "researcher@archipelago.local")
        self.openalex = OpenAlexAdapter(polite_email=email, session=self.session)
        self.crossref = CrossrefAdapter(polite_email=email, session=self.session)
        self.arxiv = ArXivAdapter(session=self.session)

    def _build_page_params(
        self, source: str, query: str, page_size: int, page_idx: int
    ) -> dict[str, Any]:
        offset = page_idx * page_size
        if source == "openalex":
            params: dict[str, Any] = {"search": query, "per-page": page_size, "page": page_idx + 1}
            if api_key := os.getenv("OPENALEX_API_KEY", "").strip():
                params["api_key"] = api_key
            return params
        if source == "crossref":
            return {"query": query, "rows": page_size, "offset": offset}
        if source == "arxiv":
            return {
                "search_query": f"all:{re.sub(r'[^\w\s]', ' ', query)}",
                "start": offset,
                "max_results": page_size,
            }
        return {"query": query, "limit": page_size, "offset": offset, "fields": S2_FIELDS}

    def search(self, source: str, query: str, limit: int) -> SourceResponse:
        """Fetch and parse one source with pagination; never disguise an error as zero results."""
        requested_at = datetime.now(UTC).isoformat()
        count = min(max(limit, 1), MAX_SOURCE_RESULTS)
        if source in EXTENDED_SOURCES:
            res = self._search_extended(source, query, count, requested_at)
            return self._maybe_anything_fallback(res, source, query, count)
        if source not in SOURCE_URLS:
            raise ValueError(f"Unknown research source: {source}")
        headers = {
            "User-Agent": (
                f"Archipelago-Research/2.0 (mailto:{os.getenv('ARCHIPELAGO_CONTACT_EMAIL', 'researcher@archipelago.local')})"
            )
        }
        if source == "semantic_scholar" and os.getenv("SEMANTIC_SCHOLAR_API_KEY"):
            headers["x-api-key"] = os.environ["SEMANTIC_SCHOLAR_API_KEY"]
        result = SourceResponse(source=source, requested_at=requested_at, status="unavailable")
        page_cap = MAX_ARXIV_PAGE_SIZE if source == "arxiv" else MAX_PAGE_SIZE
        from archipelago.scholarly.discovery.resilient_http import (
            DEFAULT_MAX_RETRIES,
            reliability_client,
        )

        is_real = isinstance(self.session, requests.Session)
        ttl = CACHE_TTL_SECONDS if is_real else 0.0
        retries = DEFAULT_MAX_RETRIES if is_real else 0
        try:
            for page_idx in range(MAX_PAGES_PER_PROVIDER):
                if count - len(result.records) <= 0:
                    break
                page_size = min(count, page_cap)
                params = self._build_page_params(source, query, page_size, page_idx)
                response, err = reliability_client().get(
                    self.session,
                    source,
                    SOURCE_URLS[source],
                    params=params,
                    headers=headers,
                    timeout=ARXIV_TIMEOUT_SECONDS if source == "arxiv" else SOURCE_TIMEOUT_SECONDS,
                    ttl_seconds=ttl,
                    max_retries=retries,
                    use_circuit_breaker=is_real,
                )
                if response is None:
                    if page_idx == 0:
                        is_rl = bool(err and "429" in err)
                        result.rate_limited = is_rl
                        result.status = "rate_limited" if is_rl else "request_failed"
                        result.error = err or "request_failed"
                        result.field_status = map_source_field_status(result.status)
                        return self._maybe_anything_fallback(result, source, query, count)
                    result.error = err or "request_failed"
                    break
                result.http_status = response.status_code
                result.request_id = response.headers.get("x-request-id") or response.headers.get(
                    "x-amzn-requestid"
                )
                result.rate_limited = response.status_code == HTTP_TOO_MANY_REQUESTS
                result.raw_body = response.content
                result.raw_sha256 = hashlib.sha256(response.content).hexdigest()
                if not response.ok:
                    if page_idx == 0:
                        result.status = "rate_limited" if result.rate_limited else "http_error"
                        result.error = f"HTTP {response.status_code}"
                        result.field_status = map_source_field_status(result.status)
                        return self._maybe_anything_fallback(result, source, query, count)
                    result.error = f"HTTP {response.status_code}"
                    break
                ctype = (response.headers.get("content-type") or "").lower()
                if source == "arxiv":
                    if ctype and "html" in ctype:
                        raise ValueError("unexpected_html_content_type")
                elif ctype and "json" not in ctype and "javascript" not in ctype:
                    raise ValueError(f"unexpected_content_type:{ctype.split(';', 1)[0].strip()}")
                page_records, raw_items_count = self._parse_page(
                    source, response.content, result.raw_sha256
                )
                result.pages_fetched += 1
                result.records.extend(page_records)
                if raw_items_count < page_size:
                    break
            result.records = result.records[:count]
            result.status = (
                ("live_partial" if result.error else "live") if result.records else "live_empty"
            )
        except requests.RequestException as exc:
            result.status = "live_partial" if result.records else "request_failed"
            result.error = type(exc).__name__
        except (ValueError, KeyError, ET.ParseError) as exc:
            result.status = "live_partial" if result.records else "parse_failed"
            result.error = type(exc).__name__
        result.field_status = map_source_field_status(result.status)
        return self._maybe_anything_fallback(result, source, query, count)

    @staticmethod
    def _maybe_anything_fallback(
        result: SourceResponse, source: str, query: str, count: int
    ) -> SourceResponse:
        if (
            result.status not in FALLBACK_TRIGGER_STATUSES
            or result.records
            or not fallback_enabled()
        ):
            return result
        bridge = AnythingApiBridge()
        if not bridge.is_available():
            return result
        fb = bridge.search_scholarly_fallback(source, query, count)
        if fb.get("records"):
            result.records = list(fb["records"])
            result.status = "live"
            result.method = "anything_api_fallback"
            result.field_status = FieldStatus.VERIFIED.value
            result.raw_sha256 = fb.get("raw_sha256")
            result.error = None
        return result

    def _search_extended(
        self, source: str, query: str, count: int, requested_at: str
    ) -> SourceResponse:
        from archipelago.scholarly.discovery.biomed_sources import search_europe_pmc, search_pubmed
        from archipelago.scholarly.discovery.doaj_source import search_doaj_articles
        from archipelago.scholarly.discovery.extended_sources import (
            search_datacite,
            search_dblp,
            search_openaire,
        )
        from archipelago.scholarly.discovery.oai_pmh_adapter import search_oai_pmh
        from archipelago.scholarly.discovery.venue_catalogs import search_core_works

        fn = {
            "dblp": search_dblp,
            "openaire": search_openaire,
            "datacite": search_datacite,
            "europe_pmc": search_europe_pmc,
            "pubmed": search_pubmed,
            "doaj": search_doaj_articles,
            "core": search_core_works,
            "oai_pmh": search_oai_pmh,
        }[source]
        result = SourceResponse(source=source, requested_at=requested_at, status="unavailable")
        try:
            payload = fn(self.session, query, count)
            result.status = str(payload.get("status") or "unavailable")
            result.http_status = payload.get("http_status")
            result.error = payload.get("error")
            result.rate_limited = bool(payload.get("rate_limited"))
            result.raw_sha256 = payload.get("raw_sha256")
            result.raw_body = payload.get("raw_body")
            result.pages_fetched = int(
                payload.get("pages_fetched") or (1 if payload.get("http_status") == HTTP_OK else 0)
            )
            result.records = list(payload.get("records") or [])
        except requests.RequestException as exc:
            result.status = "request_failed"
            result.error = type(exc).__name__
        except (ValueError, KeyError) as exc:
            result.status = "parse_failed"
            result.error = type(exc).__name__
        result.field_status = map_source_field_status(result.status)
        return result

    def _parse(self, source: str, body: bytes, digest: str) -> list[dict[str, Any]]:
        records, _ = self._parse_page(source, body, digest)
        return records

    def _parse_page(
        self, source: str, body: bytes, digest: str
    ) -> tuple[list[dict[str, Any]], int]:
        return parse_provider_page(
            source,
            body,
            digest,
            openalex=self.openalex,
            crossref=self.crossref,
            arxiv=self.arxiv,
        )

    @staticmethod
    def _semantic_scholar_item(item: dict[str, Any], digest: str) -> dict[str, Any]:
        return parse_semantic_scholar_item(item, digest)


__all__ = ["PAPER_TYPES", "S2_FIELDS", "SOURCE_URLS", "LiveResearchSources", "SourceResponse"]
