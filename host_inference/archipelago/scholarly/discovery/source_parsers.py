"""Response container, status mapping, and payload parsers for live discovery."""

from __future__ import annotations

from dataclasses import dataclass, field
import html
import json
import re
from typing import Any
import xml.etree.ElementTree as ET

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.contracts.okf_models import (
    PaperAuthor,
    PaperIdentifiers,
    PaperRecord,
    ProvenancePointer,
)
from archipelago.scholarly.discovery.arxiv_adapter import ArXivAdapter
from archipelago.scholarly.discovery.crossref_adapter import CrossrefAdapter
from archipelago.scholarly.discovery.openalex_adapter import OpenAlexAdapter

PAPER_TYPES = frozenset(
    {
        "article",
        "journal-article",
        "proceedings-article",
        "posted-content",
        "preprint",
        "report",
        "dissertation",
        "peer-review",
        "review",
    }
)


def map_source_field_status(status: str) -> str:
    """Map internal source status strings into canonical FieldStatus values."""
    mapping = {
        "live": FieldStatus.VERIFIED.value,
        "live_empty": FieldStatus.NOT_REPORTED.value,
        "live_partial": FieldStatus.PARTIAL_COVERAGE.value,
        "rate_limited": FieldStatus.RATE_LIMITED.value,
        "request_failed": FieldStatus.FETCH_FAILED.value,
        "http_error": FieldStatus.FETCH_FAILED.value,
        "parse_failed": FieldStatus.FETCH_FAILED.value,
        "blocked_bot_challenge": FieldStatus.SOURCE_UNAVAILABLE.value,
        "not_configured": FieldStatus.SOURCE_UNAVAILABLE.value,
        "unavailable": FieldStatus.SOURCE_UNAVAILABLE.value,
    }
    return mapping.get(status, FieldStatus.SOURCE_UNAVAILABLE.value)


@dataclass
class SourceResponse:
    """One actual upstream request, including failure or empty-result state."""

    source: str
    requested_at: str
    status: str
    records: list[dict[str, Any]] = field(default_factory=list)
    raw_body: bytes | None = None
    raw_sha256: str | None = None
    request_id: str | None = None
    http_status: int | None = None
    error: str | None = None
    rate_limited: bool = False
    pages_fetched: int = 0
    method: str = "official_api"
    field_status: str = FieldStatus.NOT_REPORTED.value

    def summary(self) -> dict[str, Any]:
        """Return safe report fields without raw response content."""
        return {
            "source": self.source,
            "requested_at": self.requested_at,
            "status": self.status,
            "field_status": self.field_status or map_source_field_status(self.status),
            "method": self.method,
            "record_count": len(self.records),
            "pages_fetched": self.pages_fetched,
            "raw_sha256": self.raw_sha256,
            "request_id": self.request_id,
            "http_status": self.http_status,
            "error": self.error,
            "rate_limited": self.rate_limited,
        }


def parse_semantic_scholar_item(item: dict[str, Any], digest: str) -> dict[str, Any]:
    """Normalize a Semantic Scholar Graph API paper object."""
    identifiers = item.get("externalIds") or {}
    paper_id = item["paperId"]
    pdf = item.get("openAccessPdf") or {}
    raw_journal = item.get("journal")
    journal: dict[str, Any] = raw_journal if isinstance(raw_journal, dict) else {}
    venue = item.get("venue") or journal.get("name")
    pub_types = item.get("publicationTypes") or []
    peer_review_status = (
        "preprint_not_peer_reviewed"
        if any("preprint" in str(pt).casefold() for pt in pub_types) or identifiers.get("ArXiv")
        else ("peer_reviewed" if venue else None)
    )
    paper = PaperRecord(
        title=item["title"],
        abstract=item.get("abstract"),
        authors=[PaperAuthor(name=a["name"]) for a in item.get("authors") or [] if a.get("name")],
        venue=venue,
        publication_date=f"{item['year']}-01-01" if item.get("year") else None,
        identifiers=PaperIdentifiers(
            doi=identifiers.get("DOI"),
            arxiv_id=identifiers.get("ArXiv"),
            pmid=identifiers.get("PubMed"),
            semantic_scholar_id=paper_id,
        ),
        is_open_access=item.get("isOpenAccess"),
        oa_url=pdf.get("url"),
    )
    return {
        "source": "semantic_scholar",
        "paper": paper,
        "provenance": ProvenancePointer(
            source_type="semantic_scholar",
            artifact_sha256=digest,
            source_record_id=paper_id,
            source_url=item.get("url"),
        ),
        "raw_sha256": digest,
        "citation_count": item.get("citationCount"),
        "pdf_url": pdf.get("url"),
        "source_metadata": {
            "volume": str(journal.get("volume") or "").strip() or None,
            "pages": str(journal.get("pages") or "").strip() or None,
            "has_fulltext": bool(pdf.get("url")),
            "peer_review_status": peer_review_status,
            "reference_count": item.get("referenceCount"),
            "influential_citations": item.get("influentialCitationCount"),
            "research_domain": item.get("fieldsOfStudy"),
            "publication_types": pub_types,
            "author_s2_ids": [a.get("authorId") for a in item.get("authors") or []],
        },
    }


