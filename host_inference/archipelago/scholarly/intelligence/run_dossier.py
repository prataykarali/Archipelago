"""Source-backed, non-ranked paper, author, venue, and institution dossier builder."""

from __future__ import annotations

from collections import Counter
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus

from .ranking_preview import preview_run
from .workbook_cells import clean_str
from .workbook_entities import build_workbook_context
from .workbook_metrics import METRIC_DEFINITIONS_ROWS

EXTRACTION_FIELDS = ("methods", "datasets", "evaluation_metrics", "claims")
MAX_REFERENCE_PREVIEW = 50


def _https(raw: Any) -> str | None:
    return raw if isinstance(raw, str) and raw.startswith("https://") else None


def _extractions(items: Any, title: str, abstract: str) -> list[dict[str, str]]:
    """Keep named facts backed by exact title, abstract, or verified full-text evidence."""
    if not isinstance(items, list):
        return []
    normalized_title = " ".join(title.casefold().split())
    normalized_abstract = " ".join(abstract.casefold().split())
    facts: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in items:
        if isinstance(item, dict):
            name = str(
                item.get("name") or item.get("claim") or item.get("normalized_value") or ""
            ).strip()
            evidence = str(item.get("evidence") or item.get("exact_evidence") or "").strip()
            location = str(item.get("location") or "").strip()
            epistemic = str(
                item.get("epistemic_status")
                or (
                    "independently_verified"
                    if item.get("independently_verified")
                    else "reported_claim"
                )
            )
        elif isinstance(item, str):
            name, evidence, location, epistemic = item.strip(), "", "", "reported_claim"
        else:
            continue
        normalized_evidence = " ".join(evidence.casefold().split())
        in_abstract_or_title = bool(
            normalized_evidence
            and (
                normalized_evidence in normalized_title
                or normalized_evidence in normalized_abstract
            )
        )
        is_fulltext_verified = bool(normalized_evidence and location)
        if not name or not (in_abstract_or_title or is_fulltext_verified):
            continue
        if (name.casefold(), evidence.casefold()) in seen:
            continue
        seen.add((name.casefold(), evidence.casefold()))
        facts.append(
            {
                "name": name,
                "evidence": evidence,
                "location": location,
                "epistemic_status": epistemic,
            }
        )
    return facts


def _author_summary_entry(entry: dict[str, Any], values: list[Any]) -> dict[str, Any]:
    obs_list = entry.get("observations") or []
    primary = next(
        (o for o in obs_list if o.get("enrichment_status") == "AVAILABLE" and o.get("metrics")),
        obs_list[0] if obs_list else {},
    )
    metrics = dict(primary.get("metrics") or {})
    provider_metrics = [
        {
            "provider": clean_str(o.get("provider")) or "paper_metadata",
            "enrichment_status": clean_str(o.get("enrichment_status"))
            or clean_str(o.get("field_status"))
            or FieldStatus.NOT_REPORTED.value,
            "retrieved_at": clean_str(o.get("retrieved_at")),
            "source_url": _https(o.get("source_url")),
            "metrics": dict(o.get("metrics") or {}),
        }
        for o in obs_list
    ]
    return {
        "key": entry["author_id"],
        "author_id": entry["author_id"],
        "full_name": entry["full_name"],
        "aliases": entry.get("aliases") or [],
        "orcid": entry.get("orcid"),
        "openalex_id": entry.get("openalex_id"),
        "semantic_scholar_id": entry.get("semantic_scholar_id"),
        "dblp_id": entry.get("dblp_id"),
        "homepage_url": entry.get("homepage_url"),
        "google_scholar_url": entry.get("google_scholar_url"),
        "current_affiliations": entry.get("current_affiliations") or [],
        "historical_affiliations": entry.get("historical_affiliations") or [],
        "institution_ids": entry.get("institution_ids") or [],
        "country_codes": entry.get("country_codes") or [],
        "research_interests": entry.get("research_interests") or [],
        "coauthor_ids": entry.get("coauthor_ids") or [],
        "first_author_count": entry.get("first_author_count", 0),
        "last_author_count": entry.get("last_author_count", 0),
        "corresponding_author_count": entry.get("corresponding_author_count", 0),
        "provider": clean_str(primary.get("provider")) or "paper_metadata",
        "retrieved_at": clean_str(primary.get("retrieved_at")),
        "enrichment_status": clean_str(primary.get("enrichment_status"))
        or (
            FieldStatus.ENRICHMENT_PENDING.value
            if (entry.get("openalex_id") or entry.get("semantic_scholar_id") or entry.get("orcid"))
            else FieldStatus.IDENTITY_AMBIGUOUS.value
        ),
        "metrics": metrics,
        "provider_observations": provider_metrics,
        "values": values,
    }


