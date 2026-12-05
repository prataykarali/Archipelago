"""Canonical record merging, per-provider citation attribution, and conflict detection."""

from __future__ import annotations

import re
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus, build_field_observation
from archipelago.scholarly.contracts.okf_models import PaperIdentifiers, PaperRecord

ARXIV_DOI_PREFIX = "10.48550/arxiv."
CITATION_PROVIDER_PRIORITY: tuple[str, ...] = (
    "openalex",
    "semantic_scholar",
    "crossref",
    "europe_pmc",
    "opencitations",
    "openaire",
    "datacite",
)
CITATION_CONFLICT_ABS_MIN = 2
CITATION_CONFLICT_RATIO = 1.5
MAX_PREFERRED_TITLE_LENGTH = 300
ARXIV_VERSION_RE = re.compile(r"v\d+$")

CONFIDENCE_RANK: dict[str, int] = {
    "single_provider": 0,
    "verified_title_author_year": 1,
    "exact_openaire_id": 2,
    "exact_dblp_key": 2,
    "exact_datacite_doi": 2,
    "exact_pmid": 3,
    "exact_pmcid": 3,
    "exact_s2_id": 4,
    "exact_openalex_id": 4,
    "exact_arxiv": 5,
    "exact_doi": 6,
}

MERGE_LIST_METADATA_KEYS = frozenset({"grants", "referenced_works", "topics", "keywords"})


def norm_doi(doi: str | None) -> str | None:
    """Normalize DOI strings to lowercase bare prefix form."""
    if not doi:
        return None
    clean = doi.strip().lower().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    return clean or None


def norm_openalex(oa_id: str | None) -> str | None:
    """Normalize OpenAlex work/entity URLs to bare uppercase ID."""
    if not oa_id:
        return None
    return oa_id.strip().rsplit("/", 1)[-1].upper() or None


def canonical_arxiv_id(identifiers: PaperIdentifiers) -> str | None:
    """Resolve arXiv versions and arXiv DOI aliases to one paper identity."""
    value = identifiers.arxiv_id
    if not value and identifiers.doi and identifiers.doi.lower().startswith(ARXIV_DOI_PREFIX):
        value = identifiers.doi[len(ARXIV_DOI_PREFIX) :]
    return ARXIV_VERSION_RE.sub("", value.lower().strip()) if value else None


def canonical_paper_identity(identifiers: PaperIdentifiers) -> str | None:
    """Return an identifier stable across arXiv and OpenAlex source order."""
    arxiv_id = canonical_arxiv_id(identifiers)
    if arxiv_id:
        return f"{ARXIV_DOI_PREFIX}{arxiv_id}"
    return (
        identifiers.doi
        or identifiers.datacite_doi
        or identifiers.openalex_id
        or identifiers.semantic_scholar_id
        or (f"pmid:{identifiers.pmid}" if identifiers.pmid else None)
        or (f"pmcid:{identifiers.pmcid}" if identifiers.pmcid else None)
        or (f"dblp:{identifiers.dblp_key}" if identifiers.dblp_key else None)
        or (f"openaire:{identifiers.openaire_id}" if identifiers.openaire_id else None)
    )


def valid_citation_count(raw: Any) -> int | None:
    """Return non-negative integer citation count, rejecting bools and negatives."""
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0:
        return raw
    return None


def provider_snapshot(candidate: dict[str, Any]) -> dict[str, Any]:
    """Capture immutable per-provider snapshot for auditability."""
    paper: PaperRecord = candidate["paper"]
    prov = candidate.get("provenance")
    return {
        "source": candidate.get("source"),
        "source_record_id": getattr(prov, "source_record_id", None),
        "source_url": getattr(prov, "source_url", None),
        "fetched_at": getattr(prov, "fetched_at", None),
        "doi": norm_doi(paper.identifiers.doi),
        "title": paper.title,
        "venue": paper.venue,
        "publication_date": paper.publication_date,
        "citation_count": valid_citation_count(candidate.get("citation_count")),
        "is_open_access": paper.is_open_access,
    }


def record_citation_observation(
    record: dict[str, Any],
    provider: str | None,
    raw_count: Any,
    source_url: str | None = None,
    fetched_at: str | None = None,
) -> None:
    """Append a strictly attributed per-provider citation count without cross-provider blending."""
    count = valid_citation_count(raw_count)
    if not provider or count is None:
        return
    obs = list(record.get("citation_observations") or [])
    if not any(entry.get("provider") == provider for entry in obs):
        item: dict[str, Any] = {"provider": provider, "count": count}
        if source_url:
            item["source_url"] = source_url
        if fetched_at:
            item["retrieved_at"] = fetched_at
        obs.append(item)
    record["citation_observations"] = obs


