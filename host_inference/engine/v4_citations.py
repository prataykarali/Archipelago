"""Citation payload for checksum-verified, source-linked V4 passages."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from .provenance import (
    CLAIM_SUPPORT_NOT_ASSESSED,
    EVIDENCE_STATE_RETRIEVED_UNASSESSED,
    SOURCE_KIND_VERIFIED_FULL_TEXT,
)


def build_v4_catalog_citation(
    entry: dict[str, Any],
    anchor_cid: str,
    index: int,
    *,
    retrieval_method: str,
    retrieval_score: float | None,
    passage_char_limit: int,
) -> dict[str, Any] | None:
    """Keep source rights and locator metadata with a V4 retrieved passage."""
    if not str(entry.get("corpus_version") or "").startswith("corpus_v4_"):
        return None
    source_url = str(entry.get("source_url") or "")
    parsed = urlparse(source_url)
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or not entry.get("corpus_checksum_verified")
        or not entry.get("license")
        or not entry.get("attribution_notice")
    ):
        return _unavailable_v4_citation(entry, index)
    page = entry.get("page") or entry.get("page_number")
    page = page if isinstance(page, int) and page > 0 else None
    section = str(entry.get("section_title") or "").strip()
    if not page and not section:
        return _unavailable_v4_citation(entry, index)
    title = str(entry.get("source_title") or "").strip()
    doc_id = str(entry.get("doc_id") or "").strip()
    passage_id = str(entry.get("passage_id") or "").strip()
    text = str(entry.get("text") or "")[:passage_char_limit]
    if not title or not doc_id or not passage_id or not text:
        return _unavailable_v4_citation(entry, index)
    locator = f", p. {page}" if page else f", {section}"
    return {
        "label": f"[S{index}: {title}{locator}]",
        "evidence_id": f"S{index}",
        "source_type": "ingested_passage",
        "source_category": "oa_rights_reviewed_candidate",
        "source_kind": SOURCE_KIND_VERIFIED_FULL_TEXT,
        "evidence_state": EVIDENCE_STATE_RETRIEVED_UNASSESSED,
        "reader_resolvable": True,
        "page_verified": bool(page),
        "is_pearson": False,
        "concept_id": str(entry.get("concept_id") or anchor_cid),
        "doc_id": doc_id,
        "chunk_id": passage_id,
        "canonical_passage_id": f"{doc_id}::{passage_id}",
        "provenance_status": "v4_manifest_passage_id",
        "chunk_provenance_match": "corpus_checksum_verified",
        "claim_support_status": CLAIM_SUPPORT_NOT_ASSESSED,
        "doc_title": title,
        "authors": str(entry.get("authors") or ""),
        "page_number": page,
        "printed_page": entry.get("printed_page"),
        "section": section or None,
        "url": source_url,
        "reader_url": source_url,
        "external_url": source_url,
        "source_url": source_url,
        "source_version": str(entry.get("source_version") or ""),
        "license": str(entry.get("license") or ""),
        "license_url": str(entry.get("license_url") or ""),
        "rights_evidence_url": str(entry.get("rights_evidence_url") or ""),
        "attribution_notice": str(entry.get("attribution_notice") or ""),
        "withdrawn": False,
        "notice": "Retrieved passage; claim support has not been assessed.",
        "text_passage": text,
        "passage": text,
        "domain": str(entry.get("domain") or ""),
        "corpus_version": str(entry.get("corpus_version") or ""),
        "retrieval_method": retrieval_method,
        "retrieval_score": retrieval_score,
        "verification_status": "Corpus checksum and passage ID verified; claim support unassessed",
        "status_level": "retrieved_unassessed",
        "access_status": "Source link available",
    }


def _unavailable_v4_citation(entry: dict[str, Any], index: int) -> dict[str, Any]:
    """Suppress excerpts when required V4 source or checksum metadata is absent."""
    title = str(entry.get("source_title") or "Unverified V4 source")
    return {
        "label": f"[S{index}: {title} (metadata incomplete)]",
        "evidence_id": f"S{index}",
        "source_type": "metadata_only",
        "source_kind": "metadata_only_record",
        "reader_resolvable": False,
        "doc_id": str(entry.get("doc_id") or ""),
        "doc_title": title,
        "text_passage": "",
        "passage": "",
        "verification_status": "V4 source metadata or checksum incomplete",
        "access_status": "Requires verification",
    }
