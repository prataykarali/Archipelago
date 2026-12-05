"""OpenAlex Discovery Adapter.

Primary discovery backbone connecting to OpenAlex works, topics, institutions, and open-access PDF links.
"""

from __future__ import annotations

import hashlib
import html
import logging
import os
import re
from typing import Any

import requests

from archipelago.scholarly.contracts.okf_models import (
    PaperAuthor,
    PaperIdentifiers,
    PaperRecord,
    ProvenancePointer,
)
from archipelago.scholarly.discovery.resilient_http import reliability_client

logger = logging.getLogger("archipelago.scholarly.openalex")

MAX_OPENALEX_RESULTS = 500
OPENALEX_PAGE_SIZE = 100
OPENALEX_TIMEOUT_SECONDS = 15
OPENALEX_TTL_SECONDS = 900.0
MAX_CONCEPTS = 5
HTTP_OK = 200
PREPRINT_TYPES = frozenset({"preprint", "posted-content"})
PEER_REVIEWED_TYPES = frozenset({"article", "journal-article", "proceedings-article"})


def _clean_author_name(raw: str) -> str:
    """Normalize whitespace, HTML entities, and stray comma-glued tokens in author names."""
    unescaped = html.unescape(raw or "")
    spaced = re.sub(r",(?=[A-Za-z])", ", ", unescaped)
    return " ".join(spaced.split()).strip(" ,;") or "Unknown"


def _format_pages(biblio: dict[str, Any]) -> str | None:
    first = str(biblio.get("first_page") or "").strip()
    last = str(biblio.get("last_page") or "").strip()
    if first and last:
        return f"{first}-{last}"
    return first or last or None


def _resolve_preprint_link(item: dict[str, Any], doi: str | None) -> str | None:
    arxiv_id = str((item.get("ids") or {}).get("arxiv") or "").strip()
    if arxiv_id and doi and not doi.lower().startswith("10.48550/arxiv."):
        return f"https://doi.org/{doi}"
    for loc in item.get("locations") or []:
        if not isinstance(loc, dict):
            continue
        src = loc.get("source") or {}
        if str(src.get("type") or "").lower() == "repository" and doi:
            return f"https://doi.org/{doi}"
        landing = str(loc.get("landing_page_url") or "").strip()
        if "arxiv.org" in landing and doi and not doi.lower().startswith("10.48550/arxiv."):
            return f"https://doi.org/{doi}"
    return None


