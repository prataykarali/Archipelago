"""Crossref Discovery & DOI Authority Adapter.

Authoritative DOI metadata, funding, license, and update status resolver.
"""

from __future__ import annotations

import hashlib
import html
import logging
import re
from typing import Any
import urllib.parse

import requests

from archipelago.scholarly.contracts.okf_models import (
    PaperAuthor,
    PaperIdentifiers,
    PaperRecord,
    ProvenancePointer,
)
from archipelago.scholarly.discovery.resilient_http import reliability_client

logger = logging.getLogger("archipelago.scholarly.crossref")

MAX_CROSSREF_ROWS = 100
CROSSREF_TIMEOUT_SECONDS = 15
CROSSREF_RESOLVE_TIMEOUT_SECONDS = 12
CROSSREF_TTL_SECONDS = 900.0
PEER_REVIEWED_TYPES = frozenset({"journal-article", "proceedings-article"})
CORRECTION_TYPES = frozenset({"correction", "erratum", "corrigendum"})


def _clean_author_name(raw: str) -> str:
    """Normalize whitespace, HTML entities, and stray comma-glued tokens in author names."""
    unescaped = html.unescape(raw or "")
    spaced = re.sub(r",(?=[A-Za-z])", ", ", unescaped)
    return " ".join(spaced.split()).strip(" ,;") or "Unknown"


def _preprint_published_link(relations: dict[str, Any] | None) -> str | None:
    if not isinstance(relations, dict):
        return None
    for key in ("is-preprint-of", "has-preprint", "is-version-of"):
        entries = relations.get(key) or []
        if isinstance(entries, list) and entries:
            first = entries[0]
            if isinstance(first, dict) and first.get("id"):
                ident = str(first["id"]).strip()
                if str(first.get("id-type") or "").lower() == "doi" or ident.startswith("10."):
                    return f"https://doi.org/{ident}"
                return ident
    return None


