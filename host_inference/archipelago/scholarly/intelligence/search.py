"""Bounded scholarly discovery with conservative topic eligibility."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor, wait
import copy
from datetime import UTC, datetime
import html
import logging
import os
import re
import time
from typing import Any

import requests

from archipelago.scholarly.discovery.canonicalizer import normalize_title
from archipelago.scholarly.discovery.google_research import (
    classify_google_research_paper,
    google_research_search_url,
)
from archipelago.scholarly.discovery.orchestrator import DiscoveryOrchestrator
from archipelago.scholarly.discovery.scholar_deeplink import generate_scholar_url

from .enrichment import (
    detect_author_collisions,
    enrich_authors,
    enrich_icite_papers,
    enrich_papers_multi_provider,
    enrich_venues,
    orcid_author_observations,
    venue_observation,
)
from .extraction import extract_evidence
from .relevance_engine import disambiguate_query, evaluate_relevance
from .standard_validation import valid_standard_paper

logger = logging.getLogger(__name__)

DEFAULT_TOP_K = 30
MAX_TOP_K = 500
DISPLAY_PAPER_CAP = 30
SOURCE_MULTIPLIER = 1.5
MAX_CANDIDATE_FETCH = 500
STAGE2_WALL_BUDGET_SECONDS = 8.0
STAGE2_MAX_WORKERS = 4
STAGE2_BACKFILL_BUDGET_SECONDS = 2.5
DEFAULT_ENRICHMENT_PAPER_CAP = 30
MAX_ENRICHMENT_PAPER_CAP = 500
DEFERRED_BACKGROUND_STATUS = "deferred_background"
TIMEOUT_PARTIAL_STATUS = "timeout_partial"
SSM_QUERY_RE = re.compile(r"\b(?:state[- ]space|space state) models?\b", re.IGNORECASE)
SSM_EVIDENCE_RE = re.compile(
    r"\b(?:state[- ]space (?:models?|modelling|modeling|networks?)|"
    r"structured state space|selective state space|mamba|s4)\b",
    re.IGNORECASE,
)
COMPARABLE_CITATION_PROVIDER = "openalex"
CITATION_PROVIDER_PRIORITY = ("openalex", "semantic_scholar", "crossref", "europe_pmc", "openaire")
MAX_QUERY_CHARS = 200
VERSION_SUFFIX = re.compile(r"/v\d+$", re.IGNORECASE)
VALID_DOI = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
QUERY_MODIFIERS = re.compile(r"\b(latest|recent|newest|papers|studies|research)\b", re.IGNORECASE)
TOPIC_STOPWORDS = frozenset({"a", "an", "and", "for", "in", "of", "on", "the", "with", "to"})
TOPIC_ALIASES = {
    "graph neural networks": "gnn",
    "retrieval augmented generation": "rag",
    "bengali": "bangla",
    "speech recognition": "asr",
    "continual learning": "lifelong learning",
    "ocr": "optical character recognition",
    "document understanding": "document",
}


SLM_CONCEPT_RE = re.compile(
    r"\b(small language models?|slms?|compact language models?|lightweight language models?|"
    r"tiny language models?|mini language models?|sub[- ]?billion|lfm2|mobilellm|tinyllama|phi-[23])\b",
    re.I,
)
EDGE_CONCEPT_RE = re.compile(
    r"\b(on[- ]device|edge devices?|edge inference|edge ai|edge intelligence|edge deployment|"
    r"mobile devices?|embedded devices?|microcontrollers?|mcu|npu|iot|smartphones?|local inference)\b",
    re.I,
)
EFF_CONCEPT_RE = re.compile(
    r"\b(efficien(?:t|cy)|quantiz(?:ation|ed|e)|pruning|distillation|compression|"
    r"low[- ]memory|dvfs|latency|energy[- ]efficient|lightweight|inference)\b",
    re.I,
)
QUERY_SLM_RE = re.compile(r"\b(small language models?|slms?)\b", re.I)
QUERY_EDGE_RE = re.compile(r"\b(on[- ]device|edge)\b", re.I)
QUERY_GNN_RE = re.compile(r"\b(graph neural networks?|gnns?)\b", re.I)
GNN_CONCEPT_RE = re.compile(
    r"\b(graph neural networks?|gnns?|graph convolutional|graph attention|message passing neural)\b",
    re.I,
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def clean_scholarly_text(raw: str | None) -> str:
    """Decode single/double-escaped HTML entities, strip markup tags, normalize spaces."""
    text = raw or ""
    for _ in range(3):
        unescaped = html.unescape(text)
        if unescaped == text:
            break
        text = unescaped
    return " ".join(_HTML_TAG_RE.sub(" ", text).split())


def assess_topic_eligibility(
    topic: str, title: str, abstract: str | None, fields: str = ""
) -> tuple[bool, str]:
    """Evaluate central-concept eligibility using semantic proximity and domain compatibility."""
    text_ta = " ".join((title or "", abstract or ""))
    query = re.sub(r"[^\w]+", " ", QUERY_MODIFIERS.sub(" ", topic).casefold()).strip()
    if not query:
        return False, "empty_query"
    if SSM_QUERY_RE.search(query) and not SSM_EVIDENCE_RE.search(title or ""):
        return False, "missing_central_concepts:state_space_model"
    if QUERY_SLM_RE.search(query) and QUERY_EDGE_RE.search(query):
        has_slm = bool(SLM_CONCEPT_RE.search(text_ta))
        has_edge = bool(EDGE_CONCEPT_RE.search(text_ta))
        has_eff = bool(EFF_CONCEPT_RE.search(text_ta))
        if has_slm and has_edge and has_eff:
            return True, "matched_slm_edge_efficiency_concepts"
        missing = [
            name
            for name, ok in (
                ("slm", has_slm),
                ("edge_on_device", has_edge),
                ("efficiency", has_eff),
            )
            if not ok
        ]
        return False, f"missing_central_concepts:{','.join(missing)}"
    if QUERY_GNN_RE.search(query) and not GNN_CONCEPT_RE.search(text_ta):
        return False, "missing_central_concepts:gnn"
    rel = evaluate_relevance(topic, title, abstract, fields)
    return bool(rel["eligible"]), str(rel["reason"])


def topic_matches(topic: str, title: str, abstract: str | None, fields: str = "") -> bool:
    """Require the named research concepts in provider title, abstract or fields."""
    ok, _reason = assess_topic_eligibility(topic, title, abstract, fields)
    return ok


def _version_key(row: dict[str, Any]) -> tuple[str, str, str, int | None] | None:
    """Unify explicit DOI versions only with matching title, author and year."""
    doi = row.get("doi") or ""
    if not VERSION_SUFFIX.search(doi):
        return None
    authors = row.get("authors") or []
    if not authors or not row.get("year"):
        return None
    return (
        VERSION_SUFFIX.sub("", doi.casefold()),
        normalize_title(row["title"]),
        authors[0]["name"].casefold().strip(),
        row["year"],
    )


SORT_DEFINITIONS: dict[str, dict[str, str]] = {
    "newest": {
        "label": "Newest publication",
        "definition": "Sorted descending by provider-reported publication_date (missing dates last).",
        "source": "Provider bibliographic metadata",
    },
    "relevance": {
        "label": "Query relevance",
        "definition": "Sorted by provider relevance order (tie-broken by publication date).",
        "source": "Upstream provider search ranking",
    },
    "citations": {
        "label": "Most cited",
        "definition": "Sorted by OpenAlex citation count only; papers without an OpenAlex observation sort last.",
        "source": "OpenAlex",
    },
    "foundational": {
        "label": "Foundational / High-impact relevant",
        "definition": "Sorted by OpenAlex citation count, then OpenAlex FWCI; missing values sort last.",
        "source": "OpenAlex",
    },
    "citations_per_year": {
        "label": "Citations per year",
        "definition": "Sorted by OpenAlex citations / max(1, current_year - pub_year + 1); missing values sort last.",
        "source": "OpenAlex",
    },
    "fwci": {
        "label": "Field-Weighted Citation Impact (FWCI)",
        "definition": "Sorted descending by OpenAlex FWCI; missing values sorted last.",
        "source": "OpenAlex",
    },
    "open_access": {
        "label": "Verified open access",
        "definition": "Verified open-access papers first, tie-broken by publication date.",
        "source": "OpenAlex / Semantic Scholar / arXiv / Europe PMC",
    },
    "evidence_completeness": {
        "label": "Verified metadata coverage",
        "definition": "Topic-eligible papers with more populated provider-backed paper, author identity, and venue fields first.",
        "source": "Extracted from provider metadata & abstracts",
    },
    "provider": {
        "label": "Provider order",
        "definition": "Preserves the canonicalized multi-provider return order.",
        "source": "Discovery orchestrator",
    },
}


def _provider_citation_count(row: dict[str, Any], provider: str) -> int | None:
    """Read one provider's observed count without mixing citation corpora."""
    for observation in row.get("citation_observations") or []:
        count = observation.get("count")
        if (
            observation.get("provider") == provider
            and isinstance(count, int)
            and not isinstance(count, bool)
            and count >= 0
        ):
            return count
    return None


