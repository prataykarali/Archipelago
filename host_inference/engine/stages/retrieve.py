"""Stage I2 & I3: Candidate Retrieval, Provenance Normalization, and Error Isolation."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from ..corpus_titles import clean_bibliographic_title
from ..envelope import QueryPlan, RetrievalOutcome
from ..evidence_selection import MAX_ANCHOR_CITATIONS, select_catalog_passages
from ..provenance import format_canonical_title
from ..runtime_manifest import RuntimeManifest, load_runtime_manifest


class RetrievalBackendError(RuntimeError):
    """Explicit error raised when candidate retrieval fails due to backend I/O."""


def normalize_candidate_provenance(
    rec: dict[str, Any],
    manifest: RuntimeManifest | None = None,
) -> dict[str, Any]:
    """Ensure candidate citation carries clean title, offsets, and pinned HF/OA links."""
    mf = manifest or load_runtime_manifest()
    out = dict(rec)
    raw_doc_id = str(out.get("doc_id") or out.get("source_id") or "").strip()
    raw_title = str(out.get("doc_title") or out.get("source_title") or "").strip()
    cleaned_title = format_canonical_title(raw_doc_id, raw_title)
    if cleaned_title and cleaned_title != "Untitled Source":
        out["doc_title"] = cleaned_title
    elif raw_doc_id:
        out["doc_title"] = clean_bibliographic_title(raw_doc_id, raw_title)

    # Reconcile offset key mismatch (text_offset_start/end vs start_char/end_char).
    start_char = out.get("start_char")
    if start_char is None:
        start_char = out.get("text_offset_start")
    end_char = out.get("end_char")
    if end_char is None:
        end_char = out.get("text_offset_end")
    out["start_char"] = start_char
    out["end_char"] = end_char
    out["text_offset_start"] = start_char
    out["text_offset_end"] = end_char

    hf_path = str(out.get("hf_path") or "").strip()
    hf_repo = str(out.get("hf_repo") or mf.hf_library_repo).strip()
    page_num = out.get("page_number")
    if hf_path and not out.get("hf_dataset_url"):
        out["hf_dataset_url"] = mf.pinned_hf_resolve_url(
            hf_repo,
            hf_path,
            page_number=page_num if isinstance(page_num, int) and not isinstance(page_num, bool) else None,
        )
    if not out.get("external_url") and out.get("hf_dataset_url"):
        out["external_url"] = out["hf_dataset_url"]
    if (
        hf_path.lower().endswith(".pdf")
        and not out.get("reader_url")
        and isinstance(page_num, int)
        and not isinstance(page_num, bool)
        and page_num > 0
    ):
        out["reader_url"] = f"/read?doc={quote(hf_path, safe='')}&page={page_num}"
    if not out.get("corpus_tier"):
        cv = str(out.get("corpus_version") or "")
        if cv == "blue-serving-v1":
            out["corpus_tier"] = "BLUE_UNIFIED_HF"
        elif cv.startswith("corpus_v5_") or cv == mf.corpus_release_id:
            out["corpus_tier"] = "V5_DEV_STAGED_ONLY"
        else:
            out["corpus_tier"] = "LEGACY_ACTIVE_V4"
    return out


def retrieve_candidates(
    catalog: Any,
    plan: QueryPlan,
    *,
    concept_label: str = "",
    anchor_cid: str = "",
    max_candidates: int = max(MAX_ANCHOR_CITATIONS * 2, 6),
    open_access_only: bool | None = None,
    chunk_index: dict[tuple[str, str], dict[str, Any]] | None = None,
    safety_chain: Any = None,
    excluded_passage_ids: frozenset[str] | set[str] | None = None,
    manifest: RuntimeManifest | None = None,
) -> RetrievalOutcome:
    """Retrieve candidate passages and propagate retrieval errors explicitly (no empty masking)."""
    mf = manifest or load_runtime_manifest()
    if catalog is None:
        return RetrievalOutcome(
            ok=False,
            retrieval_method="unavailable",
            candidates=[],
            error_code="RETRIEVAL_CATALOG_MISSING",
            error_detail="Catalog instance is None.",
        )

    load_err = getattr(catalog, "last_load_error", None)
    passages = list(getattr(catalog, "passages", None) or [])
    if load_err and not passages:
        return RetrievalOutcome(
            ok=False,
            retrieval_method="unavailable",
            candidates=[],
            error_code="RETRIEVAL_LOAD_ERROR",
            error_detail=str(load_err),
        )

    try:
        hits = select_catalog_passages(
            catalog,
            plan.raw_query,
            concept_label=concept_label,
            anchor_cid=anchor_cid,
            max_citations=max_candidates,
            open_access_only=open_access_only,
            chunk_index=chunk_index,
            safety_chain=safety_chain,
            excluded_passage_ids=excluded_passage_ids,
        )
    except Exception as exc:
        return RetrievalOutcome(
            ok=False,
            retrieval_method="error",
            candidates=[],
            error_code="RETRIEVAL_EXCEPTION",
            error_detail=f"{type(exc).__name__}: {exc}",
        )

    normalized = [normalize_candidate_provenance(hit, manifest=mf) for hit in hits]
    method = str(normalized[0].get("retrieval_method") or "bm25_lexical") if normalized else "bm25_lexical"
    return RetrievalOutcome(
        ok=True,
        retrieval_method=method,
        candidates=normalized,
    )


__all__ = ["RetrievalBackendError", "normalize_candidate_provenance", "retrieve_candidates"]
