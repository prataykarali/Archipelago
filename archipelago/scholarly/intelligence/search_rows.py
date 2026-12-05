"""Canonical paper row construction with unified FieldStatus provenance."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus, build_field_observation
from archipelago.scholarly.discovery.canonical_merge import (
    evaluate_citation_conflicts,
    record_citation_observation,
)
from archipelago.scholarly.discovery.google_research import classify_google_research_paper
from archipelago.scholarly.discovery.scholar_deeplink import scholar_verification_metadata
from archipelago.scholarly.intelligence.extraction import extract_evidence
from archipelago.scholarly.intelligence.search_eligibility import VALID_DOI

RETRACT_SUPPORTED_PROVIDERS = frozenset({"openalex", "crossref", "europe_pmc", "pubmed"})


def _resolve_fulltext_availability(
    paper: Any, metadata: dict[str, Any], pdf_url: str | None
) -> tuple[str, FieldStatus]:
    if metadata.get("fulltext_parsed") is True:
        return "OA_FULLTEXT_FETCHED_AND_PARSED", FieldStatus.VERIFIED
    if paper.is_open_access is True and (pdf_url or paper.oa_url or metadata.get("has_fulltext")):
        return "OA_PDF_AVAILABLE_NOT_FETCHED", FieldStatus.VERIFIED
    if paper.is_open_access is False:
        return "CLOSED_ACCESS_METADATA_ONLY", FieldStatus.LICENSE_RESTRICTED
    if paper.abstract:
        return "ABSTRACT_AND_METADATA_ONLY", FieldStatus.SOURCE_UNAVAILABLE
    return "ABSTRACT_AND_METADATA_ONLY", FieldStatus.NOT_REPORTED


def _resolve_peer_review_status(
    pub_vs_preprint: str, metadata: dict[str, Any], pub_type: str | None
) -> tuple[str | None, FieldStatus]:
    explicit = metadata.get("peer_review_status")
    if isinstance(explicit, str) and explicit:
        return explicit, FieldStatus.VERIFIED
    if pub_vs_preprint == "preprint":
        return "preprint_not_peer_reviewed", FieldStatus.DERIVED
    if (pub_type or "").casefold() in {"journal-article", "proceedings-article", "article"}:
        return "peer_reviewed", FieldStatus.DERIVED
    return None, FieldStatus.NOT_REPORTED


def _build_paper_field_statuses(
    *,
    paper: Any,
    metadata: dict[str, Any],
    pub_vs_preprint: str,
    primary_source: str | None,
    source_url: str | None,
    valid_doi: str | None,
    found: dict[str, Any],
    fulltext_state: tuple[str, FieldStatus],
    peer_review_state: tuple[str | None, FieldStatus],
    preprint_link: str | None,
) -> dict[str, Any]:
    statuses: dict[str, Any] = dict(found.get("field_statuses") or {})
    prov = primary_source
    is_preprint = pub_vs_preprint == "preprint"

    for key, val in (
        ("volume", metadata.get("volume")),
        ("issue", metadata.get("issue")),
        ("pages", metadata.get("pages")),
    ):
        st = (
            FieldStatus.VERIFIED
            if val
            else (FieldStatus.NOT_APPLICABLE if is_preprint else FieldStatus.NOT_REPORTED)
        )
        statuses[key] = build_field_observation(
            val, st, provider=prov, source_url=source_url, method="provider_biblio"
        ).to_dict()

    pp_st = (
        FieldStatus.VERIFIED
        if preprint_link
        else (FieldStatus.NOT_REPORTED if is_preprint else FieldStatus.NOT_APPLICABLE)
    )
    statuses["preprint_published_link"] = build_field_observation(
        preprint_link, pp_st, provider=prov, source_url=source_url, method="version_link"
    ).to_dict()
    statuses["full_text_availability"] = build_field_observation(
        fulltext_state[0],
        fulltext_state[1],
        provider=prov,
        source_url=paper.oa_url or source_url,
        method="rights_and_oa_check",
    ).to_dict()
    statuses["peer_review_status"] = build_field_observation(
        peer_review_state[0],
        peer_review_state[1],
        provider=prov,
        source_url=source_url,
        method="publication_type_inference",
    ).to_dict()

    supports_integrity = prov in RETRACT_SUPPORTED_PROVIDERS
    for integ_key in ("retraction_status", "correction_status", "eoc_status"):
        raw_val = metadata.get(integ_key)
        if raw_val is not None:
            st = FieldStatus.VERIFIED
        elif supports_integrity:
            st = FieldStatus.NOT_REPORTED
        else:
            st = FieldStatus.PROVIDER_UNSUPPORTED
        statuses[integ_key] = build_field_observation(
            raw_val, st, provider=prov, source_url=source_url, method="provider_integrity_check"
        ).to_dict()

    statuses["doi"] = build_field_observation(
        valid_doi,
        FieldStatus.VERIFIED if valid_doi else FieldStatus.NOT_REPORTED,
        provider=prov,
        source_url=source_url,
        method="doi_validation",
    ).to_dict()
    return statuses


def build_paper_row(
    candidate: dict[str, Any],
    *,
    clean_title: str,
    clean_abstract: str | None,
    year: int | None,
    eligibility_reason: str,
    rel_eval: dict[str, Any],
) -> dict[str, Any]:
    """Build normalized discovery row with FieldStatus provenance and single-provider citations."""
    paper = candidate["paper"]
    metadata = candidate.get("source_metadata") or {}
    provenance = [candidate.get("provenance")]
    provenance.extend(entry.get("provenance") for entry in (candidate.get("merge_history") or []))
    source_links = []
    for pidx, p in enumerate(provenance):
        if p is not None and hasattr(p, "model_dump"):
            dumped = p.model_dump(mode="json")
            dumped["contribution_type"] = "discovery_primary" if pidx == 0 else "discovery_merged"
            source_links.append(dumped)

    doi = paper.identifiers.doi
    valid_doi = doi if doi and VALID_DOI.fullmatch(doi) else None
    review = list(candidate.get("identity_review") or [])
    if doi and not valid_doi:
        review.append("invalid_doi_from_provider")
    source_url = next((p.get("source_url") for p in source_links if p.get("source_url")), None)
    access_hint = FieldStatus.LICENSE_RESTRICTED.value if paper.is_open_access is False else None
    found = extract_evidence(
        clean_title,
        clean_abstract,
        source_url=source_url,
        source_metadata=metadata,
        access_status=access_hint,
    )
    fetched = [p.get("fetched_at") for p in source_links if p.get("fetched_at")]
    pub_vs_preprint = (
        "preprint"
        if (paper.publication_type or "").casefold() == "preprint"
        or (
            paper.identifiers.arxiv_id
            and not valid_doi
            and (paper.venue or "").casefold() == "arxiv"
        )
        else ("published" if (valid_doi or paper.publication_type) else "unknown")
    )

    preprint_link = metadata.get("preprint_published_link")
    if not preprint_link and candidate.get("version_relationships"):
        preprint_link = (candidate["version_relationships"][0] or {}).get("published_doi")
        if preprint_link and not str(preprint_link).startswith("http"):
            preprint_link = f"https://doi.org/{preprint_link}"

    fulltext_state = _resolve_fulltext_availability(paper, metadata, candidate.get("pdf_url"))
    peer_review_state = _resolve_peer_review_status(
        pub_vs_preprint, metadata, paper.publication_type
    )
    scholar_meta = scholar_verification_metadata(
        clean_title, paper.authors[0].name if paper.authors else None
    )
    missing_identity = [
        reason
        for cond, reason in (
            (not clean_title, "missing_title"),
            (not paper.authors, "missing_authors"),
            (year is None, "missing_year"),
            (not (source_url or valid_doi), "missing_url_or_doi"),
            (not source_links, "missing_provenance"),
        )
        if cond
    ]
    discovered_by = list(
        candidate.get("discovered_by")
        or ([candidate.get("source")] if candidate.get("source") else [])
    )
    evidence_completeness = sum(
        bool(val)
        for val in (
            clean_abstract,
            valid_doi,
            metadata.get("methods") or found["methods"],
            metadata.get("datasets") or found["datasets"],
            metadata.get("evaluation_metrics") or found["evaluation_metrics"],
            metadata.get("grants"),
            metadata.get("referenced_works"),
        )
    )
    field_statuses = _build_paper_field_statuses(
        paper=paper,
        metadata=metadata,
        pub_vs_preprint=pub_vs_preprint,
        primary_source=candidate.get("source"),
        source_url=source_url,
        valid_doi=valid_doi,
        found=found,
        fulltext_state=fulltext_state,
        peer_review_state=peer_review_state,
        preprint_link=preprint_link,
    )

    row_obj: dict[str, Any] = {
        "paper_id": paper.paper_id,
        "title": clean_title,
        "subtitle": metadata.get("subtitle"),
        "year": year,
        "publication_date": paper.publication_date,
        "first_online_date": metadata.get("first_online_date"),
        "doi": valid_doi,
        "identifiers": paper.identifiers.model_dump(mode="json"),
        "arxiv_version": metadata.get("arxiv_version"),
        "authors": [a.model_dump(mode="json") for a in paper.authors],
        "venue": paper.venue,
        "volume": metadata.get("volume"),
        "issue": metadata.get("issue"),
        "pages": metadata.get("pages"),
        "publication_type": paper.publication_type,
        "published_vs_preprint": pub_vs_preprint,
        "preprint_published_link": preprint_link,
        "language": paper.language,
        "abstract": clean_abstract,
        "is_open_access": paper.is_open_access,
        "oa_status": metadata.get("oa_status"),
        "version_status": metadata.get("version_status"),
        "full_text_availability": fulltext_state[0],
        "peer_review_status": peer_review_state[0],
        "url": source_url,
        "landing_page_url": metadata.get("landing_page_url"),
        **scholar_meta,
        "citation_observations": list(candidate.get("citation_observations") or []),
        "fwci": metadata.get("fwci"),
        "citation_normalized_percentile": metadata.get("citation_normalized_percentile"),
        "influential_citations": metadata.get("influential_citations"),
        "references": metadata.get("referenced_works") or [],
        "reference_count": metadata.get("reference_count"),
        "source_metadata": metadata,
        "topics": metadata.get("topics") or metadata.get("keywords") or [],
        "primary_topic": metadata.get("primary_topic"),
        "research_domain": metadata.get("research_domain"),
        "research_field": metadata.get("research_field") or metadata.get("research_domain"),
        "research_subfield": metadata.get("research_subfield"),
        "methods": metadata.get("methods") or found["methods"],
        "models": found["models"],
        "datasets": metadata.get("datasets") or found["datasets"],
        "tasks": found["tasks"],
        "evaluation_metrics": metadata.get("evaluation_metrics") or found["evaluation_metrics"],
        "benchmark_performance": found["benchmark_performance"],
        "claims": found["claims"],
        "claim_status": found["claim_status"],
        "scientific_metadata": found["scientific_metadata"],
        "reproducibility_integrity": found["reproducibility_integrity"],
        "verified_extractions": found["verified_extractions"],
        "field_statuses": field_statuses,
        "code_repo_urls": found["code_repo_urls"],
        "dataset_repo_urls": found["dataset_repo_urls"],
        "grants": metadata.get("grants") or [],
        "corresponding_authors": metadata.get("corresponding_authors") or [],
        "author_institutions": metadata.get("author_institutions") or [],
        "countries_distinct_count": metadata.get("countries_distinct_count"),
        "institutions_distinct_count": metadata.get("institutions_distinct_count"),
        "author_ids": metadata.get("author_openalex_ids") or [],
        "publisher": metadata.get("publisher"),
        "license": paper.license,
        "oa_url": paper.oa_url,
        "pdf_url": candidate.get("pdf_url"),
        "retrieved_at": max(fetched) if fetched else None,
        "retraction_status": metadata.get("retraction_status"),
        "correction_status": metadata.get("correction_status"),
        "eoc_status": metadata.get("eoc_status"),
        "coi_declaration": (found["reproducibility_integrity"] or {}).get("coi_declaration") or [],
        "provenance": source_links,
        "source": candidate.get("source"),
        "primary_provider": candidate.get("primary_provider") or candidate.get("source"),
        "contributing_providers": list(
            candidate.get("contributing_providers")
            or ([candidate.get("source")] if candidate.get("source") else [])
        ),
        "provider_records": dict(candidate.get("provider_records") or {}),
        "field_provenance": dict(candidate.get("field_provenance") or {}),
        "conflicting_observations": list(candidate.get("conflicting_observations") or []),
        "version_relationships": list(candidate.get("version_relationships") or []),
        "identity_match_confidence": candidate.get("identity_match_confidence")
        or "single_provider",
        "evidence_status": (
            "REFERENCE_METADATA_AVAILABLE"
            if metadata.get("referenced_works")
            else "ABSTRACT_AVAILABLE"
            if paper.abstract
            else "METADATA_ONLY"
        ),
        "eligibility_reason": eligibility_reason,
        "relevance_classification": rel_eval,
        "identity_review": review,
        "discovered_by": discovered_by,
        "enriched_by": [],
        "standard_eligible": len(missing_identity) == 0,
        "standard_exclusion_reasons": missing_identity,
        "evidence_completeness_score": evidence_completeness,
    }
    if not row_obj["citation_observations"]:
        record_citation_observation(
            row_obj,
            candidate.get("source"),
            candidate.get("citation_count"),
            source_url=source_url,
        )
        for entry in candidate.get("merge_history") or []:
            record_citation_observation(row_obj, entry.get("source"), entry.get("citation_count"))
    evaluate_citation_conflicts(row_obj)
    cit_count = row_obj.get("citation_count")
    current_yr = datetime.now(UTC).year
    row_obj["citations_per_year"] = (
        round(cit_count / max(1, current_yr - year + 1), 2)
        if isinstance(cit_count, int) and isinstance(year, int)
        else None
    )
    row_obj["google_research"] = classify_google_research_paper(row_obj)
    return row_obj