def _verified_metadata_fields(row: dict[str, Any]) -> int:
    """Count fields with actual evidence before choosing a bounded paper set."""
    metadata = row.get("source_metadata") or {}
    present = (
        bool(row.get("abstract")),
        bool(row.get("doi")),
        bool(row.get("authors")),
        isinstance(row.get("year"), int),
        row.get("citation_count") is not None,
        row.get("fwci") is not None,
        row.get("citation_normalized_percentile") is not None,
        row.get("is_open_access") is not None,
        bool(row.get("methods")),
        bool(row.get("benchmark_performance")),
        bool(row.get("references")) or row.get("reference_count") is not None,
        bool(row.get("code_repo_urls")) or bool(row.get("dataset_repo_urls")),
        bool(metadata.get("author_openalex_ids")),
        bool(metadata.get("venue_id")),
    )
    return sum(present)


def validate_options(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate user filters without accepting arbitrary provider URLs."""
    topic = str(payload.get("topic") or "").strip()
    top_k = payload.get("top_k", DEFAULT_TOP_K)
    if not 3 <= len(topic) <= MAX_QUERY_CHARS:
        raise ValueError("invalid_topic")
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
        raise ValueError("invalid_top_k")
    start = payload.get("year_from")
    end = payload.get("year_to")
    current = datetime.now(UTC).year
    if any(
        v is not None
        and (isinstance(v, bool) or not isinstance(v, int) or not 1800 <= v <= current + 1)
        for v in (start, end)
    ):
        raise ValueError("invalid_year")
    if start and end and start > end:
        raise ValueError("invalid_year_range")
    sort = str(payload.get("sort") or "provider").strip()
    if sort == "most_cited":
        sort = "citations"
    if sort not in SORT_DEFINITIONS:
        raise ValueError("invalid_sort")
    oa = payload.get("open_access")
    if oa is not None and not isinstance(oa, bool):
        raise ValueError("invalid_open_access")
    return {
        "topic": topic,
        "top_k": min(top_k, DISPLAY_PAPER_CAP),
        "year_from": start,
        "year_to": end,
        "sort": sort,
        "open_access": oa,
        "paper_type": str(payload.get("paper_type") or "").strip()[:80],
        "field": str(payload.get("field") or "").strip()[:80],
        "venue": str(payload.get("venue") or "").strip()[:120],
        "author": str(payload.get("author") or "").strip()[:120],
        "institution": str(payload.get("institution") or "").strip()[:120],
        "publisher": str(payload.get("publisher") or "").strip()[:120],
        "provider": str(payload.get("provider") or "").strip()[:60],
    }


def discover(
    payload: dict[str, Any], orchestrator: DiscoveryOrchestrator | None = None
) -> dict[str, Any]:
    """Return source-linked, filtered papers without PDF or GPU work."""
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
    # One provider page per source keeps the synchronous Vercel request within
    # its runtime while searching across every domain-selected provider.
    fetch_limit = min(MAX_CANDIDATE_FETCH, max(45, int(options["top_k"] * SOURCE_MULTIPLIER)))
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
    # Low-recall fallback: if verbatim query yields < 5 eligible candidates and an expanded
    # acronym/discipline form exists (e.g. "ai for botanist" -> "artificial intelligence botany"),
    # run one transparent fallback pass so interdisciplinary topics never return 0 papers.
    if orchestrator is None and explicit_sources is None:
        from .relevance_engine import expanded_discovery_query

        pre_eligible = 0
        for cand in candidates:
            cp = cand["paper"]
            cmeta = cand.get("source_metadata") or {}
            cfields = " ".join(str(v) for v in (cmeta.get("topics") or cmeta.get("keywords") or []))
            if assess_topic_eligibility(
                options["topic"],
                clean_scholarly_text(cp.title),
                clean_scholarly_text(cp.abstract) if cp.abstract else None,
                cfields,
            )[0]:
                pre_eligible += 1
        if pre_eligible < min(15, options["top_k"]):
            fallback_query = expanded_discovery_query(search_query)
            if fallback_query:
                extra_candidates, extra_sources = engine.discover_with_status(
                    fallback_query,
                    fetch_limit,
                    resolved_domain=disambig["resolved_domain"],
                )
                seen_keys = {
                    (
                        str(c["paper"].identifiers.doi or "").casefold(),
                        re.sub(r"[^a-z0-9]+", "", str(c["paper"].title or "").casefold()),
                    )
                    for c in candidates
                }
                added_count = 0
                for ec in extra_candidates:
                    key = (
                        str(ec["paper"].identifiers.doi or "").casefold(),
                        re.sub(r"[^a-z0-9]+", "", str(ec["paper"].title or "").casefold()),
                    )
                    if key not in seen_keys:
                        candidates.append(ec)
                        seen_keys.add(key)
                        added_count += 1
                disambig["expanded_fallback_query"] = fallback_query
                disambig["expanded_fallback_added"] = added_count
                by_src = {s["source"]: s for s in sources}
                for es in extra_sources:
                    cur = by_src.get(es["source"])
                    if cur and int(es.get("record_count") or 0) > int(cur.get("record_count") or 0):
                        cur["status"] = es["status"]
                        cur["record_count"] = max(int(cur.get("record_count") or 0), int(es.get("record_count") or 0))
    semantic_audit = {"status": "not_run", "reason": "provider_order_without_model_ranking"}
    rows: list[dict[str, Any]] = []
    rel_eligible_by_prov: dict[str, int] = {}
    rel_rejected_by_prov: dict[str, dict[str, int]] = {}
    filter_rejections: dict[str, int] = {}
    def reject(reason: str) -> None:
        filter_rejections[reason] = filter_rejections.get(reason, 0) + 1
    for candidate in candidates:
        paper = candidate["paper"]
        clean_title = clean_scholarly_text(paper.title)
        clean_abstract = clean_scholarly_text(paper.abstract) if paper.abstract else None
        year = (
            int(paper.publication_date[:4])
            if paper.publication_date and paper.publication_date[:4].isdigit()
            else None
        )
        metadata = candidate.get("source_metadata") or {}
        if options["year_from"] and (year is None or year < options["year_from"]):
            reject("year_before_requested_range_or_missing")
            continue
        if options["year_to"] and (year is None or year > options["year_to"]):
            reject("year_after_requested_range_or_missing")
            continue
        if (
            options["open_access"] is not None
            and paper.is_open_access is not options["open_access"]
        ):
            reject("open_access_filter")
            continue
        if (
            options["paper_type"]
            and options["paper_type"].casefold() not in (paper.publication_type or "").casefold()
        ):
            reject("paper_type_filter")
            continue
        if options["venue"] and options["venue"].casefold() not in (paper.venue or "").casefold():
            reject("venue_filter")
            continue
        if options["author"] and not any(
            options["author"].casefold() in (a.name or "").casefold() for a in paper.authors
        ):
            reject("author_filter")
            continue
        if options["institution"] and not any(
            options["institution"].casefold() in (inst or "").casefold()
            for a in paper.authors
            for inst in (a.institutions or [])
        ):
            reject("institution_filter")
            continue
        if (
            options["publisher"]
            and options["publisher"].casefold()
            not in str(metadata.get("publisher") or "").casefold()
        ):
            reject("publisher_filter")
            continue
        if (
            options["provider"]
            and options["provider"].casefold() not in str(candidate.get("source") or "").casefold()
        ):
            reject("provider_filter")
            continue
        fields = " ".join(
            str(value) for value in (metadata.get("topics") or metadata.get("keywords") or [])
        )
        if options["field"] and options["field"].casefold() not in fields.casefold():
            reject("field_filter")
            continue
        rel_eval = evaluate_relevance(
            options["topic"], clean_title, clean_abstract, fields, metadata.get("research_domain")
        )
        eligible, eligibility_reason = assess_topic_eligibility(
            options["topic"], clean_title, clean_abstract, fields
        )
        psrc = str(candidate.get("source") or "unknown")
        if not eligible:
            reject(f"relevance:{eligibility_reason}")
            rej_map = rel_rejected_by_prov.setdefault(psrc, {})
            rej_map[eligibility_reason] = rej_map.get(eligibility_reason, 0) + 1
            continue
        rel_eligible_by_prov[psrc] = rel_eligible_by_prov.get(psrc, 0) + 1
        provenance = [candidate.get("provenance")]
        merge_hist = candidate.get("merge_history") or []
        provenance.extend(entry.get("provenance") for entry in merge_hist)
        source_links = []
        for pidx, p in enumerate(provenance):
            if p is not None and hasattr(p, "model_dump"):
                dumped = p.model_dump(mode="json")
                dumped["contribution_type"] = (
                    "discovery_primary" if pidx == 0 else "discovery_merged"
                )
                source_links.append(dumped)
        citation_observations = [
            {"provider": candidate.get("source"), "count": candidate.get("citation_count")}
        ] + [
            {"provider": entry.get("source"), "count": entry.get("citation_count")}
            for entry in candidate.get("merge_history", [])
        ]
        citation_observations = [
            entry
            for entry in citation_observations
            if isinstance(entry["count"], int)
            and not isinstance(entry["count"], bool)
            and entry["count"] >= 0
        ]
        citation_observation = next(
            (
                entry
                for provider in CITATION_PROVIDER_PRIORITY
                for entry in citation_observations
                if entry["provider"] == provider
            ),
            next(iter(citation_observations), None),
        )
        doi = paper.identifiers.doi
        valid_doi = doi if doi and VALID_DOI.fullmatch(doi) else None
        review = list(candidate.get("identity_review") or [])
        if doi and not valid_doi:
            review.append("invalid_doi_from_provider")
        source_url = next((p.get("source_url") for p in source_links if p.get("source_url")), None)
        found = extract_evidence(clean_title, clean_abstract, source_url=source_url)
        fetched = [p.get("fetched_at") for p in source_links if p.get("fetched_at")]
        cit_count = citation_observation["count"] if citation_observation else None
        current_yr = datetime.now(UTC).year
        cit_per_year = (
            round(cit_count / max(1, current_yr - year + 1), 2)
            if isinstance(cit_count, int) and isinstance(year, int)
            else None
        )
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
        missing_identity: list[str] = []
        if not clean_title:
            missing_identity.append("missing_title")
        if not paper.authors:
            missing_identity.append("missing_authors")
        if year is None:
            missing_identity.append("missing_year")
        if not (source_url or valid_doi):
            missing_identity.append("missing_url_or_doi")
        if not source_links:
            missing_identity.append("missing_provenance")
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
        row_obj = {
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
            "publication_type": paper.publication_type,
            "published_vs_preprint": pub_vs_preprint,
            "language": paper.language,
            "abstract": clean_abstract,
            "is_open_access": paper.is_open_access,
            "oa_status": metadata.get("oa_status"),
            "version_status": metadata.get("version_status"),
            "url": source_url,
            "landing_page_url": metadata.get("landing_page_url"),
            "google_scholar_url": generate_scholar_url(
                clean_title, paper.authors[0].name if paper.authors else None
            ),
            "google_scholar_status": "NOT_AVAILABLE",
            "citation_count": cit_count,
            "citations_per_year": cit_per_year,
            "influential_citations": metadata.get("influential_citations"),
            "citation_provider": citation_observation["provider"] if citation_observation else None,
            "citation_observations": citation_observations,
            "fwci": metadata.get("fwci"),
            "citation_normalized_percentile": metadata.get("citation_normalized_percentile"),
            "cited_by_percentile_year": metadata.get("cited_by_percentile_year"),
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
            "field_statuses": found["field_statuses"],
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
            "oa_url": paper.oa_url or candidate.get("pdf_url"),
            "retrieved_at": max(fetched) if fetched else None,
            "retraction_status": metadata.get("retraction_status"),
            "provenance": source_links,
            "source": candidate.get("source"),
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
            "evidence_status": "REFERENCE_METADATA_AVAILABLE"
            if metadata.get("referenced_works")
            else "ABSTRACT_AVAILABLE"
            if paper.abstract
            else "METADATA_ONLY",
            "eligibility_reason": eligibility_reason,
            "relevance_classification": rel_eval,
            "identity_review": review,
            "discovered_by": discovered_by,
            "enriched_by": [],
            "standard_eligible": len(missing_identity) == 0,
            "standard_exclusion_reasons": missing_identity,
            "evidence_completeness_score": evidence_completeness,
        }
        row_obj["google_research"] = classify_google_research_paper(row_obj)
        rows.append(row_obj)
    # Transparent zero-result safety net: if strict relevance rejected every live candidate
    # on a rare/niche topic, admit the best non-mismatched partial matches labeled BROAD_MATCH.
    if not rows and candidates:
        from .relevance_engine import (
            RULE_VERSION as _REL_RULE_VERSION,
        )
        from .relevance_engine import (
            _concept_matches as _cm,
        )
        from .relevance_engine import (
            _concept_root as _cr,
        )
        from .relevance_engine import (
            _tokenize as _tok,
        )
        from .relevance_engine import (
            understand_query as _uq,
        )

        _intent = _uq(options["topic"])
        _unique_terms = list(dict.fromkeys(_intent.terms))
        if _unique_terms:
            _min_hits = max(1, (len(_unique_terms) + 1) // 2)
            _broad_scored: list[tuple[float, dict[str, Any], dict[str, Any]]] = []
            for candidate in candidates:
                paper = candidate["paper"]
                clean_title = clean_scholarly_text(paper.title)
                clean_abstract = clean_scholarly_text(paper.abstract) if paper.abstract else None
                year = (
                    int(paper.publication_date[:4])
                    if paper.publication_date and paper.publication_date[:4].isdigit()
                    else None
                )
                if options["year_from"] and (year is None or year < options["year_from"]):
                    continue
                if options["year_to"] and (year is None or year > options["year_to"]):
                    continue
                metadata = candidate.get("source_metadata") or {}
                fields = " ".join(str(v) for v in (metadata.get("topics") or metadata.get("keywords") or []))
                ev = evaluate_relevance(
                    options["topic"], clean_title, clean_abstract, fields, metadata.get("research_domain")
                )
                ev_reason = str(ev.get("reason") or "")
                if ev_reason.startswith("field_mismatch_") or ev_reason.startswith("missing_central_concepts:"):
                    continue
                c_text = f"{clean_title} {clean_abstract or ''} {fields}"
                c_clean = " ".join(_tok(c_text))
                c_roots = {_cr(tok) for tok in _tok(c_text)}
                hits = sum(1 for t in _unique_terms if _cm(t, c_clean, c_roots))
                if hits < _min_hits:
                    continue
                cov = hits / len(_unique_terms)
                _broad_scored.append((cov, candidate, {"title": clean_title, "abstract": clean_abstract, "year": year, "metadata": metadata}))
            _broad_scored.sort(key=lambda item: (-item[0], -(1 if item[2]["abstract"] else 0)))
            for cov, candidate, pack in _broad_scored[: options["top_k"]]:
                paper = candidate["paper"]
                metadata = pack["metadata"]
                provenance = [candidate.get("provenance")] + [
                    entry.get("provenance") for entry in (candidate.get("merge_history") or [])
                ]
                source_links = [
                    {**p.model_dump(mode="json"), "contribution_type": "discovery_primary" if idx == 0 else "discovery_merged"}
                    for idx, p in enumerate(provenance)
                    if p is not None and hasattr(p, "model_dump")
                ]
                doi = paper.identifiers.doi
                valid_doi = doi if doi and VALID_DOI.fullmatch(doi) else None
                source_url = next((p.get("source_url") for p in source_links if p.get("source_url")), None)
                fetched = [p.get("fetched_at") for p in source_links if p.get("fetched_at")]
                missing_identity = [
                    label
                    for cond, label in (
                        (not pack["title"], "missing_title"),
                        (not paper.authors, "missing_authors"),
                        (pack["year"] is None, "missing_year"),
                        (not (source_url or valid_doi), "missing_url_or_doi"),
                        (not source_links, "missing_provenance"),
                    )
                    if cond
                ]
                row_obj = {
                    "paper_id": paper.paper_id,
                    "title": pack["title"],
                    "year": pack["year"],
                    "publication_date": paper.publication_date,
                    "first_online_date": metadata.get("first_online_date"),
                    "doi": valid_doi,
                    "identifiers": paper.identifiers.model_dump(mode="json"),
                    "authors": [a.model_dump(mode="json") for a in paper.authors],
                    "venue": paper.venue,
                    "publication_type": paper.publication_type,
                    "published_vs_preprint": "published" if (valid_doi or paper.publication_type) else "unknown",
                    "language": paper.language,
                    "abstract": pack["abstract"],
                    "is_open_access": paper.is_open_access,
                    "url": source_url,
                    "citation_count": candidate.get("citation_count"),
                    "citation_provider": candidate.get("source") if isinstance(candidate.get("citation_count"), int) else None,
                    "references": metadata.get("referenced_works") or [],
                    "reference_count": metadata.get("reference_count"),
                    "source_metadata": metadata,
                    "topics": metadata.get("topics") or metadata.get("keywords") or [],
                    "oa_url": paper.oa_url or candidate.get("pdf_url"),
                    "retrieved_at": max(fetched) if fetched else None,
                    "provenance": source_links,
                    "source": candidate.get("source"),
                    "contributing_providers": list(candidate.get("contributing_providers") or [candidate.get("source")]),
                    "evidence_status": "ABSTRACT_AVAILABLE" if pack["abstract"] else "METADATA_ONLY",
                    "eligibility_reason": "low_recall_partial_concept_match",
                    "relevance_classification": {
                        "label": "BROAD_MATCH",
                        "eligible": True,
                        "confidence": round(0.35 + 0.3 * cov, 3),
                        "reason": "low_recall_partial_concept_match",
                        "rule_version": _REL_RULE_VERSION,
                    },
                    "identity_review": [],
                    "discovered_by": list(candidate.get("discovered_by") or [candidate.get("source")]),
                    "enriched_by": [],
                    "standard_eligible": len(missing_identity) == 0,
                    "standard_exclusion_reasons": missing_identity,
                    "evidence_completeness_score": int(bool(pack["abstract"])) + int(bool(valid_doi)),
                }
                row_obj["google_research"] = classify_google_research_paper(row_obj)
                rows.append(row_obj)
    pre_dedup_count = len(rows)
    versioned: dict[tuple[str, str, str, int | None], int] = {}
    dedup_rows: list[dict[str, Any]] = []
    for row in rows:
        key = _version_key(row)
        if key is None:
            dedup_rows.append(row)
            continue
        prior_index = versioned.get(key)
        if prior_index is None:
            versioned[key] = len(dedup_rows)
            dedup_rows.append(row)
        elif (row["doi"] or "") > (dedup_rows[prior_index]["doi"] or ""):
            dedup_rows[prior_index] = row
    by_work: dict[tuple[str, str], dict[str, Any]] = {}
    rows = []
    for row in dedup_rows:
        authors = row.get("authors") or []
        ntitle = normalize_title(row.get("title") or "")
        if not ntitle or not authors:
            rows.append(row)
            continue
        wkey = (ntitle, authors[0]["name"].casefold().strip())
        existing = by_work.get(wkey)
        if existing is None:
            by_work[wkey] = row
            rows.append(row)
            continue
        # Prefer published version over preprint when collapsing versions of the same work
        if (
            existing.get("published_vs_preprint") == "preprint"
            and row.get("published_vs_preprint") == "published"
        ):
            idx = rows.index(existing)
            row["alternate_dois"] = list({d for d in (existing.get("doi"), row.get("doi")) if d})
            row["provenance"] = list(row.get("provenance") or []) + list(
                existing.get("provenance") or []
            )
            if not row.get("abstract") and existing.get("abstract"):
                row["abstract"] = existing["abstract"]
            by_work[wkey] = row
            rows[idx] = row
            continue
        alt_dois = list(existing.get("alternate_dois") or [])
        for d in (existing.get("doi"), row.get("doi")):
            if d and d not in alt_dois:
                alt_dois.append(d)
        existing["alternate_dois"] = alt_dois
        existing["provenance"] = list(existing.get("provenance") or []) + list(
            row.get("provenance") or []
        )
        if not existing.get("abstract") and row.get("abstract"):
            existing["abstract"] = row["abstract"]
    sort_mode = options["sort"]
    if sort_mode == "newest":
        rows.sort(key=lambda row: (row["publication_date"] or "", row["paper_id"]), reverse=True)
    elif sort_mode in {"citations", "foundational"}:
        rows.sort(
            key=lambda row: (
                _provider_citation_count(row, COMPARABLE_CITATION_PROVIDER) is not None,
                _provider_citation_count(row, COMPARABLE_CITATION_PROVIDER) or -1,
                row["fwci"] if row.get("fwci") is not None else -1.0,
                row["publication_date"] or "",
            ),
            reverse=True,
        )
    elif sort_mode == "relevance":
        rows.sort(
            key=lambda row: (
                (row.get("relevance_classification") or {}).get("confidence", 0.0),
                row["publication_date"] or "",
            ),
            reverse=True,
        )
    elif sort_mode == "citations_per_year":
        rows.sort(
            key=lambda row: (
                _provider_citation_count(row, COMPARABLE_CITATION_PROVIDER) is not None,
                (_provider_citation_count(row, COMPARABLE_CITATION_PROVIDER) or 0)
                / max(1, datetime.now(UTC).year - (row.get("year") or datetime.now(UTC).year) + 1),
                row["publication_date"] or "",
            ),
            reverse=True,
        )
    elif sort_mode == "fwci":
        rows.sort(
            key=lambda row: (
                row["fwci"] is not None,
                row["fwci"] if row["fwci"] is not None else -1.0,
                row["publication_date"] or "",
            ),
            reverse=True,
        )
    elif sort_mode == "open_access":
        rows.sort(
            key=lambda row: (
                row["is_open_access"] is True,
                row["publication_date"] or "",
            ),
            reverse=True,
        )
    elif sort_mode == "evidence_completeness":
        rows.sort(
            key=lambda row: (
                row.get("standard_eligible") is True,
                _verified_metadata_fields(row),
                (row.get("relevance_classification") or {}).get("confidence", 0.0),
                row["publication_date"] or "",
            ),
            reverse=True,
        )
    exportable_rows = [row for row in rows if valid_standard_paper(row)]
    selected = exportable_rows[: options["top_k"]]
    for position, row in enumerate(selected, 1):
        row["collection_order"] = position
    retrieved_at = datetime.now(UTC).isoformat()
    enrichment_audit: dict[str, Any] = {"providers": {}, "secondary_matches": {}}
    if orchestrator is None:
        base_session = engine.sources.session
        use_fresh_session = base_session is None or (
            type(base_session) is requests.Session
            and "get" not in getattr(base_session, "__dict__", {})
        )
        raw_paper_cap = os.getenv("RESEARCH_ENRICHMENT_PAPER_CAP", "").strip()
        parsed_paper_cap = int(raw_paper_cap) if raw_paper_cap.isdigit() else DEFAULT_ENRICHMENT_PAPER_CAP
        max_per_provider = min(
            len(selected),
            max(1, min(MAX_ENRICHMENT_PAPER_CAP, parsed_paper_cap)),
        )
        mp_papers = copy.deepcopy(selected)
        icite_papers = copy.deepcopy(selected)
        venue_papers = copy.deepcopy(selected)
        author_papers = copy.deepcopy(selected)

        def _run_with_session(fn: Any) -> Any:
            if use_fresh_session:
                with requests.Session() as worker_session:
                    return fn(worker_session)
            return fn(base_session)

        stage2_executor = ThreadPoolExecutor(max_workers=STAGE2_MAX_WORKERS)
        stage2_futures: dict[str, Future[Any]] = {
            "multi_provider": stage2_executor.submit(
                _run_with_session,
                lambda sess: enrich_papers_multi_provider(
                    mp_papers,
                    session=sess,
                    max_per_provider=max_per_provider,
                    fast_mode=True,
                ),
            ),
            "nih_icite": stage2_executor.submit(
                _run_with_session,
                lambda sess: enrich_icite_papers(icite_papers, session=sess),
            ),
            "venues": stage2_executor.submit(
                _run_with_session,
                lambda sess: enrich_venues(venue_papers, session=sess),
            ),
            "authors": stage2_executor.submit(
                _run_with_session,
                lambda sess: enrich_authors(author_papers, session=sess),
            ),
        }
        stage2_deadline = time.monotonic() + STAGE2_WALL_BUDGET_SECONDS
        oa_authors: list[dict[str, Any]] = []
        enriched_venues: dict[str, dict[str, Any]] = {}
        try:
            done, not_done = wait(stage2_futures.values(), timeout=STAGE2_WALL_BUDGET_SECONDS)
            mp_future = stage2_futures["multi_provider"]
            if mp_future in done:
                try:
                    enrichment_audit = mp_future.result()
                    for orig, updated in zip(selected, mp_papers, strict=True):
                        orig.clear()
                        orig.update(updated)
                except Exception:
                    logger.exception("Stage-2 multi-provider enrichment failed")
                    enrichment_audit = {"providers": {}, "secondary_matches": {}}
            elif mp_future in not_done:
                mp_future.cancel()
                enrichment_audit = {
                    "providers": {},
                    "secondary_matches": {},
                    "status": TIMEOUT_PARTIAL_STATUS,
                }

            icite_future = stage2_futures["nih_icite"]
            if icite_future in done:
                try:
                    enrichment_audit["nih_icite"] = icite_future.result()
                    for orig, updated in zip(selected, icite_papers, strict=True):
                        if "icite_metrics" in updated:
                            orig["icite_metrics"] = updated["icite_metrics"]
                except Exception:
                    logger.exception("Stage-2 NIH iCite enrichment failed")
                    enrichment_audit["nih_icite"] = {"status": "provider_unavailable"}
            elif icite_future in not_done:
                icite_future.cancel()
                enrichment_audit["nih_icite"] = {"status": TIMEOUT_PARTIAL_STATUS}

            venues_future = stage2_futures["venues"]
            if venues_future in done:
                try:
                    enriched_venues = venues_future.result()
                    for orig, updated in zip(selected, venue_papers, strict=True):
                        upd_meta = updated.get("source_metadata") or {}
                        if upd_meta.get("venue_resolution_status") == "verified_issn":
                            orig_meta = orig.setdefault("source_metadata", {})
                            orig_meta["venue_id"] = upd_meta["venue_id"]
                            orig_meta["venue_resolution_status"] = "verified_issn"
                except Exception:
                    logger.exception("Stage-2 venue enrichment failed")
                    enriched_venues = {}
            elif venues_future in not_done:
                venues_future.cancel()
                enriched_venues = {}
                enrichment_audit["venues"] = {"status": TIMEOUT_PARTIAL_STATUS}

            authors_future = stage2_futures["authors"]
            if authors_future in done:
                try:
                    oa_authors = authors_future.result()
                except Exception:
                    logger.exception("Stage-2 OpenAlex author enrichment failed")
                    oa_authors = []
            elif authors_future in not_done:
                authors_future.cancel()
                oa_authors = []
                enrichment_audit["authors"] = {"status": TIMEOUT_PARTIAL_STATUS}
        finally:
            stage2_executor.shutdown(wait=False, cancel_futures=True)

        # Backfill OpenAlex author/venue profiles newly discovered by multi_provider DOI batch
        remaining_backfill = min(STAGE2_BACKFILL_BUDGET_SECONDS, stage2_deadline - time.monotonic())
        if remaining_backfill > 0.4:
            seen_oa_aids = {str(obs.get("id") or "") for obs in oa_authors if obs.get("provider") == "openalex"}
            need_authors = any(
                (aid and str(aid).rsplit("/", 1)[-1] not in seen_oa_aids)
                for p in selected
                for aid in ((p.get("source_metadata") or {}).get("author_openalex_ids") or [])
            )
            need_venues = any(
                (vid and str(vid).rsplit("/", 1)[-1] not in enriched_venues)
                for p in selected
                if (vid := (p.get("source_metadata") or {}).get("venue_id"))
            )
            if need_authors or need_venues:
                bf_exec = ThreadPoolExecutor(max_workers=2)
                bf_futures: dict[str, Future[Any]] = {}
                if need_authors:
                    bf_author_papers = copy.deepcopy(selected)
                    bf_futures["authors"] = bf_exec.submit(
                        _run_with_session,
                        lambda sess: enrich_authors(bf_author_papers, session=sess, max_batches=2),
                    )
                if need_venues:
                    bf_venue_papers = copy.deepcopy(selected)
                    bf_futures["venues"] = bf_exec.submit(
                        _run_with_session,
                        lambda sess: enrich_venues(bf_venue_papers, session=sess),
                    )
                bf_done, _bf_not_done = wait(bf_futures.values(), timeout=remaining_backfill)
                if "authors" in bf_futures and bf_futures["authors"] in bf_done:
                    try:
                        for obs in bf_futures["authors"].result():
                            oid = str(obs.get("id") or "")
                            if oid and oid not in seen_oa_aids:
                                seen_oa_aids.add(oid)
                                oa_authors.append(obs)
                    except Exception:
                        logger.exception("Stage-2 author backfill failed")
                if "venues" in bf_futures and bf_futures["venues"] in bf_done:
                    try:
                        enriched_venues.update(bf_futures["venues"].result())
                    except Exception:
                        logger.exception("Stage-2 venue backfill failed")
                bf_exec.shutdown(wait=False, cancel_futures=True)

        # Defer slower per-entity enrichment to background papers/authors/citations jobs.
        oc_map: dict[str, Any] = {}
        s2_authors: list[dict[str, Any]] = []
        orcid_map: dict[str, Any] = {}
        enrichment_audit["opencitations"] = {"status": DEFERRED_BACKGROUND_STATUS}
        enrichment_audit["semantic_scholar_authors"] = {"status": DEFERRED_BACKGROUND_STATUS}
        enrichment_audit["orcid_authors"] = {"status": DEFERRED_BACKGROUND_STATUS}

        # Google Research is a navigation source, not a metadata provider.
        # The online access probe can stall each synchronous Vercel search.
        gr_status = {
            "source": "google_research",
            "status": "navigation_only_unverified",
            "official_url": google_research_search_url(options["topic"]),
            "record_count": 0,
            "records": [],
        }
        sources_out = [*sources, gr_status]
        orcid_obs = orcid_author_observations(orcid_map)
        author_obs = oa_authors + s2_authors + orcid_obs
        for obs in author_obs:
            orc = str(obs.get("orcid") or "").rsplit("/", 1)[-1]
            if orc and orc in orcid_map:
                obs["orcid_verified"] = True
                obs["orcid_url"] = orcid_map[orc]["orcid_url"]
    else:
        enriched_venues = {}
        oc_map = {}
        sources_out = list(sources)
        author_obs = []
    collisions = detect_author_collisions(selected)
    if collisions:
        for obs in author_obs:
            if " ".join(str(obs.get("name") or "").casefold().split()) in collisions:
                obs["identity_review_status"] = "IDENTITY_REVIEW_REQUIRED"
    for row in selected:
        row["venue_details"] = venue_observation(row, retrieved_at, enriched_venues)
        row["retrieved_at"] = row["retrieved_at"] or retrieved_at
        doi_key = str(row.get("doi") or "").strip().lower()
        if doi_key and doi_key in oc_map and oc_map[doi_key].get("count") is not None:
            row["citation_observations"].append(
                {"provider": "opencitations", "count": oc_map[doi_key]["count"]}
            )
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

    # Complete the 11-step per-provider candidate waterfall & source contributions
    selected_primary_by_prov: dict[str, int] = {}
    source_contributions: dict[str, int] = {}
    for row in selected:
        psrc = str(row.get("source") or "unknown")
        selected_primary_by_prov[psrc] = selected_primary_by_prov.get(psrc, 0) + 1
        seen_provs = {
            p.get("source_type") for p in (row.get("provenance") or []) if p.get("source_type")
        }
        for sp in seen_provs:
            source_contributions[sp] = source_contributions.get(sp, 0) + 1

    selection = dict(getattr(engine, "last_selection", {}) or {})
    waterfall = dict(selection.get("waterfall") or {})
    for prov, w in waterfall.items():
        w["relevance_eligible"] = rel_eligible_by_prov.get(prov, 0)
        w["relevance_rejected"] = rel_rejected_by_prov.get(prov, {})
        w["selected_primary"] = selected_primary_by_prov.get(prov, 0)
        w["secondary_metadata_matches"] = enrichment_audit["secondary_matches"].get(prov, 0)
        audit_p = enrichment_audit["providers"].get(prov) or {}
        w["enrichment_attempts"] = audit_p.get("attempts", 0)
        w["enrichment_successes"] = audit_p.get("successes", 0)
        w["enrichment_failures"] = audit_p.get("failures", [])
        w["exported_provenance_count"] = source_contributions.get(prov, 0)
    selection["waterfall"] = waterfall
    selection["source_contributions"] = source_contributions
    selection["final_returned_count"] = len(selected)
    selection["exclusion_summary"] = {
        "discovered_candidates": len(candidates),
        "excluded_before_deduplication": len(candidates) - pre_dedup_count,
        "duplicate_versions_or_works": pre_dedup_count - len(rows),
        "eligible_after_deduplication": len(rows),
        "excluded_before_export": len(rows) - len(exportable_rows),
        "excluded_by_requested_limit": max(0, len(exportable_rows) - len(selected)),
        "exported": len(selected),
        "requested_limit": options["top_k"],
        "server_maximum": DISPLAY_PAPER_CAP,
        "relevance_reasons_by_provider": rel_rejected_by_prov,
        "filter_and_relevance_reasons": filter_rejections,
    }
    selection["rate_limits_encountered"] = [
        s["source"] for s in sources_out if s.get("rate_limited")
    ]
    sort_info = SORT_DEFINITIONS[sort_mode]
    return {
        "schema": "archipelago.research_intelligence.v2",
        "export_format_version": "bibliometric83.v2",
        "options": options,
        "retrieved_at": retrieved_at,
        "sources": sources_out,
        "provider_selection": selection,
        "query_disambiguation": disambig,
        "semantic_rerank": semantic_audit,
        "enrichment_audit": enrichment_audit,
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
        "author_collisions": collisions,
        "papers": selected,
        "author_observations": author_obs,
    }