def select_attributed_citation(
    observations: list[dict[str, Any]],
) -> tuple[int | None, str | None]:
    """Pick display citation count from one authoritative provider without max/sum blending."""
    valid = [
        entry
        for entry in observations
        if entry.get("provider") and valid_citation_count(entry.get("count")) is not None
    ]
    if not valid:
        return None, None
    for provider in CITATION_PROVIDER_PRIORITY:
        for entry in valid:
            if entry.get("provider") == provider:
                return int(entry["count"]), provider
    first = valid[0]
    return int(first["count"]), str(first["provider"])


def evaluate_citation_conflicts(record: dict[str, Any]) -> None:
    """Update field_statuses['citation_count'] with CONFLICTING_SOURCES when counts diverge."""
    obs = list(record.get("citation_observations") or [])
    valid_counts = [
        int(entry["count"]) for entry in obs if valid_citation_count(entry.get("count")) is not None
    ]
    cit_count, cit_provider = select_attributed_citation(obs)
    record["citation_count"] = cit_count
    record["citation_provider"] = cit_provider

    statuses = dict(record.get("field_statuses") or {})
    if not valid_counts:
        statuses["citation_count"] = build_field_observation(
            None,
            FieldStatus.NOT_REPORTED,
            provider=record.get("primary_provider"),
            method="provider_citation_lookup",
        ).to_dict()
        record["field_statuses"] = statuses
        return

    high = max(valid_counts)
    low = min(valid_counts)
    divergent = (
        len(valid_counts) >= 2
        and (high - low) >= CITATION_CONFLICT_ABS_MIN
        and (high / max(1, low)) >= CITATION_CONFLICT_RATIO
    )
    status = FieldStatus.CONFLICTING_SOURCES if divergent else FieldStatus.VERIFIED
    matching: dict[str, Any] = next((o for o in obs if o.get("provider") == cit_provider), {})
    statuses["citation_count"] = build_field_observation(
        cit_count,
        status,
        provider=cit_provider,
        source_url=matching.get("source_url"),
        retrieval_timestamp=matching.get("retrieved_at"),
        method="single_provider_attributed_citation",
    ).to_dict()
    record["field_statuses"] = statuses