def parse_provider_page(
    source: str,
    body: bytes,
    digest: str,
    *,
    openalex: OpenAlexAdapter,
    crossref: CrossrefAdapter,
    arxiv: ArXivAdapter,
) -> tuple[list[dict[str, Any]], int]:
    """Parse one response page for OpenAlex, Crossref, arXiv, or Semantic Scholar."""
    if source == "arxiv":
        root = ET.fromstring(body)
        entries = root.findall("atom:entry", arxiv.ns)
        parsed = [item for entry in entries if (item := arxiv._transform_entry(entry, digest))]
        return parsed, len(entries)
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("expected_json_object")
    if data.get("error") or data.get("status") == "error":
        raise ValueError(
            f"provider_error_payload:{data.get('error') or data.get('message') or 'error'}"
        )
    if source == "openalex":
        raw_items = data.get("results")
        if not isinstance(raw_items, list):
            raise KeyError("results")
        parsed = [
            openalex._transform_item(item, digest)
            for item in raw_items
            if isinstance(item, dict) and item.get("type") in PAPER_TYPES and item.get("title")
        ]
        return parsed, len(raw_items)
    if source == "crossref":
        msg = data.get("message")
        if not isinstance(msg, dict) or not isinstance(msg.get("items"), list):
            raise KeyError("items")
        raw_items = msg["items"]
        parsed = [
            crossref._transform_item(item, digest)
            for item in raw_items
            if isinstance(item, dict) and item.get("type") in PAPER_TYPES and item.get("title")
        ]
        return parsed, len(raw_items)
    raw_items = data.get("data")
    if not isinstance(raw_items, list):
        raise KeyError("data")
    parsed = [
        parse_semantic_scholar_item(item, digest)
        for item in raw_items
        if isinstance(item, dict)
        and item.get("title")
        and item.get("paperId")
        and "Book" not in (item.get("publicationTypes") or [])
    ]
    return parsed, len(raw_items)


_HTML_TAG_RE = re.compile(r"<[^>]+>")
_NULL_PREFIX_RE = re.compile(r"^(?:null|none|undefined|n/a)\b[\s:,-]*", re.I)
_DATE_PREFIX_LEN = 10


def clean_openaire_title(raw: str) -> str:
    """Decode HTML entities, strip markup tags, and normalize whitespace."""
    unescaped = html.unescape(raw or "")
    stripped = _HTML_TAG_RE.sub(" ", unescaped)
    return " ".join(stripped.split())


def clean_openaire_author(raw: str) -> str | None:
    """Remove placeholder tokens like 'null ' without altering real names."""
    cleaned = html.unescape(raw or "").strip()
    while True:
        updated = _NULL_PREFIX_RE.sub("", cleaned).strip()
        if updated == cleaned:
            break
        cleaned = updated
    cleaned = " ".join(cleaned.split())
    if not cleaned or cleaned.casefold() in {"null", "none", "undefined", "n/a", "unknown"}:
        return None
    return cleaned


def parse_openaire_item(item: dict[str, Any], raw_sha: str, prov_fn: Any) -> dict[str, Any] | None:
    """Normalize a single OpenAIRE Graph API researchProduct into a candidate dict."""
    raw_title = str(item.get("mainTitle") or "").strip()
    title = clean_openaire_title(raw_title)
    if not title:
        return None
    pids = item.get("pids") or []
    doi = next(
        (
            str(p.get("value")).strip()
            for p in pids
            if isinstance(p, dict) and (p.get("scheme") or "").lower() == "doi" and p.get("value")
        ),
        None,
    )
    oa_id = str(item.get("id") or "").strip() or None
    raw_authors = [
        str(a.get("fullName")).strip()
        for a in (item.get("authors") or [])
        if isinstance(a, dict) and a.get("fullName")
    ]
    authors = [
        PaperAuthor(name=cleaned)
        for raw_a in raw_authors
        if (cleaned := clean_openaire_author(raw_a))
    ]
    desc = item.get("descriptions") or []
    abstract = clean_openaire_title(str(desc[0])) if desc and isinstance(desc[0], str) else None
    projects = [
        {
            "funder": (p.get("funding") or [{}])[0].get("shortName")
            if isinstance(p.get("funding"), list) and p.get("funding")
            else None,
            "award_id": p.get("code"),
            "title": p.get("title"),
        }
        for p in (item.get("projects") or [])
        if isinstance(p, dict)
    ]
    access = ((item.get("bestAccessRight") or {}).get("label") or "").lower()
    is_oa = True if "open" in access else (False if access else None)
    url = f"https://explore.openaire.eu/search/publication?pid={oa_id}" if oa_id else None
    container = item.get("container") or {}
    paper = PaperRecord(
        title=title,
        identifiers=PaperIdentifiers(doi=doi, openaire_id=oa_id),
        abstract=abstract,
        authors=authors,
        venue=str(container.get("name") or "").strip() or None,
        publication_date=str(item.get("publicationDate") or "").strip()[:_DATE_PREFIX_LEN] or None,
        publication_type=str(item.get("type") or "publication").lower(),
        is_open_access=is_oa,
    )
    return {
        "source": "openaire",
        "paper": paper,
        "provenance": prov_fn("openaire", oa_id or doi, url, raw_sha),
        "citation_count": None,
        "source_metadata": {
            "openaire_id": oa_id,
            "raw_title": raw_title if raw_title != title else None,
            "grants": projects,
            "oa_status": access or None,
            "volume": str(container.get("vol") or "").strip() or None,
            "issue": str(container.get("iss") or "").strip() or None,
            "pages": str(container.get("sp") or "").strip() or None,
            "landing_page_url": url,
        },
    }