class OpenAlexAdapter:
    """Adapter for OpenAlex academic graph."""

    def __init__(
        self,
        polite_email: str = "researcher@archipelago.local",
        session: requests.Session | None = None,
    ) -> None:
        self.polite_email = polite_email
        self.session = session or requests.Session()
        self.base_url = "https://api.openalex.org/works"
        self.headers = {"User-Agent": f"Archipelago-Research-Platform/1.1 (mailto:{polite_email})"}

    def search(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        """Search OpenAlex works with pagination, resilience client, and response validation."""
        target = max(1, min(limit, MAX_OPENALEX_RESULTS))
        per_page = min(target, OPENALEX_PAGE_SIZE)
        results: list[dict[str, Any]] = []
        page = 1
        is_real = isinstance(self.session, requests.Session)
        ttl = OPENALEX_TTL_SECONDS if is_real else 0.0
        client = reliability_client()

        while len(results) < target:
            params: dict[str, Any] = {
                "search": query,
                "per-page": per_page,
                "page": page,
                "sort": "relevance_score:desc",
            }
            if api_key := os.getenv("OPENALEX_API_KEY", "").strip():
                params["api_key"] = api_key
            resp, err = client.get(
                self.session,
                "openalex",
                self.base_url,
                params=params,
                headers=self.headers,
                timeout=OPENALEX_TIMEOUT_SECONDS,
                ttl_seconds=ttl,
                max_retries=1 if is_real else 0,
                use_circuit_breaker=is_real,
            )
            if resp is None:
                logger.error("OpenAlex search failed for query '%s' page=%d: %s", query, page, err)
                break
            status = getattr(resp, "status_code", HTTP_OK)
            ctype = (getattr(resp, "headers", {}).get("Content-Type") or "").lower()
            if status != HTTP_OK or ("json" not in ctype and ctype):
                logger.warning(
                    "OpenAlex unexpected response status=%s content_type=%s", status, ctype
                )
                break
            try:
                raw_bytes = getattr(resp, "content", b"")
                raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()
                payload = resp.json()
            except ValueError as exc:
                logger.error("OpenAlex JSON decode failed page=%d: %s", page, type(exc).__name__)
                break
            if not isinstance(payload, dict) or payload.get("error"):
                logger.warning(
                    "OpenAlex error payload for query '%s': %s",
                    query,
                    payload.get("error") if isinstance(payload, dict) else type(payload).__name__,
                )
                break
            items = payload.get("results")
            if not isinstance(items, list) or not items:
                break
            for item in items:
                if isinstance(item, dict):
                    results.append(self._transform_item(item, raw_sha256))
                    if len(results) >= target:
                        break
            if len(items) < per_page:
                break
            page += 1
        return results

    def _transform_item(self, item: dict[str, Any], raw_sha256: str) -> dict[str, Any]:
        """Convert OpenAlex work object to unified candidate dict."""
        openalex_id = item.get("id")
        doi = item.get("doi")
        if doi and doi.startswith("https://doi.org/"):
            doi = doi[len("https://doi.org/") :]

        authors = []
        for auth_entry in item.get("authorships", []):
            author_obj = auth_entry.get("author", {})
            name = _clean_author_name(str(author_obj.get("display_name") or ""))
            institutions = [
                inst.get("display_name")
                for inst in auth_entry.get("institutions", [])
                if inst.get("display_name")
            ]
            authors.append(
                PaperAuthor(
                    name=name,
                    orcid=author_obj.get("orcid"),
                    institutions=institutions,
                )
            )

        oa_info = item.get("open_access") or {}
        is_oa = oa_info.get("is_oa", False)
        oa_url = oa_info.get("oa_url")
        prim_loc = item.get("primary_location") or {}
        best_loc = item.get("best_oa_location") or {}
        pdf_url = oa_url if (oa_url and oa_url.endswith(".pdf")) else None
        if not pdf_url:
            pdf_url = prim_loc.get("pdf_url") or best_loc.get("pdf_url")

        prov = ProvenancePointer(
            source_type="openalex",
            artifact_sha256=raw_sha256,
            source_record_id=openalex_id,
            json_pointer=f"/results/{openalex_id}",
            source_url=openalex_id,
        )

        source_obj = prim_loc.get("source") or {}
        ids_obj = item.get("ids") or {}
        pmid_raw = str(ids_obj.get("pmid") or "").strip()
        pmid = pmid_raw.rsplit("/", 1)[-1] if pmid_raw else None
        primary_topic = item.get("primary_topic") or {}
        authorships = item.get("authorships") or []
        biblio = item.get("biblio") or {}
        work_type = str(item.get("type") or "").casefold()
        source_type = str(source_obj.get("type") or "").casefold()
        if work_type in PREPRINT_TYPES or source_type == "repository":
            peer_review_status = "preprint_not_peer_reviewed"
        elif work_type in PEER_REVIEWED_TYPES:
            peer_review_status = "peer_reviewed"
        else:
            peer_review_status = None

        paper = PaperRecord(
            title=item.get("title") or "Untitled Paper",
            abstract=self._reconstruct_abstract(item.get("abstract_inverted_index")),
            identifiers=PaperIdentifiers(
                doi=doi,
                openalex_id=openalex_id,
                pmid=pmid,
            ),
            authors=authors,
            venue=source_obj.get("display_name"),
            publication_date=item.get("publication_date"),
            publication_type=item.get("type"),
            language=item.get("language") or "en",
            is_open_access=is_oa,
            oa_url=oa_url,
            license=prim_loc.get("license") or best_loc.get("license"),
        )

        return {
            "source": "openalex",
            "paper": paper,
            "provenance": prov,
            "raw_sha256": raw_sha256,
            "citation_count": item.get("cited_by_count"),
            "concepts": [c.get("display_name") for c in item.get("concepts", [])[:MAX_CONCEPTS]],
            "pdf_url": pdf_url or oa_url,
            "source_metadata": {
                "publisher": source_obj.get("host_organization_name"),
                "venue_id": source_obj.get("id"),
                "venue_type": source_obj.get("type"),
                "venue_issn": source_obj.get("issn"),
                "venue_issn_l": source_obj.get("issn_l"),
                "venue_url": source_obj.get("homepage_url"),
                "venue_is_oa": source_obj.get("is_oa"),
                "volume": str(biblio.get("volume") or "").strip() or None,
                "issue": str(biblio.get("issue") or "").strip() or None,
                "pages": _format_pages(biblio),
                "has_fulltext": item.get("has_fulltext"),
                "preprint_published_link": _resolve_preprint_link(item, doi),
                "peer_review_status": peer_review_status,
                "landing_page_url": prim_loc.get("landing_page_url"),
                "version_status": prim_loc.get("version"),
                "oa_status": oa_info.get("oa_status"),
                "fwci": item.get("fwci"),
                "citation_normalized_percentile": item.get("citation_normalized_percentile"),
                "countries_distinct_count": item.get("countries_distinct_count"),
                "institutions_distinct_count": item.get("institutions_distinct_count"),
                "grants": [
                    {
                        "funder_id": g.get("funder"),
                        "funder_name": g.get("funder_display_name"),
                        "award_id": g.get("award_id"),
                        "provider": "openalex",
                    }
                    for g in item.get("grants") or []
                    if g.get("funder_display_name") or g.get("funder") or g.get("award_id")
                ],
                "reference_count": (
                    len(item["referenced_works"])
                    if isinstance(item.get("referenced_works"), list)
                    else None
                ),
                "referenced_works": item.get("referenced_works"),
                "counts_by_year": item.get("counts_by_year"),
                "keywords": [
                    entry["display_name"]
                    for entry in item.get("keywords") or []
                    if entry.get("display_name")
                ],
                "research_domain": (primary_topic.get("domain") or {}).get("display_name"),
                "research_field": (primary_topic.get("field") or {}).get("display_name"),
                "research_subfield": (primary_topic.get("subfield") or {}).get("display_name"),
                "primary_topic": primary_topic.get("display_name"),
                "topics": [
                    entry.get("display_name")
                    for entry in item.get("topics") or []
                    if entry.get("display_name")
                ],
                "retraction_status": item.get("is_retracted"),
                "author_openalex_ids": [
                    (entry.get("author") or {}).get("id") for entry in authorships
                ],
                "corresponding_authors": [
                    (entry.get("author") or {}).get("display_name")
                    for entry in authorships
                    if entry.get("is_corresponding")
                    and (entry.get("author") or {}).get("display_name")
                ],
                "author_institutions": [
                    [
                        {
                            "id": inst.get("id"),
                            "ror": inst.get("ror"),
                            "name": inst.get("display_name"),
                            "country_code": inst.get("country_code"),
                            "type": inst.get("type"),
                        }
                        for inst in entry.get("institutions") or []
                        if inst.get("display_name")
                    ]
                    for entry in authorships
                ],
            },
        }

    def _reconstruct_abstract(self, inverted_index: dict[str, list[int]] | None) -> str | None:
        """Reconstruct abstract string from OpenAlex inverted index."""
        if not inverted_index:
            return None
        token_positions = []
        for word, positions in inverted_index.items():
            for pos in positions:
                token_positions.append((pos, word))
        token_positions.sort(key=lambda x: x[0])
        return " ".join([word for _, word in token_positions])
