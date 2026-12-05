"""Stage-2 multi-provider enrichment, >200 author queueing, and bounded OA full-text."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import os
import time
from typing import Any

from archipelago.scholarly.acquisition.artifact_fetcher import ArtifactFetcher
from archipelago.scholarly.acquisition.pdf_parser import PDFParser, parser_available
from archipelago.scholarly.acquisition.rights_resolver import RightsResolver
from archipelago.scholarly.contracts.field_status import FieldStatus, build_field_observation
from archipelago.scholarly.discovery.canonical_merge import (
    evaluate_citation_conflicts,
    record_citation_observation,
)
from archipelago.scholarly.discovery.extended_sources import fetch_opencitations_for_dois
from archipelago.scholarly.discovery.google_research import check_google_research_access
from archipelago.scholarly.intelligence.enrichment import (
    apply_author_collision_statuses,
    detect_author_collisions,
    enrich_authors,
    enrich_orcid_authors,
    enrich_papers_multi_provider,
    enrich_s2_authors,
    enrich_venues,
    orcid_author_observations,
    venue_observation,
)
from archipelago.scholarly.intelligence.enrichment_metrics import (
    enrich_author_observations_with_bibliometrics,
    enrich_papers_with_citation_metrics,
)
from archipelago.scholarly.intelligence.extraction import extract_evidence
from archipelago.scholarly.intelligence.institution_enrichment import enrich_institutions
from archipelago.scholarly.intelligence.search_waterfall import (
    build_provider_health,
    build_waterfall_selection,
)

STAGE2_MAX_WORKERS = 4
__all__ = ["build_waterfall_selection", "maybe_enrich_fulltext", "run_stage2_enrichment"]

MAX_LIVE_FULLTEXT_PAPERS = 3
LIVE_FULLTEXT_TIMEOUT_SECONDS = 8
LIVE_FULLTEXT_BUDGET_SECONDS = 15.0
LIVE_FULLTEXT_MAX_SIZE_MB = 15


def maybe_enrich_fulltext(
    selected: list[dict[str, Any]],
    *,
    enable_fulltext: bool,
    retrieved_at: str,
) -> dict[str, int]:
    """Optionally fetch and parse bounded OA PDFs in-memory, falling back gracefully."""
    stats = {"attempted": 0, "parsed": 0, "unavailable": 0, "fetch_failed": 0}
    if not enable_fulltext:
        return stats
    rights = RightsResolver()
    fetcher = ArtifactFetcher(max_size_mb=LIVE_FULLTEXT_MAX_SIZE_MB)
    parser = PDFParser()
    deadline = time.monotonic() + LIVE_FULLTEXT_BUDGET_SECONDS

    for row in selected:
        if stats["attempted"] >= MAX_LIVE_FULLTEXT_PAPERS or time.monotonic() >= deadline:
            break
        pdf_url = row.get("pdf_url") or row.get("oa_url")
        if not isinstance(pdf_url, str) or not pdf_url:
            continue
        access = rights.resolve_access(row.get("is_open_access"), row.get("license"), pdf_url)
        if not access["can_fetch_fulltext"]:
            continue
        if not parser_available():
            stats["unavailable"] += 1
            row["full_text_availability"] = "OA_PDF_AVAILABLE_NOT_FETCHED"
            row.setdefault("field_statuses", {})["full_text_availability"] = (
                build_field_observation(
                    "OA_PDF_AVAILABLE_NOT_FETCHED",
                    FieldStatus.SOURCE_UNAVAILABLE,
                    provider=row.get("source"),
                    source_url=pdf_url,
                    retrieval_timestamp=retrieved_at,
                    method="pymupdf_unavailable",
                ).to_dict()
            )
            continue
        stats["attempted"] += 1
        fetched = fetcher.fetch_pdf_bytes(pdf_url, timeout=LIVE_FULLTEXT_TIMEOUT_SECONDS)
        if not fetched:
            stats["fetch_failed"] += 1
            row.setdefault("field_statuses", {})["full_text_availability"] = (
                build_field_observation(
                    row.get("full_text_availability"),
                    FieldStatus.FETCH_FAILED,
                    provider=row.get("source"),
                    source_url=pdf_url,
                    retrieval_timestamp=retrieved_at,
                    method="oa_pdf_fetch",
                ).to_dict()
            )
            continue
        parsed_doc, parse_err = parser.safe_parse_pdf_bytes(fetched["bytes"], fetched["sha256"])
        if parsed_doc is None:
            stats["unavailable"] += 1
            err_status = (
                FieldStatus.SOURCE_UNAVAILABLE
                if parse_err == FieldStatus.SOURCE_UNAVAILABLE.value
                else FieldStatus.FETCH_FAILED
            )
            row.setdefault("field_statuses", {})["full_text_availability"] = (
                build_field_observation(
                    row.get("full_text_availability"),
                    err_status,
                    provider=row.get("source"),
                    source_url=pdf_url,
                    retrieval_timestamp=retrieved_at,
                    method="oa_pdf_parse",
                ).to_dict()
            )
            continue
        stats["parsed"] += 1
        found = extract_evidence(
            row.get("title") or "",
            row.get("abstract"),
            source_url=row.get("url") or pdf_url,
            parsed_doc=parsed_doc,
            source_metadata=row.get("source_metadata"),
        )
        for key in (
            "methods",
            "models",
            "datasets",
            "tasks",
            "evaluation_metrics",
            "benchmark_performance",
            "claims",
            "claim_status",
            "scientific_metadata",
            "reproducibility_integrity",
            "verified_extractions",
            "code_repo_urls",
            "dataset_repo_urls",
        ):
            row[key] = found[key]
        row.setdefault("field_statuses", {}).update(found["field_statuses"])
        row["full_text_availability"] = "OA_FULLTEXT_FETCHED_AND_PARSED"
        row["evidence_status"] = "FULLTEXT_PARSED"
        row["pdf_sha256"] = fetched["sha256"]
        row["field_statuses"]["full_text_availability"] = build_field_observation(
            "OA_FULLTEXT_FETCHED_AND_PARSED",
            FieldStatus.VERIFIED,
            provider=row.get("source"),
            source_url=pdf_url,
            retrieval_timestamp=retrieved_at,
            method="oa_pdf_parse",
        ).to_dict()
    return stats


def run_stage2_enrichment(
    selected: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    engine: Any,
    options: dict[str, Any],
    *,
    retrieved_at: str,
    orchestrator_provided: bool,
    enable_fulltext: bool = False,
) -> dict[str, Any]:
    """Run uncapped Stage-2 paper/author/venue/institution/OpenCitations enrichment and queueing."""
    enrichment_audit: dict[str, Any] = {"providers": {}, "secondary_matches": {}}
    enrichment_queue: list[dict[str, Any]] = []
    institutions: list[dict[str, Any]] = []
    reporting_year = datetime.now(UTC).year

    if not orchestrator_provided:
        session = engine.sources.session
        oc_dois = [str(r["doi"]) for r in selected if r.get("doi")]

        def _run_papers() -> dict[str, Any]:
            try:
                return enrich_papers_multi_provider(selected, session=session)
            except Exception:
                return {"providers": {}, "secondary_matches": {}}

        def _run_oc() -> dict[str, dict[str, Any]]:
            try:
                return fetch_opencitations_for_dois(session, oc_dois) if oc_dois else {}
            except Exception:
                return {}

        def _run_gr() -> dict[str, Any]:
            try:
                return check_google_research_access(session, options["topic"])
            except Exception:
                return {"source": "google_research", "status": "unavailable"}

        with ThreadPoolExecutor(max_workers=STAGE2_MAX_WORKERS) as pool:
            f_papers = pool.submit(_run_papers)
            f_oc = pool.submit(_run_oc)
            f_gr = pool.submit(_run_gr)
            enrichment_audit = f_papers.result()
            oc_map = f_oc.result()
            gr_status = f_gr.result()
        sources_out = [*sources, gr_status]

        oa_queue: list[dict[str, Any]] = []
        s2_queue: list[dict[str, Any]] = []
        orcid_queue: list[dict[str, Any]] = []

        def _run_venues() -> dict[str, dict[str, Any]]:
            try:
                return enrich_venues(selected, session=session)
            except Exception:
                return {}

        def _run_oa_authors() -> list[dict[str, Any]]:
            try:
                return enrich_authors(selected, session=session, queue_out=oa_queue)
            except Exception:
                return []

        def _run_s2_authors() -> list[dict[str, Any]]:
            try:
                return enrich_s2_authors(selected, session=session, queue_out=s2_queue)
            except Exception:
                return []

        def _run_orcid_authors() -> dict[str, Any]:
            try:
                return enrich_orcid_authors(selected, session=session, queue_out=orcid_queue)
            except Exception:
                return {}

        with ThreadPoolExecutor(max_workers=STAGE2_MAX_WORKERS) as pool:
            f_venues = pool.submit(_run_venues)
            f_oa = pool.submit(_run_oa_authors)
            f_s2 = pool.submit(_run_s2_authors)
            f_orcid = pool.submit(_run_orcid_authors)
            enriched_venues = f_venues.result()
            oa_authors = f_oa.result()
            s2_authors = f_s2.result()
            orcid_map = f_orcid.result()

        enrichment_queue.extend(oa_queue)
        enrichment_queue.extend(s2_queue)
        enrichment_queue.extend(orcid_queue)

        orcid_obs = orcid_author_observations(orcid_map)
        author_obs = oa_authors + s2_authors + orcid_obs
        for obs in author_obs:
            orc = str(obs.get("orcid") or "").rsplit("/", 1)[-1]
            if orc and orc in orcid_map:
                obs["orcid_verified"] = True
                obs["orcid_url"] = orcid_map[orc]["orcid_url"]

        try:
            institutions = enrich_institutions(selected, author_obs=author_obs, session=session)
        except Exception:
            institutions = []
    else:
        enriched_venues = {}
        oc_map = {}
        sources_out = list(sources)
        author_obs = []
        institutions = enrich_institutions(selected, author_obs=author_obs, session=None)

    fulltext_stats = maybe_enrich_fulltext(
        selected,
        enable_fulltext=(
            enable_fulltext or os.getenv("ARCHIPELAGO_LIVE_FULLTEXT", "").strip() == "1"
        ),
        retrieved_at=retrieved_at,
    )

    collisions = detect_author_collisions(selected)
    apply_author_collision_statuses(author_obs, collisions)

    for row in selected:
        row["venue_details"] = venue_observation(row, retrieved_at, enriched_venues)
        row["retrieved_at"] = row["retrieved_at"] or retrieved_at
        doi_key = str(row.get("doi") or "").strip().lower()
        if doi_key and doi_key in oc_map and oc_map[doi_key].get("count") is not None:
            record_citation_observation(
                row,
                "opencitations",
                oc_map[doi_key]["count"],
                fetched_at=retrieved_at,
            )
            evaluate_citation_conflicts(row)
        disc_set = set(row.get("discovered_by") or [])
        enriched_provs: list[str] = []
        for p in row.get("provenance") or []:
            stype = p.get("source_type")
            ctype = str(p.get("contribution_type") or "")
            if (
                stype
                and ctype == "stage2_enrichment"
                and stype not in disc_set
                and stype not in enriched_provs
            ):
                enriched_provs.append(stype)
        row["enriched_by"] = enriched_provs

    enrich_papers_with_citation_metrics(
        selected, reporting_year=reporting_year, retrieved_at=retrieved_at
    )
    enrich_author_observations_with_bibliometrics(
        selected,
        author_obs,
        session=None if orchestrator_provided else engine.sources.session,
        reporting_year=reporting_year,
        retrieved_at=retrieved_at,
    )

    return {
        "sources_out": sources_out,
        "author_obs": author_obs,
        "institutions": institutions,
        "collisions": collisions,
        "enrichment_audit": enrichment_audit,
        "enrichment_queue": enrichment_queue,
        "provider_health": build_provider_health(
            sources_out, enrichment_audit, recorded_at=retrieved_at
        ),
        "fulltext_stats": fulltext_stats,
    }
