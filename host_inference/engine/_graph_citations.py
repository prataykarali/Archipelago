"""Citation record builder helper extracted from host_inference/engine/graph.py."""

from __future__ import annotations

from typing import Any

from ._graph_config import PASSAGE_CHAR_LIMIT
from .constants import FORMULAS
from .corpus_titles import clean_bibliographic_title
from .docmap import hf_doc_path
from .evidence_selection import verify_chunk_provenance
from .source_resolution import (
    SOURCE_CAT_PEARSON,
    SOURCE_CAT_TOC_INDEX,
    resolve_source_target,
)
from .withdrawal import withdrawal_notice_for_doc, withdrawn_documents


def build_graph_cite_record(
    graph: Any,
    cid: str,
    query: str = "",
    index: int = 1,
    source_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the structured citation record the chat payload carries."""
    retired = withdrawn_documents()
    source, all_withdrawn = graph.best_live_source(cid, query or getattr(graph, "_query", ""))
    if source_override is not None and source_override in (graph.nodes.get(cid) or {}).get(
        "sources", []
    ):
        override_raw_doc = str(source_override.get("doc_id") or "").strip()
        override_canonical_doc = hf_doc_path(override_raw_doc)
        if override_raw_doc not in retired and override_canonical_doc not in retired:
            source, all_withdrawn = source_override, False
    raw_page = (source or {}).get("page_number")
    raw_page_int: int | None = None
    if raw_page and not all_withdrawn and not isinstance(raw_page, bool):
        try:
            parsed_page = int(raw_page)
            if parsed_page > 0:
                raw_page_int = parsed_page
        except (TypeError, ValueError):
            raw_page_int = None
    chunk_id = (source or {}).get("chunk_id")
    raw_doc_id = str((source or {}).get("doc_id") or "")
    doc_id = hf_doc_path(raw_doc_id)
    if not doc_id and not all_withdrawn and cid in FORMULAS:
        _formula, filename, _formula_page = FORMULAS[cid]
        doc_id = f"papers/{filename}"
    raw_title = str((source or {}).get("title") or "").strip()
    resolved = resolve_source_target(
        raw_doc_id=raw_doc_id,
        canonical_doc_id=doc_id,
        page_number=raw_page_int if source else None,
        title=raw_title,
        all_withdrawn=bool(all_withdrawn),
    )
    source_category = str(resolved["source_category"])
    source_type = str(resolved["source_type"])
    reader_resolvable = bool(resolved["reader_resolvable"])
    page = resolved["page_number"]
    hf_url = str(resolved["url"] or "") if source else ""
    name = resolved["resolved_title"] or (doc_id.split("/")[-1] if doc_id else "")

    if not name or all_withdrawn:
        label = ""
    elif source_category == SOURCE_CAT_PEARSON and hf_url:
        label = f"[S{index}: {name} (Pearson catalogue-only — institutional login)]"
    elif source_category == SOURCE_CAT_TOC_INDEX:
        label = f"[S{index}: {name} (TOC/index metadata only)]"
    elif hf_url:
        label = f"[S{index}: {name}{f', #page={page}' if page else ''}]"
    else:
        label = f"[S{index}: {name} (source unavailable — metadata only)]"

    doc_title = resolved["resolved_title"] or raw_title
    if not resolved["is_pearson"] and (doc_id or doc_title):
        doc_title = clean_bibliographic_title(doc_id, doc_title)
    authors = (source or {}).get("authors") or ""
    if "FlashAttention" in doc_id or "upload_cb7badb2" in raw_doc_id:
        if not doc_title:
            doc_title = (
                "FlashAttention: Fast and Memory-Efficient Exact Attention with IO-Awareness"
            )
        if not authors:
            authors = "Tri Dao, Daniel Y. Fu, Stefano Ermon, Atri Rudra, Christopher Ré"
    passage_text = ((source or {}).get("text_passage") or "")[:PASSAGE_CHAR_LIMIT]
    provenance = verify_chunk_provenance(
        raw_doc_id=raw_doc_id,
        canonical_doc_id=doc_id,
        chunk_id=chunk_id,
        page_number=page,
        hf_url=hf_url,
        text_passage=passage_text,
        all_withdrawn=bool(all_withdrawn),
        chunk_index=graph._chunk_provenance_index,
        source_category=source_category,
        reader_resolvable=reader_resolvable,
    )
    return {
        "label": label,
        "evidence_id": f"S{index}",
        "source_type": source_type,
        "source_category": source_category,
        "reader_resolvable": reader_resolvable,
        "page_verified": bool(resolved["page_verified"]),
        "is_pearson": bool(resolved["is_pearson"]),
        "book_id": str(resolved["book_id"] or ""),
        "book_type": str(resolved["book_type"] or ""),
        "hf_path": str(resolved["hf_path"] or ""),
        "concept_id": cid,
        "doc_id": doc_id,
        "chunk_id": chunk_id,
        "canonical_passage_id": provenance["canonical_passage_id"],
        "provenance_status": provenance["provenance_status"],
        "chunk_provenance_match": provenance["chunk_provenance_match"],
        "claim_support_status": provenance["claim_support_status"],
        "doc_title": doc_title,
        "authors": authors,
        "page_number": page,
        "printed_page": (source or {}).get("printed_page"),
        "pdf_url": hf_url,
        "url": hf_url,
        "reader_url": str(resolved.get("reader_url") or hf_url),
        "external_url": str(resolved.get("external_url") or ""),
        "hf_repo": str(resolved.get("hf_repo") or ""),
        "passage_id": chunk_id or "",
        "text_offset_start": (source or {}).get("text_offset_start"),
        "text_offset_end": (source or {}).get("text_offset_end"),
        "withdrawn": bool(all_withdrawn),
        "notice": withdrawal_notice_for_doc(doc_id) if all_withdrawn else "",
        "text_passage": passage_text,
        "passage": passage_text,
        "section": (source or {}).get("section") or (source or {}).get("section_title"),
        "doi": (source or {}).get("doi"),
        "publication_year": (source or {}).get("publication_year"),
        "source_provider": (source or {}).get("source_provider"),
        "retrieved_at": (source or {}).get("retrieved_at"),
        "verification_status": provenance["verification_status"],
        "status_level": provenance["status_level"],
        "access_status": str(resolved["access_status"]),
    }
