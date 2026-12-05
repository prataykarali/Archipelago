"""Bounded scholarly discovery with conservative topic eligibility."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from archipelago.scholarly.discovery.google_research import google_research_search_url
from archipelago.scholarly.discovery.orchestrator import DiscoveryOrchestrator
from archipelago.scholarly.discovery.scholar_deeplink import generate_scholar_url
from archipelago.scholarly.intelligence.relevance_engine import (
    concept_anchor_coverage,
    disambiguate_query,
    evaluate_relevance,
)
from archipelago.scholarly.intelligence.search_dedup import (
    COMPARABLE_CITATION_PROVIDER,
    deduplicate_rows,
    sort_rows,
)
from archipelago.scholarly.intelligence.search_eligibility import (
    DEFAULT_TOP_K,
    MAX_TOP_K,
    QUERY_MODIFIERS,
    SORT_DEFINITIONS,
    assess_topic_eligibility,
    clean_scholarly_text,
    topic_matches,
    validate_options,
)
from archipelago.scholarly.intelligence.search_enrichment import (
    build_waterfall_selection,
    run_stage2_enrichment,
)
from archipelago.scholarly.intelligence.search_rows import build_paper_row
from archipelago.scholarly.intelligence.semantic_rerank import (
    rerank_candidates,
    semantic_rank_cutoff,
)

SOURCE_MULTIPLIER = 3
MAX_CANDIDATE_FETCH = 500
CANDIDATE_FETCH_BUFFER = 50
STRONG_SCORE_TOP_DIVISOR = 10
MIN_SEMANTIC_ANCHOR_COVERAGE = 0.5
STRONG_SEMANTIC_MARGIN = 1.1
MIN_RERANK_CONFIDENCE = 0.55
YEAR_PREFIX_LEN = 4


def discover(
    payload: dict[str, Any], orchestrator: DiscoveryOrchestrator | None = None
) -> dict[str, Any]:
    """Return source-linked, filtered papers with optional bounded OA full-text extraction."""
    options = validate_options(payload)
    engine = orchestrator or DiscoveryOrchestrator()
    search_query = " ".join(QUERY_MODIFIERS.sub(" ", options["topic"]).split()) or options["topic"]
    disambig = disambiguate_query(
        options["topic"],
        field_override=options.get("field")
        or (str(payload.get("domain")) if payload.get("domain") else None),
    )
    explicit_sources = (
        [str(s).strip() for s in payload["sources"] if str(s).strip()]
        if isinstance(payload.get("sources"), list)
        else None
    )
    fetch_limit = min(
        MAX_CANDIDATE_FETCH,
        max(options["top_k"] * SOURCE_MULTIPLIER, options["top_k"] + CANDIDATE_FETCH_BUFFER),
    )
    if explicit_sources is not None:
        candidates, sources = engine.discover_with_status(
            search_query, fetch_limit, explicit_sources=explicit_sources
        )
    elif orchestrator is None:
        candidates, sources = engine.discover_with_status(
            search_query,
            fetch_limit,
            resolved_domain=disambig["resolved_domain"],
        )
    else:
        candidates, sources = engine.discover_with_status(search_query, fetch_limit)

    semantic_scores, semantic_audit = rerank_candidates(options["topic"], candidates)
    semantic_cutoff = semantic_rank_cutoff(semantic_scores, semantic_audit.get("control_baseline"))
    strongest_scores = sorted(semantic_scores.values(), reverse=True)
    strong_semantic_cutoff = (
        strongest_scores[max(0, len(strongest_scores) // STRONG_SCORE_TOP_DIVISOR - 1)]
        if strongest_scores
        else None
    )
    control_baseline = semantic_audit.get("control_baseline")

    rows: list[dict[str, Any]] = []
    rel_eligible_by_prov: dict[str, int] = {}
    rel_rejected_by_prov: dict[str, dict[str, int]] = {}
    for candidate_index, candidate in enumerate(candidates):
        paper = candidate["paper"]
        clean_title = clean_scholarly_text(paper.title)
        clean_abstract = clean_scholarly_text(paper.abstract) if paper.abstract else None
        year = (
            int(paper.publication_date[:YEAR_PREFIX_LEN])
            if paper.publication_date and paper.publication_date[:YEAR_PREFIX_LEN].isdigit()
            else None
        )
        metadata = candidate.get("source_metadata") or {}
        if options["year_from"] and (year is None or year < options["year_from"]):
            continue
        if options["year_to"] and (year is None or year > options["year_to"]):
            continue
        if (
            options["open_access"] is not None
            and paper.is_open_access is not options["open_access"]
        ):
            continue
        if (
            options["paper_type"]
            and options["paper_type"].casefold() not in (paper.publication_type or "").casefold()
        ):
            continue
        if options["venue"] and options["venue"].casefold() not in (paper.venue or "").casefold():
            continue
        if options["author"] and not any(
            options["author"].casefold() in (a.name or "").casefold() for a in paper.authors
        ):
            continue
        if options["institution"] and not any(
            options["institution"].casefold() in (inst or "").casefold()
            for a in paper.authors
            for inst in (a.institutions or [])
        ):
            continue
        if (
            options["publisher"]
            and options["publisher"].casefold()
            not in str(metadata.get("publisher") or "").casefold()
        ):
            continue
        if (
            options["provider"]
            and options["provider"].casefold() not in str(candidate.get("source") or "").casefold()
        ):
            continue
        fields = " ".join(
            str(value) for value in (metadata.get("topics") or metadata.get("keywords") or [])
        )
        if options["field"] and options["field"].casefold() not in fields.casefold():
            continue

        rel_eval = evaluate_relevance(
            options["topic"], clean_title, clean_abstract, fields, metadata.get("research_domain")
        )
        eligible, eligibility_reason = assess_topic_eligibility(
            options["topic"], clean_title, clean_abstract, fields
        )
        model_score = semantic_scores.get(candidate_index)
        anchor_coverage = concept_anchor_coverage(options["topic"], clean_title, clean_abstract)
        if (
            not eligible
            and model_score is not None
            and semantic_cutoff is not None
            and model_score >= semantic_cutoff
            and (
                anchor_coverage >= MIN_SEMANTIC_ANCHOR_COVERAGE
                or (
                    strong_semantic_cutoff is not None
                    and model_score >= strong_semantic_cutoff
                    and isinstance(control_baseline, (int, float))
                    and model_score >= control_baseline + STRONG_SEMANTIC_MARGIN
                )
            )
            and (clean_abstract or anchor_coverage == 1.0)
            and not eligibility_reason.startswith("missing_central_concepts")
            and not eligibility_reason.startswith("field_mismatch")
        ):
            eligible = True
            eligibility_reason = "semantic_rerank_with_concept_anchor"
            rel_eval = {
                **rel_eval,
                "label": "RELEVANT",
                "eligible": True,
                "confidence": max(float(rel_eval.get("confidence") or 0.0), MIN_RERANK_CONFIDENCE),
                "reason": eligibility_reason,
                "semantic_model": semantic_audit.get("model"),
                "semantic_logit": model_score,
                "concept_anchor_coverage": anchor_coverage,
            }
        psrc = str(candidate.get("source") or "unknown")
        if not eligible:
            rej_map = rel_rejected_by_prov.setdefault(psrc, {})
            rej_map[eligibility_reason] = rej_map.get(eligibility_reason, 0) + 1
            continue
        rel_eligible_by_prov[psrc] = rel_eligible_by_prov.get(psrc, 0) + 1
        rows.append(
            build_paper_row(
                candidate,
                clean_title=clean_title,
                clean_abstract=clean_abstract,
                year=year,
                eligibility_reason=eligibility_reason,
                rel_eval=rel_eval,
            )
        )

    rows = deduplicate_rows(rows)
    sort_mode = options["sort"]
    sort_rows(rows, sort_mode)
    selected = rows[: options["top_k"]]
    for position, row in enumerate(selected, 1):
        row["collection_order"] = position

    retrieved_at = datetime.now(UTC).isoformat()
    stage2 = run_stage2_enrichment(
        selected,
        sources,
        engine,
        options,
        retrieved_at=retrieved_at,
        orchestrator_provided=orchestrator is not None,
        enable_fulltext=bool(payload.get("fetch_fulltext") is True),
    )
    selection = build_waterfall_selection(
        engine,
        selected,
        stage2["sources_out"],
        stage2["enrichment_audit"],
        rel_eligible_by_prov,
        rel_rejected_by_prov,
    )
    sort_info = SORT_DEFINITIONS[sort_mode]
    return {
        "schema": "archipelago.research_intelligence.v2",
        "export_format_version": "rich30.v1",
        "options": options,
        "retrieved_at": retrieved_at,
        "sources": stage2["sources_out"],
        "provider_selection": selection,
        "query_disambiguation": disambig,
        "semantic_rerank": semantic_audit,
        "enrichment_audit": stage2["enrichment_audit"],
        "enrichment_queue": stage2["enrichment_queue"],
        "provider_health": stage2["provider_health"],
        "fulltext_stats": stage2["fulltext_stats"],
        "google_scholar_url": generate_scholar_url(options["topic"]),
        "google_research_url": google_research_search_url(options["topic"]),
        "candidate_count": len(candidates),
        "filtered_count": len(rows),
        "ordering": "publication_date_desc" if sort_mode == "newest" else sort_mode,
        "sort_metadata": {
            "selected": sort_mode,
            "version": "archipelago.sort.v2",
            **sort_info,
            "collected_at": retrieved_at,
            "missing_policy": "missing_values_excluded_and_sorted_last_never_zero",
        },
        "author_collisions": stage2["collisions"],
        "papers": selected,
        "author_observations": stage2["author_obs"],
        "institutions": stage2.get("institutions") or [],
    }


__all__ = [
    "COMPARABLE_CITATION_PROVIDER",
    "DEFAULT_TOP_K",
    "MAX_TOP_K",
    "SORT_DEFINITIONS",
    "assess_topic_eligibility",
    "clean_scholarly_text",
    "discover",
    "topic_matches",
    "validate_options",
]
