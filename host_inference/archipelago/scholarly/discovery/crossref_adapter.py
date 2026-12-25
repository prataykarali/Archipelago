"""Crossref Discovery & DOI Authority Adapter.

Authoritative DOI metadata, funding, license, and update status resolver.
"""

from __future__ import annotations

import hashlib
import html
import json
import logging
import re
from typing import Any
import urllib.parse
import urllib.request

from archipelago.scholarly.contracts.okf_models import (
    PaperAuthor,
    PaperIdentifiers,
    PaperRecord,
    ProvenancePointer,
)

logger = logging.getLogger("archipelago.scholarly.crossref")


MAX_UNESCAPE_PASSES = 3
MIN_DATE_YEAR_LEN = 4


def _unescape_text(raw: str | None) -> str:
    """Decode single- or multi-encoded HTML entities until stable."""
    text = str(raw or "")
    for _ in range(MAX_UNESCAPE_PASSES):
        decoded = html.unescape(text)
        if decoded == text:
            break
        text = decoded
    return " ".join(text.split()).strip()


def _format_date_parts(parts: Any) -> str | None:
    """Format Crossref date-parts preserving exact YYYY / YYYY-MM / YYYY-MM-DD precision."""
    if not isinstance(parts, list) or not parts:
        return None
    row = parts[0]
    if not isinstance(row, list) or not row or not isinstance(row[0], int):
        return None
    year = row[0]
    if len(row) >= 3 and isinstance(row[1], int) and isinstance(row[2], int):
        return f"{year:04d}-{row[1]:02d}-{row[2]:02d}"
    if len(row) >= 2 and isinstance(row[1], int):
        return f"{year:04d}-{row[1]:02d}"
    return f"{year:04d}"


def _clean_author_name(raw: str) -> str:
    """Normalize whitespace, HTML entities, and stray comma-glued tokens in author names."""
    unescaped = _unescape_text(raw)
    spaced = re.sub(r",(?=[A-Za-z])", ", ", unescaped)
    return " ".join(spaced.split()).strip(" ,;") or "Unknown"


class CrossrefAdapter:
    """Adapter for Crossref REST API."""

    def __init__(self, polite_email: str = "researcher@archipelago.local"):
        self.polite_email = polite_email
        self.base_url = "https://api.crossref.org/works"
        self.headers = {"User-Agent": f"Archipelago-Research-Platform/1.1 (mailto:{polite_email})"}

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Search Crossref works for query."""
        params = urllib.parse.urlencode(
            {
                "query": query,
                "rows": min(limit, 20),
            }
        )
        url = f"{self.base_url}?{params}"
        req = urllib.request.Request(url, headers=self.headers)

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw_bytes = resp.read()
                raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()
                payload = json.loads(raw_bytes.decode("utf-8"))

                results = []
                for item in payload.get("message", {}).get("items", []):
                    results.append(self._transform_item(item, raw_sha256))
                return results
        except Exception as e:
            logger.error("Crossref search failed for '%s': %s", query, e)
            return []

    def resolve_doi(self, doi: str) -> dict[str, Any] | None:
        """Resolve authoritative metadata for an exact DOI."""
        clean_doi = doi.replace("https://doi.org/", "").strip()
        url = f"{self.base_url}/{urllib.parse.quote(clean_doi)}"
        req = urllib.request.Request(url, headers=self.headers)

        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw_bytes = resp.read()
                raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()
                payload = json.loads(raw_bytes.decode("utf-8"))
                return self._transform_item(payload.get("message", {}), raw_sha256)
        except Exception as e:
            logger.warning("Crossref resolution failed for DOI '%s': %s", doi, e)
            return None

    def _transform_item(self, item: dict[str, Any], raw_sha256: str) -> dict[str, Any]:
        doi = item.get("DOI")
        title_list = item.get("title", [])
        title = _unescape_text(title_list[0]) if title_list else "Untitled"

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
                        _unescape_text(aff.get("name")) for aff in a.get("affiliation", []) if aff.get("name")
                    ],
                )
            )

        print_date = _format_date_parts((item.get("published-print") or {}).get("date-parts"))
        issued_date = _format_date_parts((item.get("issued") or {}).get("date-parts"))
        online_date = _format_date_parts((item.get("published-online") or {}).get("date-parts"))
        pub_date = print_date or issued_date or online_date

        # PDF or content link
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

        raw_venue = (
            item.get("container-title", [None])[0]
            if item.get("container-title")
            else item.get("publisher")
        )
        venue_clean = _unescape_text(raw_venue) if raw_venue else None

        paper = PaperRecord(
            title=title,
            abstract=item.get("abstract"),
            identifiers=PaperIdentifiers(doi=doi),
            authors=authors,
            venue=venue_clean,
            publication_date=pub_date,
            publication_type=item.get("type"),
            license=item.get("license", [{}])[0].get("URL") if item.get("license") else None,
        )

        first_online_date = online_date
        if (
            online_date
            and pub_date
            and online_date[:MIN_DATE_YEAR_LEN].isdigit()
            and pub_date[:MIN_DATE_YEAR_LEN].isdigit()
            and int(online_date[:MIN_DATE_YEAR_LEN]) > int(pub_date[:MIN_DATE_YEAR_LEN])
        ):
            # Ignore late archive-migration deposit dates (e.g., 2012-06-18 on a 2007 conference paper).
            first_online_date = None
        updates = item.get("update-to") or []
        is_retracted = any(
            isinstance(u, dict) and str(u.get("type") or "").lower() == "retraction"
            for u in updates
        )
        return {
            "source": "crossref",
            "paper": paper,
            "provenance": prov,
            "raw_sha256": raw_sha256,
            "citation_count": item.get("is-referenced-by-count"),
            "pdf_url": pdf_url,
            "source_metadata": {
                "publisher": _unescape_text(item.get("publisher")) if item.get("publisher") else None,
                "subtitle": (item.get("subtitle") or [None])[0],
                "venue_issn": item.get("ISSN"),
                "venue_isbn": item.get("ISBN"),
                "first_online_date": first_online_date,
                "retraction_status": True if is_retracted else None,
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
                "publication_versions": item.get("relation"),
            },
        }