class CrossrefAdapter:
    """Adapter for Crossref REST API."""

    def __init__(
        self,
        polite_email: str = "researcher@archipelago.local",
        session: requests.Session | None = None,
    ) -> None:
        self.polite_email = polite_email
        self.session = session or requests.Session()
        self.base_url = "https://api.crossref.org/works"
        self.headers = {"User-Agent": f"Archipelago-Research-Platform/1.1 (mailto:{polite_email})"}

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Search Crossref works for query via ProviderReliabilityClient."""
        is_real = isinstance(self.session, requests.Session)
        resp, err = reliability_client().get(
            self.session,
            "crossref",
            self.base_url,
            params={"query": query, "rows": min(max(1, limit), MAX_CROSSREF_ROWS)},
            headers=self.headers,
            timeout=CROSSREF_TIMEOUT_SECONDS,
            ttl_seconds=CROSSREF_TTL_SECONDS if is_real else 0.0,
            max_retries=1 if is_real else 0,
            use_circuit_breaker=is_real,
        )
        if resp is None or not getattr(resp, "ok", False):
            logger.error("Crossref search failed for '%s': %s", query, err)
            return []
        try:
            raw_bytes = getattr(resp, "content", b"")
            raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()
            payload = resp.json()
        except ValueError as exc:
            logger.error("Crossref JSON decode failed for '%s': %s", query, exc)
            return []
        return [
            self._transform_item(item, raw_sha256)
            for item in (payload.get("message") or {}).get("items", [])
            if isinstance(item, dict)
        ]

    def resolve_doi(self, doi: str) -> dict[str, Any] | None:
        """Resolve authoritative metadata for an exact DOI via ProviderReliabilityClient."""
        clean_doi = doi.replace("https://doi.org/", "").strip()
        url = f"{self.base_url}/{urllib.parse.quote(clean_doi)}"
        is_real = isinstance(self.session, requests.Session)
        resp, err = reliability_client().get(
            self.session,
            "crossref",
            url,
            headers=self.headers,
            timeout=CROSSREF_RESOLVE_TIMEOUT_SECONDS,
            ttl_seconds=CROSSREF_TTL_SECONDS if is_real else 0.0,
            max_retries=1 if is_real else 0,
            use_circuit_breaker=is_real,
        )
        if resp is None or not getattr(resp, "ok", False):
            logger.warning("Crossref resolution failed for DOI '%s': %s", doi, err)
            return None
        try:
            raw_bytes = getattr(resp, "content", b"")
            raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()
            payload = resp.json()
            return self._transform_item(payload.get("message", {}), raw_sha256)
        except ValueError as exc:
            logger.warning("Crossref JSON decode failed for DOI '%s': %s", doi, exc)
            return None

    def _transform_item(self, item: dict[str, Any], raw_sha256: str) -> dict[str, Any]:
        doi = item.get("DOI")
        title_list = item.get("title", [])
        title = title_list[0] if title_list else "Untitled"

        authors = []
        for a in item.get("author", []):
            given = str(a.get("given") or "").strip()
            family = str(a.get("family") or "").strip()
            raw_name = f"{given} {family}".strip() or str(a.get("name") or "").strip()
            full_name = _clean_author_name(raw_name)
            authors.append(
                PaperAuthor(
                    name=full_name,
                    orcid=a.get("ORCID"),
                    institutions=[
                        aff.get("name") for aff in a.get("affiliation", []) if aff.get("name")
                    ],
                )
            )

        issued = item.get("issued", {}).get("date-parts", [[None]])[0]
        pub_date = None
        if issued and issued[0]:
            year = issued[0]
            month = issued[1] if len(issued) > 1 and issued[1] else 1
            day = issued[2] if len(issued) > 2 and issued[2] else 1
            pub_date = f"{year:04d}-{month:02d}-{day:02d}"

        links = item.get("link", [])
        pdf_url = None
        for link in links:
            if link.get("content-type") == "application/pdf":
                pdf_url = link.get("URL")
                break

        prov = ProvenancePointer(
            source_type="crossref",
            artifact_sha256=raw_sha256,
            source_record_id=doi,
            json_pointer=f"/message/items/{doi}",
            source_url=f"https://doi.org/{doi}" if doi else None,
        )

        cr_type = str(item.get("type") or "").casefold()
        if cr_type == "posted-content":
            peer_review_status: str | None = "preprint_not_peer_reviewed"
        elif cr_type in PEER_REVIEWED_TYPES:
            peer_review_status = "peer_reviewed"
        elif cr_type == "peer-review":
            peer_review_status = "peer_review_record"
        else:
            peer_review_status = None

        is_oa_raw = item.get("is-open-access")
        license_url = item.get("license", [{}])[0].get("URL") if item.get("license") else None
        paper = PaperRecord(
            title=title,
            abstract=item.get("abstract"),
            identifiers=PaperIdentifiers(doi=doi),
            authors=authors,
            venue=(
                item.get("container-title", [None])[0]
                if item.get("container-title")
                else item.get("publisher")
            ),
            publication_date=pub_date,
            publication_type=item.get("type"),
            language=str(item.get("language") or "en").strip() or "en",
            is_open_access=is_oa_raw if isinstance(is_oa_raw, bool) else None,
            license=license_url,
        )

        online_parts = (item.get("published-online") or {}).get("date-parts", [[None]])[0]
        first_online_date = None
        if online_parts and online_parts[0]:
            om = online_parts[1] if len(online_parts) > 1 and online_parts[1] else 1
            od = online_parts[2] if len(online_parts) > 2 and online_parts[2] else 1
            first_online_date = f"{online_parts[0]:04d}-{om:02d}-{od:02d}"
        updates = item.get("update-to") or []
        update_types = {
            str(u.get("type") or "").strip().lower() for u in updates if isinstance(u, dict)
        }
        is_retracted = "retraction" in update_types
        is_corrected = bool(update_types & CORRECTION_TYPES)
        is_eoc = "expression-of-concern" in update_types
        relations = item.get("relation")

        return {
            "source": "crossref",
            "paper": paper,
            "provenance": prov,
            "raw_sha256": raw_sha256,
            "citation_count": item.get("is-referenced-by-count"),
            "pdf_url": pdf_url,
            "source_metadata": {
                "publisher": item.get("publisher"),
                "subtitle": (item.get("subtitle") or [None])[0],
                "venue_issn": item.get("ISSN"),
                "venue_isbn": item.get("ISBN"),
                "volume": str(item.get("volume") or "").strip() or None,
                "issue": str(item.get("issue") or "").strip() or None,
                "pages": str(item.get("page") or item.get("article-number") or "").strip() or None,
                "first_online_date": first_online_date,
                "retraction_status": bool(is_retracted),
                "correction_status": bool(is_corrected),
                "eoc_status": bool(is_eoc),
                "peer_review_status": peer_review_status,
                "preprint_published_link": _preprint_published_link(relations),
                "landing_page_url": item.get("URL"),
                "keywords": item.get("subject") or [],
                "grants": [
                    {
                        "funder_id": f.get("DOI"),
                        "funder_name": f.get("name"),
                        "award_id": ", ".join(f.get("award") or []) or None,
                        "provider": "crossref",
                    }
                    for f in item.get("funder") or []
                    if f.get("name") or f.get("DOI")
                ],
                "reference_count": item.get("reference-count"),
                "referenced_works": [
                    ref.get("DOI") for ref in item.get("reference") or [] if ref.get("DOI")
                ],
                "publication_versions": relations,
            },
        }