def merge_records(
    base: dict[str, Any], incoming: dict[str, Any], signals: dict[str, Any]
) -> dict[str, Any]:
    """Merge incoming candidate into base canonical record while preserving all provider evidence."""
    merged = dict(base)
    base_paper: PaperRecord = merged["paper"]
    in_paper: PaperRecord = incoming["paper"]
    in_src = incoming.get("source")
    in_prov = incoming.get("provenance")
    in_prov_meta = {
        "source_api": in_src,
        "source_url": getattr(in_prov, "source_url", None),
        "source_timestamp": getattr(in_prov, "fetched_at", None),
    }

    contribs = list(merged.get("contributing_providers") or [])
    if in_src and in_src not in contribs:
        contribs.append(in_src)
    merged["contributing_providers"] = contribs
    prov_records = dict(merged.get("provider_records") or {})
    if in_src:
        prov_records[in_src] = provider_snapshot(incoming)
    merged["provider_records"] = prov_records

    field_prov = dict(merged.get("field_provenance") or {})
    conflicts = list(merged.get("conflicting_observations") or [])

    def _record_conflict(field: str, base_val: Any, in_val: Any) -> None:
        if base_val is None or in_val is None or base_val == in_val:
            return
        if (
            isinstance(base_val, str)
            and isinstance(in_val, str)
            and base_val.strip().casefold() == in_val.strip().casefold()
        ):
            return
        conflicts.append(
            {
                "field": field,
                "base_provider": (field_prov.get(field) or {}).get("source_api")
                or merged.get("primary_provider"),
                "base_value": base_val,
                "incoming_provider": in_src,
                "incoming_value": in_val,
            }
        )

    ver_rels = list(merged.get("version_relationships") or [])
    base_arx = canonical_arxiv_id(base_paper.identifiers)
    in_arx = canonical_arxiv_id(in_paper.identifiers)
    base_doi = norm_doi(base_paper.identifiers.doi)
    in_doi = norm_doi(in_paper.identifiers.doi)
    if (base_arx or in_arx) and (base_doi or in_doi):
        rel_entry = {
            "relationship": "preprint_published_link",
            "arxiv_id": base_arx or in_arx,
            "published_doi": base_doi or in_doi,
            "providers": sorted({p for p in (merged.get("primary_provider"), in_src) if p}),
        }
        if rel_entry not in ver_rels:
            ver_rels.append(rel_entry)
    merged["version_relationships"] = ver_rels

    cur_conf = str(merged.get("identity_match_confidence") or "single_provider")
    new_conf = str(signals.get("confidence") or "verified_title_author_year")
    if CONFIDENCE_RANK.get(new_conf, 0) > CONFIDENCE_RANK.get(cur_conf, 0):
        merged["identity_match_confidence"] = new_conf

    if not base_paper.identifiers.doi and in_paper.identifiers.doi:
        field_prov["doi"] = dict(in_prov_meta)
    base_paper.identifiers = PaperIdentifiers(
        doi=base_paper.identifiers.doi or in_paper.identifiers.doi,
        arxiv_id=base_paper.identifiers.arxiv_id or in_paper.identifiers.arxiv_id,
        isbn=base_paper.identifiers.isbn or in_paper.identifiers.isbn,
        openalex_id=base_paper.identifiers.openalex_id or in_paper.identifiers.openalex_id,
        semantic_scholar_id=(
            base_paper.identifiers.semantic_scholar_id or in_paper.identifiers.semantic_scholar_id
        ),
        pmid=base_paper.identifiers.pmid or in_paper.identifiers.pmid,
        pmcid=base_paper.identifiers.pmcid or in_paper.identifiers.pmcid,
        dblp_key=base_paper.identifiers.dblp_key or in_paper.identifiers.dblp_key,
        openaire_id=base_paper.identifiers.openaire_id or in_paper.identifiers.openaire_id,
        datacite_doi=base_paper.identifiers.datacite_doi or in_paper.identifiers.datacite_doi,
    )

    for attr in ("abstract", "venue", "publication_date", "license", "oa_url"):
        cur_val = getattr(base_paper, attr)
        new_val = getattr(in_paper, attr)
        if not cur_val and new_val:
            setattr(base_paper, attr, new_val)
            field_prov[attr] = dict(in_prov_meta)
        elif attr in {"venue", "publication_date"}:
            _record_conflict(attr, cur_val, new_val)
    if base_paper.is_open_access is None and in_paper.is_open_access is not None:
        base_paper.is_open_access = in_paper.is_open_access

    if not base_paper.authors and in_paper.authors:
        base_paper.authors = in_paper.authors
        field_prov["authors"] = dict(in_prov_meta)
    elif base_paper.authors and in_paper.authors:
        by_name = {a.name.casefold().strip(): a for a in in_paper.authors if a.name}
        for idx, ba in enumerate(base_paper.authors):
            ia = by_name.get(ba.name.casefold().strip())
            if (
                ia is None
                and idx < len(in_paper.authors)
                and len(base_paper.authors) == len(in_paper.authors)
            ):
                ia = in_paper.authors[idx]
            if ia:
                if not ba.orcid and ia.orcid:
                    ba.orcid = ia.orcid
                if not ba.institutions and ia.institutions:
                    ba.institutions = list(ia.institutions)

    if (
        len(in_paper.title) > len(base_paper.title)
        and len(in_paper.title) < MAX_PREFERRED_TITLE_LENGTH
    ):
        _record_conflict("title", base_paper.title, in_paper.title)
        base_paper.title = in_paper.title
        field_prov["title"] = dict(in_prov_meta)

    if not merged.get("pdf_url") and incoming.get("pdf_url"):
        merged["pdf_url"] = incoming["pdf_url"]

    # Record per-provider citation observations without blending or maxing across providers
    base_primary_count = (prov_records.get(merged.get("primary_provider") or "") or {}).get(
        "citation_count"
    )
    if (
        base_primary_count is None
        and valid_citation_count(merged.get("citation_count")) is not None
    ):
        record_citation_observation(
            merged, merged.get("primary_provider"), merged.get("citation_count")
        )
    _record_conflict("citation_count", base_primary_count, incoming.get("citation_count"))
    record_citation_observation(
        merged,
        in_src,
        incoming.get("citation_count"),
        source_url=getattr(in_prov, "source_url", None),
        fetched_at=getattr(in_prov, "fetched_at", None),
    )
    evaluate_citation_conflicts(merged)
    if merged.get("citation_provider") == in_src and in_src:
        field_prov["citation_count"] = dict(in_prov_meta)

    base_metadata = dict(merged.get("source_metadata") or {})
    field_sources = dict(merged.get("source_metadata_sources") or {})
    for name, value in (incoming.get("source_metadata") or {}).items():
        if value is None or value == "" or value == []:
            continue
        if base_metadata.get(name) in (None, "", []):
            base_metadata[name] = value
            field_sources[name] = dict(in_prov_meta)
        elif (
            name in MERGE_LIST_METADATA_KEYS
            and isinstance(value, list)
            and isinstance(base_metadata.get(name), list)
        ):
            existing_items = base_metadata[name]
            for item in value:
                if item not in existing_items:
                    existing_items.append(item)
    merged["source_metadata"] = base_metadata
    merged["source_metadata_sources"] = field_sources
    merged["field_provenance"] = field_prov
    merged["conflicting_observations"] = conflicts
    merged["merge_history"].append(
        {
            "source": in_src,
            "signals": signals,
            "provenance": in_prov,
            "citation_count": valid_citation_count(incoming.get("citation_count")),
        }
    )
    base_paper.canonical_version += 1
    return merged
