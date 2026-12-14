"""Citation payload for checksum-verified, source-linked V4 passages."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from .provenance import (
    CLAIM_SUPPORT_NOT_ASSESSED,
    EVIDENCE_STATE_RETRIEVED_UNASSESSED,
    SOURCE_KIND_VERIFIED_FULL_TEXT,
)

V4_CORPUS_PREFIX = "corpus_v4_"
V5_CORPUS_PREFIX = "corpus_v5_"
V5_RELEASE_ID = "460654496f423d88"  # pragma: allowlist secret


def _is_v5_corpus(corpus_version: str) -> bool:
    """Return True when corpus_version identifies a V5 release passage."""
    return corpus_version.startswith(V5_CORPUS_PREFIX) or corpus_version == V5_RELEASE_ID


def _has_valid_v5_locator(entry: dict[str, Any]) -> bool:
    """Verify exact (source_id, document_sha256, page, passage_id, start_char, end_char)."""
    source_id = str(entry.get("source_id") or "").strip()
    doc_sha = str(entry.get("document_sha256") or "").strip()
    passage_id = str(entry.get("passage_id") or "").strip()
    page = entry.get("page") or entry.get("page_number")
    start_char = entry.get("start_char")
    if start_char is None:
        start_char = entry.get("text_offset_start")
    end_char = entry.get("end_char")
    if end_char is None:
        end_char = entry.get("text_offset_end")
    if not source_id or not doc_sha or not passage_id:
        return False
    if not (isinstance(page, int) and not isinstance(page, bool) and page > 0):
        return False
    if not (isinstance(start_char, int) and not isinstance(start_char, bool) and start_char >= 0):
        return False
    return isinstance(end_char, int) and not isinstance(end_char, bool) and end_char > start_char


def build_v4_catalog_citation(
    entry: dict[str, Any],
    anchor_cid: str,
    index: int,
    *,
    retrieval_method: str,
    retrieval_score: float | None,
    passage_char_limit: int,
    excluded_passage_ids: frozenset[str] | set[str] | None = None,
) -> dict[str, Any] | None:
    """Keep source rights and exact locator metadata with V4/V5 retrieved passages."""
    corpus_version = str(entry.get("corpus_version") or "")
    is_v4 = corpus_version.startswith(V4_CORPUS_PREFIX)
    is_v5 = _is_v5_corpus(corpus_version)
    if not is_v4 and not is_v5:
        return None
    passage_id = str(entry.get("passage_id") or "").strip()
    if excluded_passage_ids and passage_id in excluded_passage_ids:
        return _unavailable_v4_citation(
            entry,
            index,
            reason="FIX02B unresolved locator exclusion",
        )
    if is_v5 and not _has_valid_v5_locator(entry):
        return _unavailable_v4_citation(
            entry,
            index,
            reason="V5 exact locator provenance incomplete",
        )
    source_url = str(entry.get("source_url") or "")
    parsed = urlparse(source_url)
    has_https_url = parsed.scheme == "https" and bool(parsed.netloc)
    if (
        (is_v4 and not has_https_url)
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
    doc_id = str(entry.get("doc_id") or entry.get("source_id") or "").strip()
    text = str(entry.get("text") or "")[:passage_char_limit]
    if not title or not doc_id or not passage_id or not text:
        return _unavailable_v4_citation(entry, index)
    resolved_url = (
        source_url if has_https_url else f"/api/page-view?doc_id={doc_id}&page={page or 1}"
    )
    locator = f", p. {page}" if page else f", {section}"
    start_val = entry.get("start_char")
    if start_val is None:
        start_val = entry.get("text_offset_start")
    end_val = entry.get("end_char")
    if end_val is None:
        end_val = entry.get("text_offset_end")
    citation: dict[str, Any] = {
        "label": f"[S{index}: {title}{locator}]",
        "evidence_id": f"S{index}",
        "source_type": "ingested_passage",
        "source_category": "oa_rights_reviewed_candidate",
        "source_kind": SOURCE_KIND_VERIFIED_FULL_TEXT,
        "evidence_state": EVIDENCE_STATE_RETRIEVED_UNASSESSED,
        "reader_resolvable": True,
        "page_verified": bool(page),
        "citation_verified": True,
        "is_pearson": False,
        "concept_id": str(entry.get("concept_id") or anchor_cid),
        "doc_id": doc_id,
        "source_id": str(entry.get("source_id") or doc_id),
        "document_sha256": str(entry.get("document_sha256") or ""),
        "start_char": start_val,
        "end_char": end_val,
        "text_offset_start": start_val,
        "text_offset_end": end_val,
        "chunk_id": passage_id,
        "canonical_passage_id": f"{doc_id}::{passage_id}",
        "provenance_status": ("v5_exact_locator_verified" if is_v5 else "v4_manifest_passage_id"),
        "chunk_provenance_match": "corpus_checksum_verified",
        "claim_support_status": CLAIM_SUPPORT_NOT_ASSESSED,
        "doc_title": title,
        "authors": str(entry.get("authors") or ""),
        "page_number": page,
        "printed_page": entry.get("printed_page"),
        "section": section or None,
        "url": resolved_url,
        "reader_url": resolved_url,
        "external_url": source_url if has_https_url else "",
        "source_url": source_url if has_https_url else "",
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
        "corpus_version": corpus_version,
        "retrieval_method": retrieval_method,
        "retrieval_score": retrieval_score,
        "verification_status": "Corpus checksum and passage ID verified; claim support unassessed",
        "status_level": "retrieved_unassessed",
        "access_status": "Source link available",
    }
    return citation


def _unavailable_v4_citation(
    entry: dict[str, Any],
    index: int,
    *,
    reason: str = "V4 source metadata or checksum incomplete",
) -> dict[str, Any]:
    """Suppress excerpts when required V4/V5 source, locator, or checksum metadata fails."""
    title = str(entry.get("source_title") or "Unverified source")
    return {
        "label": f"[S{index}: {title} (metadata incomplete)]",
        "evidence_id": f"S{index}",
        "source_type": "metadata_only",
        "source_kind": "metadata_only_record",
        "reader_resolvable": False,
        "citation_verified": False,
        "doc_id": str(entry.get("doc_id") or entry.get("source_id") or ""),
        "doc_title": title,
        "text_passage": "",
        "passage": "",
        "verification_status": reason,
        "access_status": "Requires verification",
    }