def _paper_detail(
    paper: dict[str, Any],
    index: int,
    values: list[Any],
    paper_author_keys: list[str],
    author_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    title = str(paper.get("title") or "")
    abstract = str(paper.get("abstract") or "")
    sources = []
    seen: set[tuple[str, str]] = set()
    for source in paper.get("provenance") or []:
        if not isinstance(source, dict):
            continue
        name = str(source.get("source_type") or "").replace("_", " ").title()
        url = _https(source.get("source_url"))
        if not name or not url or (name, url) in seen:
            continue
        seen.add((name, url))
        sources.append(
            {
                "name": name,
                "provider": source.get("source_type"),
                "url": url,
                "fetched_at": source.get("fetched_at"),
                "contribution_type": source.get("contribution_type"),
            }
        )

    raw_yr = paper.get("year")
    if raw_yr is None and isinstance(paper.get("publication_date"), str):
        pub_s = paper["publication_date"][:4]
        raw_yr = int(pub_s) if pub_s.isdigit() else None

    return {
        "index": index,
        "paper_id": str(paper.get("paper_id") or f"paper-{index + 1}"),
        "title": title,
        "authors": [
            str(author.get("name") or "")
            for author in paper.get("authors") or []
            if isinstance(author, dict) and str(author.get("name") or "").strip()
        ],
        "author_keys": paper_author_keys,
        "author_profiles": [author_map[k] for k in paper_author_keys if k in author_map],
        "year": raw_yr,
        "publication_date": paper.get("publication_date"),
        "publication_type": str(paper.get("publication_type") or ""),
        "published_vs_preprint": paper.get("published_vs_preprint"),
        "preprint_published_link": paper.get("preprint_published_link"),
        "venue": str(paper.get("venue") or ""),
        "publisher": paper.get("publisher") or (paper.get("venue_details") or {}).get("publisher"),
        "volume": paper.get("volume"),
        "issue": paper.get("issue"),
        "pages": paper.get("pages"),
        "language": paper.get("language"),
        "doi": str(paper.get("doi") or ""),
        "identifiers": dict(paper.get("identifiers") or {}),
        "keywords": list(paper.get("topics") or []),
        "research_domain": paper.get("research_domain"),
        "research_field": paper.get("research_field"),
        "research_subfield": paper.get("research_subfield"),
        "url": _https(paper.get("url") or paper.get("oa_url")),
        "oa_status": paper.get("oa_status"),
        "is_open_access": paper.get("is_open_access"),
        "oa_url": _https(paper.get("oa_url") or paper.get("pdf_url")),
        "license": paper.get("license"),
        "full_text_availability": paper.get("full_text_availability"),
        "google_scholar_url": _https(paper.get("google_scholar_url")),
        "abstract": abstract,
        "evidence_status": str(paper.get("evidence_status") or ""),
        "retrieved_at": paper.get("retrieved_at"),
        "sources": sources,
        "citation_observations": list(paper.get("citation_observations") or []),
        "citation_metrics": dict(paper.get("citation_metrics") or {}),
        "references": list(paper.get("references") or [])[:MAX_REFERENCE_PREVIEW],
        "reference_count": paper.get("reference_count"),
        "venue_details": dict(paper.get("venue_details") or {}),
        "extracted": {
            field: _extractions(paper.get(field), title, abstract) for field in EXTRACTION_FIELDS
        },
        "scientific_metadata": dict(paper.get("scientific_metadata") or {}),
        "verified_extractions": list(paper.get("verified_extractions") or []),
        "reproducibility_integrity": {
            **(paper.get("reproducibility_integrity") or {}),
            "code_repo_urls": paper.get("code_repo_urls") or [],
            "dataset_repo_urls": paper.get("dataset_repo_urls") or [],
            "retraction_status": paper.get("retraction_status"),
            "correction_status": paper.get("correction_status"),
            "eoc_status": paper.get("eoc_status"),
            "peer_review_status": paper.get("peer_review_status"),
            "coi_declaration": paper.get("coi_declaration") or [],
        },
        "grants": list(paper.get("grants") or []),
        "okf_relevance": dict(paper.get("okf_relevance") or {}),
        "relevance_classification": dict(paper.get("relevance_classification") or {}),
        "field_statuses": dict(paper.get("field_statuses") or {}),
        "rankable_values": values,
        "provider_metrics": {
            label: value
            for label, value in (
                ("Citation count", paper.get("citation_count")),
                ("Citations per year", paper.get("citations_per_year")),
                ("OpenAlex FWCI", paper.get("fwci")),
                (
                    "OpenAlex citation percentile",
                    (paper.get("citation_normalized_percentile") or {}).get("value")
                    if isinstance(paper.get("citation_normalized_percentile"), dict)
                    else paper.get("citation_normalized_percentile"),
                ),
                ("Reference count", paper.get("reference_count")),
                ("Semantic Scholar influential citations", paper.get("influential_citations")),
                ("Open access", paper.get("is_open_access")),
            )
            if value is not None
        },
    }


def _metric_definitions() -> dict[str, dict[str, str]]:
    return {
        row[0]: {
            "id": row[0],
            "label": row[1],
            "scope": row[2],
            "formula": row[3],
            "version": row[4],
            "unit": row[5],
            "providers": row[6],
            "notes": row[7],
            "missing_policy": row[8],
        }
        for row in METRIC_DEFINITIONS_ROWS
        if len(row) >= 9
    }


def build_run_dossier(run: dict[str, Any]) -> dict[str, Any]:
    """Assemble comprehensive, non-ranked paper/author/venue/institution dossier."""
    preview = preview_run(run)
    ctx = build_workbook_context(run)
    ranking_rows = preview["sheets"]["Papers"]["rows"]
    author_rows = preview["sheets"]["Authors"]["rows"]
    if len(ctx.papers) != len(ranking_rows):
        raise ValueError("dossier_workbook_mismatch")
    if len(ctx.authors) != len(author_rows):
        raise ValueError("dossier_author_workbook_mismatch")

    authors = [
        _author_summary_entry(entry, row["values"])
        for entry, row in zip(ctx.authors, author_rows, strict=True)
    ]
    author_map = {a["author_id"]: a for a in authors}
    author_keys_by_paper: dict[str, list[str]] = {}
    for rel in ctx.paper_author_rows:
        lst = author_keys_by_paper.setdefault(str(rel["paper_id"]), [])
        if rel["author_id"] not in lst:
            lst.append(rel["author_id"])

    papers = [
        _paper_detail(
            paper,
            index,
            ranking_rows[index]["values"],
            author_keys_by_paper.get(str(paper["paper_id"]), []),
            author_map,
        )
        for index, paper in enumerate(ctx.papers)
    ]

    extracted_counts: dict[str, dict[str, int]] = {}
    for field in EXTRACTION_FIELDS:
        counts = Counter(
            fact["name"]
            for paper in papers
            for fact in {entry["name"]: entry for entry in paper["extracted"][field]}.values()
        )
        extracted_counts[field] = dict(counts.most_common())
    years = Counter(str(paper["year"]) for paper in papers if paper["year"])
    providers = Counter(
        source["name"]
        for paper in papers
        for source in {s["name"]: s for s in paper["sources"]}.values()
    )
    venues = [
        {
            "venue_id": v["venue_id"],
            "paper_count_in_run": len(v.get("papers") or []),
            **dict(v.get("details") or {}),
        }
        for v in ctx.venues
    ]
    institutions = [
        {
            **inst,
            "linked_paper_ids": sorted(inst.get("linked_paper_ids") or ()),
            "linked_author_ids": sorted(inst.get("linked_author_ids") or ()),
        }
        for inst in ctx.institutions
    ]
    return {
        "topic": preview["topic"],
        "retrieved_at": preview["retrieved_at"],
        "paper_count": len(papers),
        "author_count": len(authors),
        "venue_count": len(venues),
        "institution_count": len(institutions),
        "enrichment_pending_count": ctx.enrichment_pending_count,
        "enrichment_queue": list(run.get("enrichment_queue") or []),
        "provider_health": list(run.get("provider_health") or []),
        "sources": list(run.get("sources") or []),
        "author_headers": preview["sheets"]["Authors"]["headers"],
        "authors": authors,
        "venues": venues,
        "institutions": institutions,
        "metric_definitions": _metric_definitions(),
        "paper_headers": preview["sheets"]["Papers"]["headers"],
        "extracted_counts": extracted_counts,
        "years": dict(sorted(years.items(), reverse=True)),
        "providers": dict(providers.most_common()),
        "papers": papers,
    }
