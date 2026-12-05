"""arXiv Preprint Discovery Adapter.

Fetches CS and AI preprints via the official arXiv API with version history and direct PDF links.
"""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any
import urllib.parse
import xml.etree.ElementTree as ET

import requests

from archipelago.scholarly.contracts.okf_models import (
    PaperAuthor,
    PaperIdentifiers,
    PaperRecord,
    ProvenancePointer,
)
from archipelago.scholarly.discovery.resilient_http import reliability_client

logger = logging.getLogger("archipelago.scholarly.arxiv")

MAX_ARXIV_RESULTS = 100
ARXIV_TIMEOUT_SECONDS = 15
ARXIV_TTL_SECONDS = 900.0
DATE_PREFIX_LENGTH = 10
CODE_URL_RE = re.compile(
    r"https?://(?:github\.com|gitlab\.com|huggingface\.co)/[^\s,;)\]>]+", re.IGNORECASE
)


class ArXivAdapter:
    """Adapter for arXiv programmatic API."""

    def __init__(self, session: requests.Session | None = None) -> None:
        self.base_url = "https://export.arxiv.org/api/query"
        self.session = session or requests.Session()
        self.ns = {
            "atom": "http://www.w3.org/2005/Atom",
            "arxiv": "http://arxiv.org/schemas/atom",
        }

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Search arXiv preprints for query via ProviderReliabilityClient."""
        clean_q = re.sub(r"[^\w\s]", " ", query).strip()
        is_real = isinstance(self.session, requests.Session)
        resp, err = reliability_client().get(
            self.session,
            "arxiv",
            self.base_url,
            params={
                "search_query": f"all:{clean_q}",
                "max_results": min(max(1, limit), MAX_ARXIV_RESULTS),
                "sortBy": "relevance",
                "sortOrder": "descending",
            },
            headers={"User-Agent": "Archipelago-arXiv-Adapter/1.0"},
            timeout=ARXIV_TIMEOUT_SECONDS,
            ttl_seconds=ARXIV_TTL_SECONDS if is_real else 0.0,
            max_retries=1 if is_real else 0,
            use_circuit_breaker=is_real,
        )
        if resp is None or not getattr(resp, "ok", False):
            logger.error("arXiv search failed for '%s': %s", query, err)
            return []
        try:
            raw_bytes = getattr(resp, "content", b"")
            raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()
            root = ET.fromstring(raw_bytes)
        except ET.ParseError as exc:
            logger.error("arXiv XML parse failed for '%s': %s", query, exc)
            return []

        results: list[dict[str, Any]] = []
        for entry in root.findall("atom:entry", self.ns):
            transformed = self._transform_entry(entry, raw_sha256)
            if transformed:
                results.append(transformed)
        return results

    def _transform_entry(self, entry: ET.Element, raw_sha256: str) -> dict[str, Any] | None:
        id_el = entry.find("atom:id", self.ns)
        if id_el is None or not id_el.text:
            return None
        raw_id_url = id_el.text.strip()
        arxiv_id = raw_id_url.split("/abs/")[-1] if "/abs/" in raw_id_url else raw_id_url

        title_el = entry.find("atom:title", self.ns)
        title = " ".join((title_el.text or "").split()) if title_el is not None else "Untitled"

        summary_el = entry.find("atom:summary", self.ns)
        abstract = " ".join((summary_el.text or "").split()) if summary_el is not None else None

        pub_el = entry.find("atom:published", self.ns)
        pub_date = pub_el.text[:DATE_PREFIX_LENGTH] if pub_el is not None and pub_el.text else None
        upd_el = entry.find("atom:updated", self.ns)
        updated_date = (
            upd_el.text[:DATE_PREFIX_LENGTH] if upd_el is not None and upd_el.text else None
        )

        ver_match = re.search(r"(v\d+)$", arxiv_id)
        arxiv_version = ver_match.group(1) if ver_match else None
        categories = [
            cat.attrib["term"]
            for cat in entry.findall("atom:category", self.ns)
            if cat.attrib.get("term")
        ]

        authors = []
        for a_el in entry.findall("atom:author", self.ns):
            name_el = a_el.find("atom:name", self.ns)
            if name_el is not None and name_el.text:
                authors.append(PaperAuthor(name=name_el.text.strip()))

        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
        for link in entry.findall("atom:link", self.ns):
            if link.attrib.get("title") == "pdf":
                pdf_url = link.attrib.get("href", pdf_url)
                break
        parsed_pdf = urllib.parse.urlparse(pdf_url)
        if parsed_pdf.scheme == "http" and parsed_pdf.hostname in {"arxiv.org", "export.arxiv.org"}:
            pdf_url = parsed_pdf._replace(scheme="https").geturl()

        doi_el = entry.find("arxiv:doi", self.ns)
        doi = doi_el.text.strip() if doi_el is not None and doi_el.text else None
        journal_ref_el = entry.find("arxiv:journal_ref", self.ns)
        journal_ref = (
            " ".join((journal_ref_el.text or "").split())
            if journal_ref_el is not None and journal_ref_el.text
            else None
        )
        comment_el = entry.find("arxiv:comment", self.ns)
        comment = (
            " ".join((comment_el.text or "").split())
            if comment_el is not None and comment_el.text
            else None
        )
        comment_urls = CODE_URL_RE.findall(comment or "")
        preprint_published_link = f"https://doi.org/{doi}" if doi else None

        prov = ProvenancePointer(
            source_type="arxiv",
            artifact_sha256=raw_sha256,
            source_record_id=arxiv_id,
            source_url=raw_id_url,
        )

        paper = PaperRecord(
            title=title,
            abstract=abstract,
            identifiers=PaperIdentifiers(
                arxiv_id=arxiv_id,
                doi=doi,
            ),
            authors=authors,
            venue=journal_ref or "arXiv",
            publication_date=pub_date,
            publication_type="preprint",
            is_open_access=True,
            oa_url=raw_id_url,
        )

        return {
            "source": "arxiv",
            "paper": paper,
            "provenance": prov,
            "raw_sha256": raw_sha256,
            "citation_count": None,
            "pdf_url": pdf_url,
            "source_metadata": {
                "arxiv_version": arxiv_version,
                "updated_date": updated_date,
                "first_online_date": pub_date,
                "categories": categories,
                "topics": categories,
                "journal_ref": journal_ref,
                "comment": comment,
                "comment_code_urls": comment_urls,
                "preprint_published_link": preprint_published_link,
                "peer_reviewed": False,
                "peer_review_status": "preprint_not_peer_reviewed",
                "published_vs_preprint": "preprint",
                "has_fulltext": True,
                "landing_page_url": raw_id_url,
            },
        }
